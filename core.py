# -*- coding: utf-8 -*-
"""Affinity AI Manager — core (config, server lifecycle, idle unload, bridge)."""
from __future__ import annotations
import json, os, socket, subprocess, sys, threading, time, urllib.error, urllib.request, shutil
from pathlib import Path

if getattr(sys, "frozen", False):
    HERE = Path(sys.executable).resolve().parent
    if (HERE.parent.parent / "ai_manager.py").is_file():
        HERE = HERE.parent.parent  # dist/Name/exe shares config with source root
else:
    HERE = Path(__file__).resolve().parent
DEFAULT_CFG = HERE / "config.default.json"
# PyInstaller one-folder may keep defaults under _internal
if not DEFAULT_CFG.is_file() and (HERE / "_internal" / "config.default.json").is_file():
    DEFAULT_CFG = HERE / "_internal" / "config.default.json"
CFG_PATH = HERE / "config.json"

def _appdata_cfg():
    # keep config next to the app (D: copyable); fallback AppData only if not writable
    return CFG_PATH

def load_config() -> dict:
    base = json.loads(DEFAULT_CFG.read_text(encoding="utf-8-sig"))
    p = _appdata_cfg()
    if p.is_file():
        try:
            cur = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(cur, dict):
                base.update(cur)
        except Exception:
            pass
    return base

def save_config(cfg: dict) -> None:
    p = _appdata_cfg()
    # never write secrets to stdout; file is local
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    p.write_text(text, encoding="utf-8")

def mask_secret(s: str, show: bool = False) -> str:
    s = s or ""
    if show or len(s) <= 4:
        return s
    return s[:2] + "•" * max(0, len(s) - 4) + s[-2:]

def detect_mode(cfg: dict) -> str:
    """auto -> maychu if bgremove_dir exists with server.py, else maykhach."""
    m = (cfg.get("mode") or "auto").lower()
    if m in ("maychu", "server", "máy chủ", "may chu"):
        return "maychu"
    if m in ("maykhach", "client", "máy khách", "may khach"):
        return "maykhach"
    if Path(cfg.get("bgremove_dir") or "").joinpath("server.py").is_file():
        return "maychu"
    return "maykhach"

def local_ips() -> list[str]:
    """Prefer RFC1918 LAN (192.168/10/172.16-31) over Hyper-V/WSL virtual NICs."""
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]; s.close()
        if ip not in ips and not ip.startswith("127."):
            ips.insert(0, ip)
    except Exception:
        pass
    def score(ip: str) -> int:
        if ip.startswith("192.168."): return 0
        if ip.startswith("10."): return 1
        parts = ip.split(".")
        if len(parts)==4 and parts[0]=="172":
            try:
                n=int(parts[1])
                if 16 <= n <= 31: return 2
            except ValueError:
                pass
        return 9  # virtual / other
    return sorted(ips, key=score)

def http_json(url: str, timeout: float = 5, method: str = "GET", data: bytes | None = None,
              headers: dict | None = None):
    h = dict(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            try:
                return r.status, json.loads(body.decode("utf-8", "replace"))
            except Exception:
                return r.status, {"raw": body[:200]}
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body.decode("utf-8", "replace"))
        except Exception:
            return e.code, {"error": body[:300].decode("utf-8", "replace")}
    except Exception as e:
        return 0, {"error": str(e)}

def port_listening(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False

def write_desktop_affinity_config(host: str = "local", token: str = "", todbot_host: str = "local"):
    """Scripts always talk to localhost Manager/server. Manager owns the real LAN token elsewhere."""
    desktop = Path.home() / "Desktop"
    # OneDrive Desktop
    od = Path.home() / "OneDrive" / "Desktop"
    docs = Path.home() / "Documents" / "Desktop"
    targets = []
    for d in (desktop, od, docs):
        if d.is_dir():
            targets.append(d / "affinity_ai_server.json")
    # also Setup folder on client if present
    for extra in (Path(r"E:\Setup\Affinity Script"), Path(r"D:\affinity-dev\lan-share")):
        if extra.is_dir():
            targets.append(extra / "affinity_ai_server.json")
    obj = {"host": host, "todbot_host": todbot_host}
    if token:
        obj["token"] = token  # unused when host=local; keep only if caller wants
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    for t in targets:
        try:
            t.write_text(text, encoding="utf-8")
        except Exception:
            pass
    return [str(t) for t in targets]

def python_command(preferred=None):
    """Never relaunch the frozen Manager as if it were python.exe."""
    if preferred and Path(preferred).is_file():
        return [str(preferred)]
    if not getattr(sys, 'frozen', False):
        return [sys.executable]
    for name in ('pythonw.exe', 'python.exe', 'pyw.exe', 'py.exe'):
        found=shutil.which(name)
        if found:
            return [found, '-3'] if name in ('pyw.exe','py.exe') else [found]
    raise RuntimeError('Chưa tìm thấy Python để bật cầu nối. Cấu hình bridge_python hoặc bật bằng công cụ có sẵn.')

class ServerController:
    def __init__(self, cfg: dict, log=None):
        self.cfg = cfg
        self.log = log or (lambda m: None)
        self._idle_stop = threading.Event()
        self._idle_thread = None

    @property
    def bg(self) -> Path:
        return Path(self.cfg.get("bgremove_dir") or r"D:\affinity-dev\bgremove")

    def server_python(self) -> str:
        p = self.cfg.get("server_python") or str(self.bg / ".venv" / "Scripts" / "pythonw.exe")
        if Path(p).is_file():
            return p
        return python_command()[0]

    def is_up(self) -> bool:
        return port_listening(int(self.cfg.get("port") or 7860))

    def health(self, smi: int = 1):
        code, j = http_json(f"http://127.0.0.1:{int(self.cfg.get('port') or 7860)}/health?smi={smi}", timeout=8)
        return code, j

    def start(self) -> bool:
        if self.is_up():
            self.log("Server đã chạy sẵn trên cổng %s." % self.cfg.get("port"))
            return True
        vbs = self.bg / "start_server_silent.vbs"
        py = self.bg / "server.py"
        if vbs.is_file():
            subprocess.Popen(["wscript.exe", str(vbs)], cwd=str(self.bg),
                             creationflags=0x08000000)
        elif py.is_file():
            subprocess.Popen([self.server_python(), str(py)], cwd=str(self.bg),
                             creationflags=0x08000000)
        else:
            self.log("Không thấy server.py / start_server_silent.vbs trong " + str(self.bg))
            return False
        for _ in range(40):
            time.sleep(0.25)
            if self.is_up():
                self.log("Server đã sẵn sàng.")
                return True
        self.log("Chờ server quá lâu — kiểm tra server.err trong bgremove.")
        return False

    def stop(self) -> None:
        if not self.is_up():
            return
        http_json(f"http://127.0.0.1:{int(self.cfg.get('port') or 7860)}/shutdown", timeout=3)
        for _ in range(30):
            time.sleep(0.2)
            if not self.is_up():
                break

    def unload(self, model: str = "all") -> None:
        http_json(f"http://127.0.0.1:{int(self.cfg.get('port') or 7860)}/unload?model={model}", timeout=60)
        if model in ("all", "lama"):
            http_json(f"http://127.0.0.1:{int(self.cfg.get('port') or 7860)}/unload?model=lama", timeout=60)

    def load(self, model: str = "hr") -> None:
        http_json(f"http://127.0.0.1:{int(self.cfg.get('port') or 7860)}/load?model={model}", timeout=300)

    def read_lan_token(self) -> str:
        p = self.bg / "lan.json"
        if not p.is_file():
            return ""
        try:
            return str(json.loads(p.read_text(encoding="utf-8-sig")).get("token") or "")
        except Exception:
            return ""

    def set_lan_enabled(self, enabled: bool) -> None:
        p = self.bg / "lan.json"
        if not p.is_file():
            return
        try:
            j = json.loads(p.read_text(encoding="utf-8-sig"))
            j["enabled"] = bool(enabled)
            p.write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            self.log("Không ghi được lan.json: %s" % e)

    def start_idle_watcher(self) -> None:
        self.stop_idle_watcher()
        self._idle_stop.clear()
        def loop():
            while not self._idle_stop.wait(20):
                try:
                    mins = float(self.cfg.get("idle_unload_min") or 0)
                    if mins <= 0 or not self.is_up():
                        continue
                    code, h = self.health(smi=0)
                    if code != 200 or not isinstance(h, dict):
                        continue
                    loaded = list(h.get("models_loaded") or [])
                    lama = (h.get("lama") or {}).get("loaded")
                    if not loaded and not lama:
                        continue
                    idle = h.get("idle_s")
                    if idle is None:
                        continue
                    if float(idle) >= mins * 60:
                        self.log("Idle %.0fs ≥ %g phút — gỡ model khỏi VRAM." % (float(idle), mins))
                        self.unload("all")
                except Exception as e:
                    self.log("idle watcher: %s" % e)
        self._idle_thread = threading.Thread(target=loop, name="idle-unload", daemon=True)
        self._idle_thread.start()

    def stop_idle_watcher(self) -> None:
        self._idle_stop.set()
        self._idle_thread = None

class BridgeController:
    """Start/stop local TodBotAgent ImageGen bridge (port 5683) on THIS PC."""
    def __init__(self, cfg: dict, log=None):
        self.cfg = cfg
        self.log = log or (lambda m: None)
        self._proc = None

    def bridge_dir(self) -> Path:
        d = self.cfg.get("bridge_dir") or ""
        if d and Path(d).is_dir():
            return Path(d)
        # client helper default
        for c in (Path(r"E:\Setup\Affinity Script\todbot-imagegen"),
                  Path(r"D:\LEARN\AI Local\Tod Workflow Design\day-1-foundation\integrations\todbot-imagegen"),
                  Path(r"C:\Users\Admin\affinity-dev\scripts\aiedit\bridgesrc\integrations\todbot-imagegen")):
            if c.is_dir():
                return c
        return Path(d) if d else Path()

    def is_up(self) -> bool:
        return port_listening(5683)

    def health(self):
        code, j = http_json("http://127.0.0.1:5683/health", timeout=3)
        return code, j

    def start(self) -> bool:
        if self.is_up():
            return True
        bdir = self.bridge_dir()
        script = bdir / "bridge.py"
        if not script.is_file():
            self.log("Không thấy bridge.py tại " + str(bdir))
            return False
        # prefer studio start ps1 when present
        studio = Path(self.cfg.get("studio_root") or "")
        ps1 = studio / "scripts" / "start-image-bridge.ps1"
        if ps1.is_file():
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                cwd=str(studio), creationflags=0x08000000)
        else:
            # run bridge.py with system python; ensure vendor on path via run helper if needed
            env = os.environ.copy()
            self._proc = subprocess.Popen(python_command(self.cfg.get('bridge_python')) + [str(script)], cwd=str(bdir.parent.parent) if "integrations" in str(bdir) else str(bdir),
                                          creationflags=0x08000000, env=env)
        for _ in range(40):
            time.sleep(0.25)
            if self.is_up():
                self.log("Bridge ImageGen (5683) đã sẵn sàng.")
                return True
        self.log("Không mở được bridge 5683.")
        return False

def discover_extension_dir(cfg: dict) -> Path | None:
    cands = []
    if cfg.get("extension_dir"):
        cands.append(Path(cfg["extension_dir"]))
    b = BridgeController(cfg).bridge_dir() / "extension"
    cands += [
        b,
        Path(r"E:\Setup\Affinity Script\todbot-imagegen\extension"),
        Path(r"C:\Users\Admin\affinity-dev\scripts\aiedit\bridgesrc\integrations\todbot-imagegen\extension"),
        Path(r"D:\LEARN\AI Local\Tod Workflow Design\day-1-foundation\integrations\todbot-imagegen\extension"),
    ]
    for c in cands:
        if c.is_dir() and (c / "imagegen_bg.js").is_file():
            return c
    return None

def read_ig_providers(ext_dir: Path) -> dict:
    """Parse providers from providers.json or fallback to imagegen_bg.js."""
    import re
    # 1. Ưu tiên đọc từ providers.json nếu có
    pj = ext_dir / "providers.json"
    if pj.is_file():
        try:
            data = json.loads(pj.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                out = {}
                for k, v in data.items():
                    if isinstance(v, dict):
                        out[k] = {
                            "name": v.get("name") or k.replace("-", " ").title(),
                            "start": v.get("url") or v.get("start") or "",
                            "models": list(v.get("models") or []),
                            "capabilities": list(v.get("capabilities") or []),
                        }
                    elif isinstance(v, list):
                        out[k] = {
                            "name": k.replace("-", " ").title(),
                            "start": "",
                            "models": list(v),
                            "capabilities": ["image"],
                        }
                if out:
                    return out
        except Exception:
            pass

    # 2. Fallback: Parse từ imagegen_bg.js
    p = ext_dir / "imagegen_bg.js"
    if not p.is_file():
        return {}
    text = p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"const IG_PROVIDERS\s*=\s*\{(.*?)\};", text, re.S)
    out = {}
    if not m:
        return out
    body = m.group(1)
    for name, start in re.findall(r"['\"]?([a-zA-Z0-9_-]+)['\"]?\s*:\s*\{\s*start:\s*['\"]([^'\"]+)['\"]", body):
        out[name] = {
            "name": name.replace("-", " ").title(),
            "start": start,
            "models": ["MAI-Image-2.6", "MAI-Image-2.6-Flash"] if name == "mai" else ["default"],
            "capabilities": ["image"],
        }
    return out

def read_manifest_matches(ext_dir: Path) -> list[dict]:
    try:
        man = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    rows = []
    for cs in man.get("content_scripts") or []:
        rows.append({"matches": cs.get("matches") or [], "js": cs.get("js") or []})
    return rows
