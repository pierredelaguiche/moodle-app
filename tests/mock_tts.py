
import io
import json
import struct
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VOICES = ["af_heart", "bf_emma", "am_adam", "ff_siwis", "jf_alpha", "zf_xiaoxiao"]


def tone(seconds, rate=24000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 800) * int(rate * seconds))
    return out.getvalue()


class MockTTS:
    def __init__(self, voices=None):
        self.requests, self.fail_on, self.delay, self.down, self.voices = [], set(), 0.0, False, voices or list(VOICES)
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if mock.down:
                    return self._send(503, {"error": "starting"})
                if self.path == "/v1/audio/voices":
                    return self._send(200, {"voices": mock.voices})
                self._send(404, {"error": "not found"})

            def do_POST(self):
                if self.path != "/v1/audio/speech":
                    return self._send(404, {"error": "not found"})
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
                mock.requests.append(body)
                if mock.delay:
                    time.sleep(mock.delay)
                if mock.down or len(mock.requests) in mock.fail_on:
                    return self._send(500 if not mock.down else 503, {"error": "boom"})
                if body.get("response_format") == "wav":
                    return self._send(200, tone(len(body["input"]) / 20.0 / float(body.get("speed") or 1)), "audio/wav")
                tag = b"ID3\x04\x00\x00\x00\x00\x00\x05" + b"xxxxx"
                return self._send(200, tag + b"\xff\xfb\x90\x00" + body["input"].encode()[:40].ljust(40, b"."), "audio/mpeg")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"

    def start(self):
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()
