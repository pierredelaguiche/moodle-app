#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_opener::OpenerExt;

const MAIN: &str = "main";
const SIGNIN: &str = "signin";

#[derive(Default)]
struct Server {
    port: u16,
    token: String,
    child: Option<Child>,
    owned: bool,
}

type Shared = Arc<Mutex<Server>>;

fn sidecar_path(app: &AppHandle) -> PathBuf {
    if let Ok(p) = std::env::var("STUDYHALL_SIDECAR") {
        return PathBuf::from(p);
    }
    let name = if cfg!(windows) { "studyhall.exe" } else { "studyhall" };
    app.path().resource_dir().map(|d| d.join("studyhall").join(name)).unwrap_or_else(|_| PathBuf::from(name))
}

fn show_message(app: &AppHandle, text: &str) {
    if let Some(w) = app.get_webview_window(MAIN) {
        let js = format!(
            "(function(t){{var m=document.getElementById('msg');if(m){{m.textContent=t;document.body.classList.add('err');}}else if(typeof toast==='function'){{toast(t,{{err:true}});}}}})({})",
            serde_json::to_string(text).unwrap_or_default()
        );
        let _ = w.eval(&js);
    }
}

fn start_server(app: AppHandle, state: Shared) {
    let bin = sidecar_path(&app);
    let mut cmd = Command::new(&bin);
    cmd.args(["serve", "--open", "none"]).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).env("PYTHONUNBUFFERED", "1").env("STUDYHALL_DESKTOP", "1").env("STUDYHALL_STOP_ON_EOF", "1");
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
    }
    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => return show_message(&app, &format!("Could not start Studyhall ({}): {}", bin.display(), e)),
    };
    let stdout = child.stdout.take();
    let stderr = child.stderr.take();
    state.lock().unwrap().child = Some(child);

    let errors = Arc::new(Mutex::new(Vec::<String>::new()));
    if let Some(err) = stderr {
        let errors = errors.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(err).lines().map_while(Result::ok) {
                let mut e = errors.lock().unwrap();
                e.push(line);
                if e.len() > 12 {
                    e.remove(0);
                }
            }
        });
    }
    std::thread::spawn(move || {
        let mut ready = false;
        if let Some(out) = stdout {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if ready {
                    continue;
                }
                if let Some(rest) = line.strip_prefix("STUDYHALL_READY ") {
                    if let Ok(v) = serde_json::from_str::<serde_json::Value>(rest) {
                        let url = v["url"].as_str().unwrap_or_default().to_string();
                        if let Ok(parsed) = Url::parse(&url) {
                            {
                                let mut s = state.lock().unwrap();
                                s.port = v["port"].as_u64().unwrap_or(0) as u16;
                                s.owned = v["owned"].as_bool().unwrap_or(true);
                                s.token = parsed.query_pairs().find(|(k, _)| k == "t").map(|(_, t)| t.into_owned()).unwrap_or_default();
                            }
                            if let Some(w) = app.get_webview_window(MAIN) {
                                let _ = w.navigate(parsed);
                            }
                            ready = true;
                        }
                    }
                }
            }
        }
        if ready {
            if state.lock().unwrap().owned {
                app.exit(0);
            }
            return;
        }
        std::thread::sleep(Duration::from_millis(300));
        let detail = errors.lock().unwrap().join("\n");
        show_message(&app, &format!("Studyhall stopped before it was ready.\n\n{}", detail.trim()));
    });
}

fn stop_server(state: &Shared) {
    let mut s = state.lock().unwrap();
    let Some(mut child) = s.child.take() else { return };
    if !s.owned {
        return;
    }
    #[cfg(unix)]
    {
        let pg = format!("-{}", child.id());
        let _ = Command::new("kill").args(["-TERM", &pg]).status();
        let until = Instant::now() + Duration::from_secs(8);
        while Instant::now() < until {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let _ = Command::new("kill").args(["-KILL", &pg]).status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

fn post_token(state: &Shared, pasted: &str) -> Result<(), String> {
    let (port, token) = {
        let s = state.lock().unwrap();
        (s.port, s.token.clone())
    };
    if port == 0 {
        return Err("Studyhall is not running.".into());
    }
    let body = serde_json::json!({ "pasted": pasted }).to_string();
    let mut stream = TcpStream::connect(("127.0.0.1", port)).map_err(|e| e.to_string())?;
    stream.set_read_timeout(Some(Duration::from_secs(30))).ok();
    let req = format!(
        "POST /api/setup/token HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-Token: {token}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    stream.write_all(req.as_bytes()).map_err(|e| e.to_string())?;
    let mut resp = String::new();
    stream.read_to_string(&mut resp).map_err(|e| e.to_string())?;
    if resp.starts_with("HTTP/1.0 200") || resp.starts_with("HTTP/1.1 200") {
        return Ok(());
    }
    let json = resp.split("\r\n\r\n").nth(1).unwrap_or_default();
    let msg = serde_json::from_str::<serde_json::Value>(json).ok().and_then(|v| v["error"].as_str().map(String::from));
    Err(msg.unwrap_or_else(|| "Moodle sign-in failed.".into()))
}

fn is_sign_in(url: &Url) -> bool {
    url.path().ends_with("/admin/tool/mobile/launch.php") && url.fragment() != Some("in-browser")
}

fn is_app(url: &Url, state: &Shared) -> bool {
    match url.scheme() {
        "tauri" | "about" | "data" => true,
        "http" | "https" => {
            let host = url.host_str().unwrap_or_default();
            if host == "tauri.localhost" {
                return true;
            }
            let port = state.lock().unwrap().port;
            port != 0 && (host == "127.0.0.1" || host == "localhost") && url.port() == Some(port)
        }
        _ => false,
    }
}

fn open_outside(app: &AppHandle, url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
    }
}

fn open_sign_in(app: AppHandle, state: Shared, url: Url) {
    std::thread::spawn(move || {
        if let Some(w) = app.get_webview_window(SIGNIN) {
            let _ = w.navigate(url);
            let _ = w.set_focus();
            return;
        }
        let handle = app.clone();
        let st = state.clone();
        let built = WebviewWindowBuilder::new(&app, SIGNIN, WebviewUrl::External(url))
            .title("Sign in to Moodle")
            .inner_size(520.0, 720.0)
            .on_navigation(move |u| {
                if u.scheme() == "moodlemobile" {
                    let pasted = u.as_str().to_string();
                    let (h, s) = (handle.clone(), st.clone());
                    std::thread::spawn(move || {
                        let result = post_token(&s, &pasted);
                        if let Some(w) = h.get_webview_window(SIGNIN) {
                            let _ = w.close();
                        }
                        match result {
                            Ok(()) => {
                                if let Some(w) = h.get_webview_window(MAIN) {
                                    let _ = w.eval("location.reload()");
                                    let _ = w.set_focus();
                                }
                            }
                            Err(e) => show_message(&h, &e),
                        }
                    });
                    return false;
                }
                matches!(u.scheme(), "http" | "https" | "about" | "data" | "blob")
            })
            .build();
        if let Err(e) = built {
            show_message(&app, &format!("Could not open the sign-in window: {e}"));
        }
    });
}

fn main() {
    let state: Shared = Arc::new(Mutex::new(Server::default()));
    let exit_state = state.clone();
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(w) = app.get_webview_window(MAIN) {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_opener::init())
        .setup(move |app| {
            let handle = app.handle().clone();
            let (nav_app, nav_state) = (handle.clone(), state.clone());
            let (new_app, new_state) = (handle.clone(), state.clone());
            WebviewWindowBuilder::new(app, MAIN, WebviewUrl::App("index.html".into()))
                .title("Studyhall")
                .inner_size(1360.0, 860.0)
                .min_inner_size(900.0, 600.0)
                .initialization_script("window.STUDYHALL_SHELL = 1;")
                .on_navigation(move |u| {
                    if u.scheme() == "studyhall" && u.host_str() == Some("quit") {
                        nav_app.exit(0);
                        return false;
                    }
                    if is_app(u, &nav_state) {
                        return true;
                    }
                    if is_sign_in(u) {
                        open_sign_in(nav_app.clone(), nav_state.clone(), u.clone());
                    } else {
                        open_outside(&nav_app, u);
                    }
                    false
                })
                .on_new_window(move |u, _| {
                    if is_sign_in(&u) {
                        open_sign_in(new_app.clone(), new_state.clone(), u);
                    } else if !is_app(&u, &new_state) {
                        open_outside(&new_app, &u);
                    }
                    NewWindowResponse::Deny
                })
                .build()?;
            start_server(handle, state.clone());
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() == MAIN {
                if let WindowEvent::CloseRequested { .. } = event {
                    window.app_handle().exit(0);
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("could not start Studyhall")
        .run(move |_, event| {
            if let RunEvent::Exit = event {
                stop_server(&exit_state);
            }
        });
}
