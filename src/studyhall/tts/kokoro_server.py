import argparse
import io
import json
import os
import struct
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RATE = 24000
VOICES = ["af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
          "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx", "am_puck",
          "bf_alice", "bf_emma", "bf_isabella", "bf_lily", "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
          "ef_dora", "em_alex", "ff_siwis", "hf_alpha", "hf_beta", "hm_omega", "hm_psi", "if_sara", "im_nicola",
          "pf_dora", "pm_alex", "zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi", "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang"]
PIPES, LOCK, SPEAK = {}, threading.Lock(), threading.Lock()


def pipeline(code):
    with LOCK:
        if code not in PIPES:
            from kokoro import KPipeline
            PIPES[code] = KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M")
        return PIPES[code]


def pcm(chunks):
    out = bytearray()
    for audio in chunks:
        values = audio.tolist() if hasattr(audio, "tolist") else list(audio)
        out += struct.pack(f"<{len(values)}h", *(max(-32768, min(32767, int(v * 32767))) for v in values))
    return bytes(out)


def to_wav(raw):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(raw)
    return buf.getvalue()


def to_mp3(raw):
    import lameenc
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(RATE)
    enc.set_channels(1)
    enc.set_quality(2)
    return bytes(enc.encode(raw) + enc.flush())


def speak(text, voice, speed, fmt):
    code = voice[:1] if voice[1:2] in ("f", "m") else "a"
    pipe = pipeline(code)
    with SPEAK:
        chunks = [a for _, _, a in pipe(text, voice=voice, speed=float(speed)) if a is not None]
    if not chunks:
        raise ValueError("no audio")
    raw = pcm(chunks)
    return (to_mp3(raw), "audio/mpeg") if fmt == "mp3" else (to_wav(raw), "audio/wav")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/audio/voices"):
            return self.reply(200, {"voices": VOICES})
        if self.path.rstrip("/").endswith("/models"):
            return self.reply(200, {"data": [{"id": "kokoro"}]})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.path.rstrip("/").endswith("/audio/speech"):
            return self.reply(404, {"error": "not found"})
        try:
            data, ctype = speak(str(body.get("input") or ""), str(body.get("voice") or "af_heart"), body.get("speed") or 1.0, body.get("response_format") or "mp3")
        except Exception as e:
            return self.reply(500, {"error": f"{type(e).__name__}: {e}"})
        self.reply(200, data, ctype)


def watch_parent():
    try:
        fd = sys.stdin.fileno()
        while os.read(fd, 4096):
            pass
    except (OSError, ValueError):
        pass
    os._exit(0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--stop-on-eof", action="store_true")
    args = ap.parse_args()
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    if args.stop_on_eof:
        threading.Thread(target=watch_parent, daemon=True).start()
    print(f"KOKORO_READY {httpd.server_address[1]}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
