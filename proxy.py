# -*- coding: utf-8 -*-
"""Client-mode localhost facade (127.0.0.1:7860).

Affinity scripts keep using the local file-path protocol. This proxy:
  * serves /todbot/* via the local helper (Chrome on THIS PC)
  * for GPU/fal jobs: reads the temp files, PNG-compresses, POSTs binary to the GPU server
    (/lan/bin/*) — much faster than Affinity's chunked base64 GET over LAN
  * proxies /health /load /unload /cloud/status to the GPU server
"""
from __future__ import annotations
import base64, io, json, os, re, struct, sys, threading, time, traceback, urllib.error, urllib.parse, urllib.request, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# optional numpy/PIL
try:
    import numpy as np
except Exception:
    np = None
try:
    from PIL import Image as PILImage
except Exception:
    PILImage = None

RAW = {"rgba16": (4, "RGBA16"), "rgba8": (4, "RGBA"), "bgra8": (4, "BGRA"), "rgb8": (3, "RGB"), "ia8": (2, "LA")}


def _ensure_pil(helper_dir: str | None = None):
    global PILImage
    if PILImage is not None:
        return PILImage
    if helper_dir:
        shim = Path(helper_dir) / "pilshim"
        if shim.is_dir():
            sys.path.insert(0, str(shim))
            from PIL import Image as I  # type: ignore
            PILImage = I
            return PILImage
    raise RuntimeError("Cần Pillow hoặc todbot-helper/pilshim trên máy khách")


def raw_to_png_bytes(path: str, w: int, h: int, fmt: str = "rgba8") -> bytes:
    """Convert Affinity raw pixel dump to PNG bytes (compressed)."""
    fmt = (fmt or "rgba8").lower()
    if path.lower().endswith(".png"):
        return Path(path).read_bytes()
    # if file is already a PNG
    head = Path(path).read_bytes()[:8]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return Path(path).read_bytes()
    if np is None:
        raise RuntimeError("numpy required to convert raw dumps")
    Image = _ensure_pil()
    ch, order = RAW.get(fmt, (4, "RGBA"))
    if order == "RGBA16":
        a16 = np.fromfile(path, dtype="<u2")
        if a16.size < w * h * 4:
            raise ValueError("raw too small")
        a = (a16[: w * h * 4] >> 8).astype(np.uint8).reshape(h, w, 4)
        order = "RGBA"
    else:
        a = np.fromfile(path, dtype=np.uint8)
        if a.size < w * h * ch:
            raise ValueError("raw too small")
        a = a[: w * h * ch].reshape(h, w, ch)
        if order == "BGRA":
            a = a[..., [2, 1, 0, 3]]
        if ch == 2:
            rgb = np.repeat(a[..., :1], 3, axis=2)
            a = np.concatenate([rgb, a[..., 1:2]], axis=2)
        elif ch == 3:
            a = np.concatenate([a, np.full((h, w, 1), 255, np.uint8)], axis=2)
        elif ch == 4 and order == "RGBA":
            pass
    im = Image.fromarray(np.ascontiguousarray(a), "RGBA")
    buf = io.BytesIO()
    im.save(buf, "PNG", compress_level=6)
    return buf.getvalue()


def png_file_or_raw(path: str, w: int = 0, h: int = 0, fmt: str = "rgba8") -> bytes:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(path)
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data
    if w <= 0 or h <= 0:
        raise ValueError("raw dump needs w/h")
    return raw_to_png_bytes(path, w, h, fmt)


class ClientProxy:
    def __init__(self, cfg: dict, log=None, todbot_app=None):
        self.cfg = cfg
        self.log = log or (lambda m: None)
        self.todbot = todbot_app  # optional callable router for /todbot/*
        self._httpd = None
        self._thread = None
        self.helper_dir = cfg.get("helper_dir") or r"E:\affinity-dev\todbot-helper"

    @property
    def server_base(self) -> str:
        host = (self.cfg.get("server_host") or "").strip()
        if not host:
            raise RuntimeError("Chưa có địa chỉ máy chủ GPU — mở tab Mạng LAN để chọn/nhập")
        if host.startswith("http"):
            return host.rstrip("/")
        return f"http://{host}:7860"

    @property
    def token(self) -> str:
        return (self.cfg.get("server_token") or "").strip()

    def _remote(self, path: str, method: str = "GET", body: bytes | None = None,
                headers: dict | None = None, timeout: float = 600):
        url = self.server_base + path
        h = {"X-Token": self.token}
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)

    def start(self, port: int = 7860):
        if self._httpd:
            return
        proxy = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                proxy.log("proxy: " + (fmt % args))

            def _send(self, code, body: bytes, ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code, obj):
                self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

            def do_GET(self):
                self._dispatch("GET")

            def do_POST(self):
                self._dispatch("POST")

            def _dispatch(self, method):
                u = urlparse(self.path)
                path = u.path
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                try:
                    if path.startswith("/todbot"):
                        return self._todbot(path, q, method)
                    if path == "/health":
                        return self._health(q)
                    if path in ("/load", "/unload", "/cloud/status"):
                        return self._forward(path, q, method)
                    if path == "/mask_file":
                        return self._mask_file(q)
                    if path == "/inpaint_file":
                        return self._inpaint_file(q)
                    if path == "/cloud":
                        return self._cloud(q)
                    if path == "/seedvr2_upscale":
                        return self._seedvr2_upscale(q)
                    if path == "/lan/info":
                        return self._json(200, {"ok": True, "server": "ai-manager-proxy", "remote": True,
                                                "upstream": proxy.cfg.get("server_host"), "mode": "maykhach"})
                    if path == "/shutdown":
                        # do not kill GPU server from client script
                        return self._json(200, {"ok": True, "note": "proxy giữ nguyên; tắt bằng Manager"})
                    if path.startswith("/lan/"):
                        return self._json(404, {"ok": False, "error": "Script nên dùng đường local (Manager). Cập nhật script v5."})
                    return self._json(404, {"ok": False, "error": "proxy: unknown " + path})
                except Exception as e:
                    proxy.log("proxy ERR %s\n%s" % (e, traceback.format_exc()[-500:]))
                    self._json(500, {"ok": False, "error": str(e)})

            def _todbot(self, path, q, method):
                # Prefer local helper if running; else try in-process if provided
                try:
                    url = "http://127.0.0.1:7860"  # conflict! helper also on 7860
                except Exception:
                    pass
                # In client mode THIS proxy owns 7860, so todbot must be embedded or on another port.
                # We forward /todbot to helper on HELPER_PORT (default 17860) OR handle via todbot module.
                helper = int(proxy.cfg.get("helper_port") or 17860)
                # If helper listens on helper_port, forward
                qs = urllib.parse.urlencode(q)
                target = f"http://127.0.0.1:{helper}{path}" + (("?" + qs) if qs else "")
                try:
                    req = urllib.request.Request(target, method=method)
                    with urllib.request.urlopen(req, timeout=120) as r:
                        body = r.read()
                        self._send(r.status, body, r.headers.get("Content-Type", "application/json"))
                        return
                except Exception as e:
                    self._json(503, {"ok": False, "code": "bridge_offline",
                                     "error": "todbot-helper chưa chạy (cổng %d): %s" % (helper, e)})

            def _health(self, q):
                # merge upstream GPU health + local note
                try:
                    st, body, _ = proxy._remote("/health?smi=" + q.get("smi", "0"), timeout=10)
                    j = json.loads(body.decode("utf-8", "replace"))
                except Exception as e:
                    j = {"ok": False, "error": str(e), "models_loaded": [], "engine_loaded": False}
                j["manager"] = "maykhach"
                j["upstream"] = proxy.cfg.get("server_host")
                self._json(200 if j.get("ok") else 503, j)

            def _forward(self, path, q, method):
                qs = urllib.parse.urlencode(q)
                st, body, _ = proxy._remote(path + (("?" + qs) if qs else ""), method=method, timeout=300)
                self._send(st, body)

            def _mask_file(self, q):
                t0 = time.perf_counter()
                inp, out = q.get("input") or q.get("in"), q.get("output") or q.get("out")
                w, h = int(q.get("w") or 0), int(q.get("h") or 0)
                fmt = q.get("fmt") or "rgba8"
                model = q.get("model") or "hr"
                png = png_file_or_raw(inp, w, h, fmt)
                st, body, _ = proxy._remote(f"/lan/bin/mask?model={urllib.parse.quote(model)}",
                                            method="POST", body=png,
                                            headers={"Content-Type": "image/png"}, timeout=600)
                j = json.loads(body.decode("utf-8", "replace"))
                if not j.get("ok") and "png_b64" not in j:
                    self._json(st if st else 500, j)
                    return
                raw = base64.b64decode(j["png_b64"])
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                Path(out).write_bytes(raw)
                sec = round(time.perf_counter() - t0, 2)
                proxy.log("mask_file %dx%d raw→png %dKB → server → out %dKB in %ss" % (
                    w or 0, h or 0, len(png) // 1024, len(raw) // 1024, sec))
                self._json(200, {"ok": True, "output": os.path.abspath(out), "model": model,
                                 "manager_ms": int(sec * 1000), "png_upload_kb": len(png) // 1024})

            def _inpaint_file(self, q):
                t0 = time.perf_counter()
                inp, mk, out = q.get("input"), q.get("mask"), q.get("output")
                w, h = int(q.get("w") or 0), int(q.get("h") or 0)
                mw, mh = int(q.get("mw") or 0), int(q.get("mh") or 0)
                fmt, mfmt = q.get("fmt") or "rgba8", q.get("mfmt") or "rgba8"
                ip = png_file_or_raw(inp, w, h, fmt)
                mp = png_file_or_raw(mk, mw or w, mh or h, mfmt)
                # multipart
                boundary = "----mgr" + str(int(time.time() * 1000))
                parts = []
                for name, data, fn in (("image", ip, "image.png"), ("mask", mp, "mask.png")):
                    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{fn}\"\r\nContent-Type: image/png\r\n\r\n".encode() + data + b"\r\n")
                parts.append(f"--{boundary}--\r\n".encode())
                body = b"".join(parts)
                qs = urllib.parse.urlencode({k: q[k] for k in ("grow", "feather", "max_side", "margin") if k in q})
                st, resp, _ = proxy._remote("/lan/bin/inpaint" + (("?" + qs) if qs else ""),
                                            method="POST", body=body,
                                            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                                            timeout=600)
                j = json.loads(resp.decode("utf-8", "replace"))
                if "png_b64" not in j:
                    self._json(st if st else 500, j); return
                raw = base64.b64decode(j["png_b64"])
                Path(out).write_bytes(raw)
                j2 = {k: j[k] for k in j if k != "png_b64"}
                j2.update({"ok": True, "output": os.path.abspath(out),
                           "manager_ms": int((time.perf_counter() - t0) * 1000)})
                self._json(200, j2)

            def _cloud(self, q):
                t0 = time.perf_counter()
                inp, out = q.get("in") or q.get("input"), q.get("out") or q.get("output")
                w, h = int(q.get("w") or 0), int(q.get("h") or 0)
                fmt = q.get("fmt") or "rgba8"
                task = q.get("task") or ""
                ip = png_file_or_raw(inp, w, h, fmt)
                mk = q.get("mask")
                headers = {"Content-Type": "image/png"}
                body = ip
                if mk:
                    mp = png_file_or_raw(mk, int(q.get("mw") or 0) or w, int(q.get("mh") or 0) or h, q.get("mfmt") or "rgba8")
                    boundary = "----mgr" + str(int(time.time() * 1000))
                    parts = []
                    for name, data, fn in (("image", ip, "image.png"), ("mask", mp, "mask.png")):
                        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{fn}\"\r\nContent-Type: image/png\r\n\r\n".encode() + data + b"\r\n")
                    parts.append(f"--{boundary}--\r\n".encode())
                    body = b"".join(parts)
                    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
                keep = {k: q[k] for k in ("task", "left", "right", "top", "bottom", "quality", "factor", "mask_expansion", "provider") if k in q}
                qs = urllib.parse.urlencode(keep)
                st, resp, _ = proxy._remote("/lan/bin/cloud?" + qs, method="POST", body=body, headers=headers, timeout=600)
                j = json.loads(resp.decode("utf-8", "replace"))
                if "png_b64" in j and out:
                    Path(out).write_bytes(base64.b64decode(j["png_b64"]))
                    j = {k: j[k] for k in j if k != "png_b64"}
                    j["output"] = os.path.abspath(out)
                j["manager_ms"] = int((time.perf_counter() - t0) * 1000)
                self._json(200 if j.get("ok", True) else st, j)

            def _seedvr2_upscale(self, q):
                t0 = time.perf_counter()
                inp, out = q.get("input") or q.get("in"), q.get("output") or q.get("out")
                w, h = int(q.get("w") or 0), int(q.get("h") or 0)
                fmt = q.get("fmt") or "rgba8"
                png = png_file_or_raw(inp, w, h, fmt)
                keep = {k: q[k] for k in ("factor", "color_correction", "scale_method", "tile_size", "overlap", "denoise", "seed") if k in q}
                qs = urllib.parse.urlencode(keep)
                st, resp, _ = proxy._remote(
                    "/lan/bin/seedvr2_upscale" + (("?" + qs) if qs else ""),
                    method="POST",
                    body=png,
                    headers={"Content-Type": "image/png"},
                    timeout=1800,
                )
                j = json.loads(resp.decode("utf-8", "replace"))
                if not j.get("ok") or "png_b64" not in j:
                    self._json(st if st else 500, j)
                    return
                raw = base64.b64decode(j["png_b64"])
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                Path(out).write_bytes(raw)
                res = {k: j[k] for k in j if k != "png_b64"}
                res["output_path"] = os.path.abspath(out)
                res["manager_ms"] = int((time.perf_counter() - t0) * 1000)
                self._json(200, res)

        class Server(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        self._httpd = Server(("127.0.0.1", port), H)
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="mgr-proxy", daemon=True)
        self._thread.start()
        self.log("Proxy máy khách lắng nghe 127.0.0.1:%d → %s" % (port, self.cfg.get("server_host")))

    def stop(self):
        if self._httpd:
            try:
                self._httpd.shutdown()
            except Exception:
                pass
            self._httpd = None
