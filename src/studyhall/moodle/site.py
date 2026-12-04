from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_ALIASES = {"portal.lancaster.ac.uk": "https://modules.lancaster.ac.uk", "lancaster": "https://modules.lancaster.ac.uk",
                   "lancaster.ac.uk": "https://modules.lancaster.ac.uk", "www.lancaster.ac.uk": "https://modules.lancaster.ac.uk"}
MOODLE_PATHS = re.compile(r"/(my|login|course|mod|user|admin|blocks|calendar|grade|message|auth|local|theme|lib|pluginfile\.php|index\.php|webservice)(/|$|\?)")
INFO = "/lib/ajax/service-nologin.php?info=tool_mobile_get_public_config"


class SiteError(ValueError):
    pass


def clean(text):
    t = (text or "").strip().strip("<>\"' ")
    if not t:
        raise SiteError("Type your Moodle address, for example modules.lancaster.ac.uk.")
    if "://" not in t:
        t = "https://" + t
    u = urllib.parse.urlsplit(t)
    host = (u.hostname or "").lower()
    if not host or " " in host:
        raise SiteError("That does not look like a web address.")
    path = MOODLE_PATHS.split(u.path, maxsplit=1)[0].rstrip("/")
    port = f":{u.port}" if u.port else ""
    return f"{u.scheme or 'https'}://{host}{port}{path}", host


def candidates(text, aliases=None):
    base, host = clean(text)
    table = {k.lower(): v for k, v in {**DEFAULT_ALIASES, **(aliases or {})}.items()}
    if "." not in host and host != "localhost" and host not in table:
        raise SiteError("Type the full address, for example modules.lancaster.ac.uk.")
    out, note = [], ""
    for key in (host, host.removeprefix("www.")):
        if key in table:
            out.append(table[key].rstrip("/"))
            note = f"Using {urllib.parse.urlsplit(out[0]).hostname}, the Moodle for {host}."
            break
    if "." not in host and host != "localhost":
        return out, note
    out.append(base)
    root = base.split("://", 1)[0] + "://" + base.split("://", 1)[1].split("/", 1)[0]
    if root not in out:
        out.append(root)
    if "." in host and not host.startswith(("moodle.", "modules.", "vle.")):
        labels = host.split(".")
        keep = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and len(labels[-2]) <= 3 else 2
        domain = ".".join(labels[-keep:])
        for sub in ("moodle", "modules", "vle"):
            out.append(f"https://{sub}.{domain}")
    seen = []
    for c in out:
        if c not in seen:
            seen.append(c)
    return seen, note


def public_config(base, timeout=10, opener=urllib.request.urlopen):
    body = json.dumps([{"index": 0, "methodname": "tool_mobile_get_public_config", "args": {}}]).encode()
    req = urllib.request.Request(base + INFO, data=body, headers={"Content-Type": "application/json"})
    try:
        with opener(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not isinstance(data, list) or not data or data[0].get("error") or not isinstance(data[0].get("data"), dict):
        return None
    return data[0]["data"]


def find(text, aliases=None, opener=urllib.request.urlopen, timeout=6):
    tried, note = candidates(text, aliases)
    reached = False
    for base in tried:
        cfg = public_config(base, timeout, opener)
        if cfg is None:
            continue
        reached = True
        root = (cfg.get("httpswwwroot") or cfg.get("wwwroot") or base).rstrip("/")
        if not cfg.get("enablemobilewebservice", 1):
            raise SiteError(f"{cfg.get('sitename') or root} is Moodle, but it does not allow apps to sign in. Ask your university to enable the Moodle app.")
        return {"url": root, "name": cfg.get("sitename") or "", "login": "browser" if cfg.get("typeoflogin", 1) != 1 else "password",
                "note": note, "tried": tried}
    raise SiteError(f"No Moodle found at {tried[0].split('://', 1)[1]}. Use the address of the page where you see your courses, "
                    "not the student portal." if not reached else "No Moodle found.")
