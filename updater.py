# -*- coding: utf-8 -*-
"""GitHub Releases + LAN auto-update checker and staged Windows self-updater for Affinity AI Manager."""
from __future__ import annotations
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from core import HERE

DEFAULT_GITHUB_REPO = "onepsutnatjn77/tod-af-ai-manager"
DEFAULT_EXT_GITHUB_REPO = "onepsutnatjn77/tod-imagegen-extension"
USER_AGENT = "AffinityAIManager-Updater/1.0"


def local_version() -> dict:
    for p in (HERE / "version.json", HERE / "_internal" / "version.json"):
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8-sig"))
                return {
                    "version": str(d.get("version") or "3.2.0"),
                    "build": str(d.get("build") or "20261210.1"),
                    "title": str(d.get("title") or ""),
                    "notes": str(d.get("notes") or ""),
                }
            except Exception:
                pass
    return {"version": "3.2.0", "build": "20261210.1", "title": "", "notes": ""}


def _ver_tuple(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    return tuple(nums) if nums else (0,)


def is_newer(remote: dict, local: dict) -> bool:
    rv = _ver_tuple(remote.get("version", ""))
    lv = _ver_tuple(local.get("version", ""))
    if rv != lv:
        return rv > lv
    rb = str(remote.get("build") or "").strip()
    lb = str(local.get("build") or "").strip()
    return bool(rb and rb != lb and rb > lb)


def _http_get_json(url: str, headers: dict | None = None, timeout: int = 12) -> dict:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def show_update_prompt_dialog(info: dict, local: dict) -> bool:
    """Show native Windows Yes/No dialog asking user to install update now. Returns True if Yes."""
    if os.name != "nt":
        return False
    ver = info.get("version") or ""
    bld = info.get("build") or ""
    title = info.get("title") or ""
    notes = (info.get("notes") or "").strip()
    size_mb = round(int(info.get("size") or 0) / (1024 * 1024), 1)
    lines = [
        f"Đã có phiên bản mới: v{ver}" + (f" (build {bld})" if bld else ""),
        f"Phiên bản hiện tại: v{local.get('version', '')}" + (f" ({local.get('build', '')})" if local.get("build") else ""),
    ]
    if size_mb > 0:
        lines.append(f"Dung lượng tải: {size_mb} MB")
    if title:
        lines.append(f"\n{title}")
    if notes:
        lines.append(f"\nThay đổi:\n{notes[:500]}")
    lines.append("\nBấm Yes để tự động tải, cài đặt bản mới (xóa bản cũ) và khởi động lại ngay.")
    msg = "\n".join(lines)
    # MB_YESNO (0x4) | MB_ICONINFORMATION (0x40) | MB_SETFOREGROUND (0x10000) | MB_TOPMOST (0x40000)
    flags = 0x00000004 | 0x00000040 | 0x00010000 | 0x00040000
    res = ctypes.windll.user32.MessageBoxW(None, msg, "Affinity AI Manager — Có bản cập nhật mới", flags)
    return res == 6  # IDYES


class UpdateManager:
    def __init__(self, get_cfg, get_mode, log=None, on_quit=None, on_notify=None):
        self._get_cfg = get_cfg
        self._get_mode = get_mode
        self._log = log or (lambda m: None)
        self._on_quit = on_quit
        self._on_notify = on_notify
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._local = local_version()
        self._prompted_key = ""
        self._prompt_open = False
        self._state = {
            "local_version": self._local["version"],
            "local_build": self._local["build"],
            "available": False,
            "remote_version": "",
            "remote_build": "",
            "title": "",
            "notes": "",
            "size_mb": 0.0,
            "published_version": "",
            "published_build": "",
            "published_at": "",
            "source": "github",
            "github_repo": DEFAULT_GITHUB_REPO,
            "checking": False,
            "downloading": False,
            "applying": False,
            "progress_pct": 0,
            "error": "",
            "last_checked": "",
        }
        self._remote_manifest = {}

    def local(self) -> dict:
        return dict(self._local)

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _github_repo_and_headers(self) -> tuple[str, dict]:
        cfg = self._get_cfg() or {}
        repo = str(cfg.get("update_github_repo") or DEFAULT_GITHUB_REPO).strip().strip("/")
        tok = str(cfg.get("update_github_token") or os.environ.get("GITHUB_TOKEN") or "").strip()
        headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        return repo, headers

    def _lan_base_and_headers(self) -> tuple[str, dict]:
        cfg = self._get_cfg() or {}
        mode = self._get_mode()
        if mode == "maychu":
            port = int(cfg.get("port") or 7860)
            return f"http://127.0.0.1:{port}", {}
        host = str(cfg.get("server_host") or "").strip()
        if not host:
            return "", {}
        base = host.rstrip("/") if host.startswith("http") else f"http://{host}:7860"
        tok = str(cfg.get("server_token") or "").strip()
        headers = {"X-Token": tok} if tok else {}
        return base, headers

    def _fetch_github_release(self) -> dict:
        repo, headers = self._github_repo_and_headers()
        if not repo or "/" not in repo:
            raise RuntimeError("Chưa cấu hình GitHub repository hợp lệ.")
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            rel = _http_get_json(url, headers=headers, timeout=12)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"ok": True, "available": False, "source": "github", "repo": repo}
            raise RuntimeError(f"GitHub API lỗi HTTP {e.code}") from e

        assets = rel.get("assets") or []
        manifest_asset = None
        zip_asset = None
        for a in assets:
            name = str(a.get("name") or "").lower()
            if name == "manifest.json":
                manifest_asset = a
            elif name == "affinityaimanager_update.zip" or (name.endswith(".zip") and zip_asset is None):
                zip_asset = a

        if not zip_asset:
            return {"ok": True, "available": False, "source": "github", "repo": repo}

        manifest: dict = {}
        if manifest_asset and manifest_asset.get("browser_download_url"):
            try:
                manifest = _http_get_json(manifest_asset["browser_download_url"], headers=headers, timeout=12)
            except Exception:
                manifest = {}

        tag = str(rel.get("tag_name") or "").lstrip("vV").strip()
        version = str(manifest.get("version") or tag or "0.0.0").strip()
        build = str(manifest.get("build") or "").strip()
        title = str(manifest.get("title") or rel.get("name") or f"Phiên bản v{version}").strip()
        notes = str(manifest.get("notes") or rel.get("body") or "").strip()
        size = int(manifest.get("size") or zip_asset.get("size") or 0)
        sha256 = str(manifest.get("sha256") or "").strip().lower()
        published_at = str(manifest.get("published_at") or rel.get("published_at") or "").strip()
        download_url = str(zip_asset.get("browser_download_url") or "").strip()

        return {
            "ok": True,
            "available": bool(download_url),
            "source": "github",
            "repo": repo,
            "version": version,
            "build": build,
            "title": title,
            "notes": notes,
            "size": size,
            "sha256": sha256,
            "published_at": published_at,
            "download_url": download_url,
            "html_url": str(rel.get("html_url") or ""),
        }

    def _fetch_lan_release(self) -> dict:
        base, headers = self._lan_base_and_headers()
        if not base:
            return {"ok": False, "available": False, "error": "Chưa cấu hình máy chủ GPU trong Mạng LAN."}
        data = _http_get_json(base + "/lan/app/version", headers=headers, timeout=8)
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Máy chủ chưa trả thông tin phiên bản.")
        data["source"] = "lan"
        data["download_url"] = base + "/lan/app/download"
        return data

    def start(self) -> None:
        if any(a.endswith("-test") for a in sys.argv) or "--web-test" in sys.argv:
            return

        def loop():
            if self._stop.wait(6.0):
                return
            while not self._stop.is_set():
                try:
                    self.check_now(quiet=True, prompt_user=True)
                except Exception:
                    pass
                if self._stop.wait(300.0):
                    return

        threading.Thread(target=loop, name="update-checker", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _trigger_user_prompt(self, data: dict) -> None:
        key = f"{data.get('version', '')}|{data.get('build', '')}"
        with self._lock:
            if self._prompt_open or self._prompted_key == key:
                return
            if self._state["downloading"] or self._state["applying"]:
                return
            self._prompt_open = True
            self._prompted_key = key

        def ask():
            try:
                if self._on_notify:
                    try:
                        self._on_notify(
                            f"Có bản cập nhật mới v{data.get('version')} — Bấm Yes trên hộp thoại để tự cài đặt."
                        )
                    except Exception:
                        pass
                accepted = show_update_prompt_dialog(data, self._local)
                if accepted:
                    self._log(f"Người dùng xác nhận cập nhật lên v{data.get('version')}…")
                    self.apply_update(skip_recheck=True)
            except Exception as e:
                self._log(f"Lỗi hộp thoại cập nhật: {e}")
            finally:
                with self._lock:
                    self._prompt_open = False

        threading.Thread(target=ask, name="update-prompt", daemon=True).start()

    def check_now(self, quiet: bool = False, prompt_user: bool = False) -> dict:
        cfg = self._get_cfg() or {}
        source_pref = str(cfg.get("update_source") or "github").strip().lower()
        repo, _ = self._github_repo_and_headers()

        with self._lock:
            if self._state["downloading"] or self._state["applying"]:
                return {"ok": False, "message": "Đang tải hoặc áp dụng bản cập nhật."}
            self._state["checking"] = True
            self._state["error"] = ""
            self._state["github_repo"] = repo

        try:
            data = None
            err_gh = None
            if source_pref != "lan":
                try:
                    data = self._fetch_github_release()
                except Exception as e:
                    err_gh = e
            if data is None and self._get_mode() == "maykhach":
                try:
                    data = self._fetch_lan_release()
                except Exception:
                    if err_gh:
                        raise err_gh
                    raise
            if data is None:
                if err_gh:
                    raise err_gh
                data = {"ok": True, "available": False, "source": "github"}

            avail = bool(data.get("available"))
            newer = bool(avail and is_newer(data, self._local))
            with self._lock:
                self._remote_manifest = dict(data) if avail else {}
                self._state.update(
                    checking=False,
                    last_checked=time.strftime("%H:%M:%S"),
                    source=str(data.get("source") or "github"),
                    github_repo=repo,
                    published_version=str(data.get("version") or "") if avail else "",
                    published_build=str(data.get("build") or "") if avail else "",
                    published_at=str(data.get("published_at") or "") if avail else "",
                    available=newer,
                    remote_version=str(data.get("version") or "") if newer else "",
                    remote_build=str(data.get("build") or "") if newer else "",
                    title=str(data.get("title") or ""),
                    notes=str(data.get("notes") or ""),
                    size_mb=round(int(data.get("size") or 0) / (1024 * 1024), 1),
                    error="",
                )
            if newer:
                if prompt_user:
                    self._trigger_user_prompt(data)
                return {
                    "ok": True,
                    "available": True,
                    "message": f"Có bản cập nhật mới v{data.get('version')} ({data.get('build')}).",
                }
            return {
                "ok": True,
                "available": False,
                "message": f"Bạn đang dùng bản mới nhất (v{self._local['version']}).",
            }
        except Exception as e:
            msg = str(e)
            with self._lock:
                self._state["checking"] = False
                if not quiet:
                    self._state["error"] = msg
            return {"ok": False, "message": f"Chưa kiểm tra được cập nhật: {msg}"}

    def apply_update(self, skip_recheck: bool = False) -> dict:
        if not skip_recheck:
            chk = self.check_now(quiet=False, prompt_user=False)
            if not chk.get("ok"):
                return chk
        with self._lock:
            if not self._state["available"] or not self._remote_manifest:
                return {"ok": False, "message": "Hiện chưa có bản cập nhật mới hơn."}
            if self._state["downloading"] or self._state["applying"]:
                return {"ok": False, "message": "Đang tải hoặc áp dụng cập nhật…"}
            self._state["downloading"] = True
            self._state["progress_pct"] = 5
            self._state["error"] = ""
            manifest = dict(self._remote_manifest)

        if self._on_notify:
            try:
                self._on_notify(
                    f"Đang tải bản cập nhật v{manifest.get('version')}… App sẽ tự cài và khởi động lại."
                )
            except Exception:
                pass

        def worker():
            staging = HERE / "_update_staging"
            zip_path = staging / "update.zip"
            extract_dir = staging / "extracted"
            try:
                src_type = str(manifest.get("source") or "github")
                download_url = str(manifest.get("download_url") or "").strip()
                if not download_url:
                    raise RuntimeError("Không tìm thấy đường dẫn tải gói cập nhật.")
                if src_type == "lan":
                    _, headers = self._lan_base_and_headers()
                else:
                    _, headers = self._github_repo_and_headers()
                    headers = dict(headers)
                    headers["Accept"] = "application/octet-stream"

                shutil.rmtree(staging, ignore_errors=True)
                staging.mkdir(parents=True, exist_ok=True)

                req = urllib.request.Request(download_url, headers=headers, method="GET")
                total = int(manifest.get("size") or 0)
                got = 0
                h = hashlib.sha256()
                with urllib.request.urlopen(req, timeout=300) as r, open(zip_path, "wb") as f:
                    if not total:
                        total = int(r.headers.get("Content-Length") or 0)
                    while True:
                        chunk = r.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        if total > 0:
                            with self._lock:
                                self._state["progress_pct"] = min(85, max(5, round(got / total * 85)))

                expected_sha = str(manifest.get("sha256") or "").lower().strip()
                actual_sha = h.hexdigest().lower()
                if expected_sha and actual_sha != expected_sha:
                    raise RuntimeError("Gói cập nhật tải về bị sai mã kiểm tra SHA256.")

                with self._lock:
                    self._state["progress_pct"] = 90
                with zipfile.ZipFile(zip_path) as z:
                    if z.testzip() is not None:
                        raise RuntimeError("File ZIP cập nhật bị hỏng.")
                    z.extractall(extract_dir)

                src_root = extract_dir / "ai-manager"
                if not src_root.is_dir():
                    src_root = extract_dir
                if not (src_root / "version.json").is_file() and not (src_root / "dist" / "AffinityAIManager" / "AffinityAIManager.exe").is_file():
                    raise RuntimeError("Gói cập nhật không hợp lệ (thiếu version.json hoặc AffinityAIManager.exe).")

                with self._lock:
                    self._state["downloading"] = False
                    self._state["applying"] = True
                    self._state["progress_pct"] = 95

                ps_path = staging / "apply_update.ps1"
                start_hidden = any(a in sys.argv for a in ("--tray", "--hidden", "--minimized", "--startup", "--background"))
                relaunch_args = "--tray" if start_hidden else ""
                ps_code = f"""$ErrorActionPreference = 'Stop'
$parentPid = {os.getpid()}
$here = '{str(HERE).replace("'", "''")}'
$srcRoot = '{str(src_root).replace("'", "''")}'
$staging = '{str(staging).replace("'", "''")}'

for ($i = 0; $i -lt 45; $i++) {{
    if (-not (Get-Process -Id $parentPid -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 300
}}
if (Get-Process -Id $parentPid -ErrorAction SilentlyContinue) {{
    Stop-Process -Id $parentPid -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 800
}}
# Stop any other AffinityAIManager.exe running from this folder so old files can be replaced/deleted cleanly
Get-Process -Name 'AffinityAIManager' -ErrorAction SilentlyContinue | ForEach-Object {{
    try {{
        if ($_.Path -and $_.Path.StartsWith($here, [System.StringComparison]::OrdinalIgnoreCase)) {{
            Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        }}
    }} catch {{}}
}}
Start-Sleep -Milliseconds 500

$skipDirs = @('dist', 'data', 'webview_cache', '_update_staging', 'build', 'build-folder-picker-20261206', 'dist-folder-picker-20261206', 'build-clipboard-1215', 'dist-clipboard-1215')
$skipFiles = @('config.json', 'provider_keys.json', 'return_queue.json')

Get-ChildItem -LiteralPath $srcRoot -Force | ForEach-Object {{
    if ($_.PSIsContainer) {{
        if ($skipDirs -notcontains $_.Name) {{
            $dst = Join-Path $here $_.Name
            robocopy $_.FullName $dst /MIR /NFL /NDL /NJH /NJS | Out-Null
        }}
    }} else {{
        if ($skipFiles -notcontains $_.Name) {{
            Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $here $_.Name) -Force
        }}
    }}
}}

$srcDist = Join-Path $srcRoot 'dist\\AffinityAIManager'
if (Test-Path $srcDist) {{
    robocopy $srcDist (Join-Path $here 'dist\\AffinityAIManager') /MIR /NFL /NDL /NJH /NJS | Out-Null
    # Remove old legacy dist folders so only the clean updated EXE remains
    foreach ($legacy in @('dist-folder-picker-20261206', 'dist-clipboard-1215')) {{
        $lp = Join-Path $here $legacy
        if (Test-Path $lp) {{
            Remove-Item -LiteralPath $lp -Recurse -Force -ErrorAction SilentlyContinue
        }}
    }}
}}

$vbs = Join-Path $here 'start_manager.vbs'
$exe = Join-Path $here 'dist\\AffinityAIManager\\AffinityAIManager.exe'
$argStr = '{relaunch_args}'
if (Test-Path $vbs) {{
    if ($argStr) {{
        Start-Process wscript.exe -ArgumentList ('"' + $vbs + '" ' + $argStr) -WorkingDirectory $here
    }} else {{
        Start-Process wscript.exe -ArgumentList ('"' + $vbs + '"') -WorkingDirectory $here
    }}
}} elseif (Test-Path $exe) {{
    if ($argStr) {{ Start-Process $exe -ArgumentList $argStr -WorkingDirectory $here }} else {{ Start-Process $exe -WorkingDirectory $here }}
}}

Start-Sleep -Seconds 2
Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
"""
                ps_path.write_text(ps_code, encoding="utf-8")
                subprocess.Popen(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(ps_path)],
                    cwd=str(HERE),
                    creationflags=0x08000000 | 0x00000008 | 0x00000200,
                )
                self._log(f"Đang áp dụng bản cập nhật v{manifest.get('version')} và khởi động lại Manager…")
                time.sleep(0.5)
                if self._on_quit:
                    self._on_quit()
            except Exception as e:
                self._log(f"Lỗi cập nhật: {e}")
                with self._lock:
                    self._state.update(downloading=False, applying=False, progress_pct=0, error=str(e))

        threading.Thread(target=worker, name="apply-update", daemon=True).start()
        return {"ok": True, "message": f"Đang tải bản cập nhật v{manifest.get('version')} từ GitHub…"}

    def publish_local_update(self) -> dict:
        if self._get_mode() != "maychu":
            return {"ok": False, "message": "Chỉ máy chủ GPU mới phát hành gói cập nhật LAN."}
        try:
            import publish_update
            cfg = self._get_cfg() or {}
            bg_dir = Path(cfg.get("bgremove_dir") or r"D:\affinity-dev\bgremove")
            m = publish_update.publish(HERE, bg_dir / "updates")
            self.check_now(quiet=True)
            return {"ok": True, "message": f"Đã phát hành bản LAN v{m['version']} ({round(m['size'] / (1024 * 1024), 1)} MB).", "manifest": m}
        except Exception as e:
            return {"ok": False, "message": f"Chưa phát hành được bản LAN: {e}"}


class ExtensionUpdateManager:
    """GitHub Releases auto-updater for TodBotAgent Chrome Extension + Local Bridge."""

    def __init__(self, get_cfg, log=None, on_notify=None):
        self._get_cfg = get_cfg
        self._log = log or (lambda m: None)
        self._on_notify = on_notify
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._prompted_key = ""
        self._prompt_open = False
        self._remote_manifest: dict = {}
        self._state = {
            "local_version": "",
            "ext_dir": "",
            "available": False,
            "remote_version": "",
            "remote_build": "",
            "title": "",
            "notes": "",
            "size_kb": 0.0,
            "github_repo": DEFAULT_EXT_GITHUB_REPO,
            "checking": False,
            "downloading": False,
            "applying": False,
            "progress_pct": 0,
            "error": "",
            "last_checked": "",
        }
        self._refresh_local()

    def _find_ext_dir(self) -> Path | None:
        try:
            import core
            return core.discover_extension_dir(self._get_cfg() or {})
        except Exception:
            return None

    def _refresh_local(self) -> tuple[Path | None, str]:
        ext_dir = self._find_ext_dir()
        ver = ""
        if ext_dir and (ext_dir / "manifest.json").is_file():
            try:
                d = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8-sig"))
                ver = str(d.get("version") or "").strip()
            except Exception:
                pass
        with self._lock:
            self._state["local_version"] = ver
            self._state["ext_dir"] = str(ext_dir) if ext_dir else ""
        return ext_dir, ver

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _repo_and_headers(self) -> tuple[str, dict]:
        cfg = self._get_cfg() or {}
        repo = str(cfg.get("ext_github_repo") or DEFAULT_EXT_GITHUB_REPO).strip().strip("/")
        tok = str(cfg.get("update_github_token") or os.environ.get("GITHUB_TOKEN") or "").strip()
        headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        return repo, headers

    def start(self) -> None:
        if any(a.endswith("-test") for a in sys.argv) or "--web-test" in sys.argv:
            return

        def loop():
            if self._stop.wait(10.0):
                return
            while not self._stop.is_set():
                try:
                    self.check_now(quiet=True, prompt_user=True)
                except Exception:
                    pass
                if self._stop.wait(300.0):
                    return

        threading.Thread(target=loop, name="ext-update-checker", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _trigger_prompt(self, data: dict, local_ver: str) -> None:
        key = f"{data.get('version', '')}|{data.get('build', '')}"
        with self._lock:
            if self._prompt_open or self._prompted_key == key:
                return
            if self._state["downloading"] or self._state["applying"]:
                return
            self._prompt_open = True
            self._prompted_key = key

        def ask():
            try:
                if os.name != "nt":
                    return
                ver = data.get("version") or ""
                notes = (data.get("notes") or "").strip()
                size_kb = round(int(data.get("size") or 0) / 1024, 1)
                msg = (
                    f"Extension TodBotAgent đã có bản mới: v{ver}\n"
                    f"Phiên bản hiện tại: v{local_ver or '?'}\n"
                    f"Dung lượng: {size_kb} KB\n"
                    + (f"\nThay đổi:\n{notes[:450]}\n" if notes else "")
                    + "\nBấm Yes để tự động tải, cập nhật Extension + Bridge (xóa file cũ) và tự tải lại trong Chrome."
                )
                flags = 0x00000004 | 0x00000040 | 0x00010000 | 0x00040000
                res = ctypes.windll.user32.MessageBoxW(None, msg, "TodBotAgent Extension — Có bản cập nhật mới", flags)
                if res == 6:
                    self.apply_update(skip_recheck=True)
            except Exception as e:
                self._log(f"Lỗi hộp thoại cập nhật Extension: {e}")
            finally:
                with self._lock:
                    self._prompt_open = False

        threading.Thread(target=ask, name="ext-update-prompt", daemon=True).start()

    def check_now(self, quiet: bool = False, prompt_user: bool = False) -> dict:
        ext_dir, local_ver = self._refresh_local()
        repo, headers = self._repo_and_headers()
        if not ext_dir:
            with self._lock:
                self._state.update(checking=False, error="" if quiet else "Chưa tìm thấy thư mục extension TodBotAgent.")
            return {"ok": False, "message": "Chưa tìm thấy thư mục extension TodBotAgent trên máy này."}

        with self._lock:
            if self._state["downloading"] or self._state["applying"]:
                return {"ok": False, "message": "Đang cập nhật Extension…"}
            self._state["checking"] = True
            self._state["error"] = ""
            self._state["github_repo"] = repo

        try:
            url = f"https://api.github.com/repos/{repo}/releases/latest"
            try:
                rel = _http_get_json(url, headers=headers, timeout=12)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    with self._lock:
                        self._state.update(checking=False, available=False, last_checked=time.strftime("%H:%M:%S"))
                    return {"ok": True, "available": False, "message": f"Extension đang ở bản mới nhất (v{local_ver})."}
                raise RuntimeError(f"GitHub API lỗi HTTP {e.code}") from e

            assets = rel.get("assets") or []
            manifest_asset = next((a for a in assets if str(a.get("name") or "").lower() == "manifest.json"), None)
            zip_asset = next((a for a in assets if str(a.get("name") or "").lower().endswith(".zip")), None)
            if not zip_asset:
                with self._lock:
                    self._state.update(checking=False, available=False, last_checked=time.strftime("%H:%M:%S"))
                return {"ok": True, "available": False, "message": f"Extension đang ở bản mới nhất (v{local_ver})."}

            manifest: dict = {}
            if manifest_asset and manifest_asset.get("browser_download_url"):
                try:
                    manifest = _http_get_json(manifest_asset["browser_download_url"], headers=headers, timeout=12)
                except Exception:
                    manifest = {}

            tag = str(rel.get("tag_name") or "").lstrip("vV").strip()
            version = str(manifest.get("version") or tag or "0.0.0").strip()
            build = str(manifest.get("build") or "").strip()
            title = str(manifest.get("title") or rel.get("name") or f"Extension v{version}").strip()
            notes = str(manifest.get("notes") or rel.get("body") or "").strip()
            size = int(manifest.get("size") or zip_asset.get("size") or 0)
            sha256 = str(manifest.get("sha256") or "").strip().lower()
            download_url = str(zip_asset.get("browser_download_url") or "").strip()

            data = {
                "version": version,
                "build": build,
                "title": title,
                "notes": notes,
                "size": size,
                "sha256": sha256,
                "download_url": download_url,
            }
            newer = bool(download_url and is_newer({"version": version, "build": ""}, {"version": local_ver, "build": ""}))
            with self._lock:
                self._remote_manifest = data if download_url else {}
                self._state.update(
                    checking=False,
                    last_checked=time.strftime("%H:%M:%S"),
                    available=newer,
                    remote_version=version if newer else "",
                    remote_build=build if newer else "",
                    title=title,
                    notes=notes,
                    size_kb=round(size / 1024, 1),
                    error="",
                )
            if newer:
                if prompt_user:
                    self._trigger_prompt(data, local_ver)
                return {"ok": True, "available": True, "message": f"Extension có bản mới v{version}."}
            return {"ok": True, "available": False, "message": f"Extension đang ở bản mới nhất (v{local_ver})."}
        except Exception as e:
            msg = str(e)
            with self._lock:
                self._state["checking"] = False
                if not quiet:
                    self._state["error"] = msg
            return {"ok": False, "message": f"Chưa kiểm tra được Extension: {msg}"}

    def apply_update(self, skip_recheck: bool = False) -> dict:
        if not skip_recheck:
            chk = self.check_now(quiet=False, prompt_user=False)
            if not chk.get("ok"):
                return chk
        ext_dir, _ = self._refresh_local()
        if not ext_dir:
            return {"ok": False, "message": "Không tìm thấy thư mục extension."}
        with self._lock:
            if not self._state["available"] or not self._remote_manifest:
                return {"ok": False, "message": "Extension chưa có bản cập nhật mới hơn."}
            if self._state["downloading"] or self._state["applying"]:
                return {"ok": False, "message": "Đang cập nhật Extension…"}
            self._state["downloading"] = True
            self._state["progress_pct"] = 10
            self._state["error"] = ""
            manifest = dict(self._remote_manifest)

        def worker():
            root_dir = ext_dir.parent
            staging = HERE / "_ext_update_staging"
            zip_path = staging / "ext_update.zip"
            extract_dir = staging / "extracted"
            try:
                _, headers = self._repo_and_headers()
                headers = dict(headers)
                headers["Accept"] = "application/octet-stream"
                shutil.rmtree(staging, ignore_errors=True)
                staging.mkdir(parents=True, exist_ok=True)

                req = urllib.request.Request(manifest["download_url"], headers=headers, method="GET")
                h = hashlib.sha256()
                with urllib.request.urlopen(req, timeout=120) as r, open(zip_path, "wb") as f:
                    while True:
                        chunk = r.read(128 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        h.update(chunk)
                with self._lock:
                    self._state["progress_pct"] = 65

                expected_sha = str(manifest.get("sha256") or "").lower().strip()
                if expected_sha and h.hexdigest().lower() != expected_sha:
                    raise RuntimeError("File ZIP Extension sai mã SHA256.")

                with zipfile.ZipFile(zip_path) as z:
                    if z.testzip() is not None:
                        raise RuntimeError("File ZIP Extension bị hỏng.")
                    z.extractall(extract_dir)

                src_root = extract_dir / "todbot-imagegen"
                if not src_root.is_dir():
                    src_root = extract_dir
                src_ext = src_root / "extension"
                if not (src_ext / "manifest.json").is_file():
                    raise RuntimeError("Gói Extension thiếu extension/manifest.json.")

                with self._lock:
                    self._state["downloading"] = False
                    self._state["applying"] = True
                    self._state["progress_pct"] = 85

                # Mirror extension/ while preserving machine-local bridge-config.js
                subprocess.run(
                    ["robocopy", str(src_ext), str(ext_dir), "/MIR", "/XF", "bridge-config.js", "/NFL", "/NDL", "/NJH", "/NJS"],
                    creationflags=0x08000000,
                )
                # Copy top-level bridge files while preserving bridge-config.json / data / sqlite
                skip_top = {"bridge-config.json", "extension-id.txt", "queue.sqlite"}
                for item in src_root.iterdir():
                    if item.is_file() and item.name not in skip_top:
                        shutil.copy2(item, root_dir / item.name)

                # Ask running bridge to trigger chrome.runtime.reload() in Chrome
                try:
                    cfg_path = root_dir / "bridge-config.json"
                    if cfg_path.is_file():
                        bcfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
                        btok = str(bcfg.get("token") or "").strip()
                        if btok:
                            rreq = urllib.request.Request(
                                "http://127.0.0.1:5683/api/extension/reload",
                                data=b"{}",
                                headers={"X-Bridge-Token": btok, "Content-Type": "application/json"},
                                method="POST",
                            )
                            urllib.request.urlopen(rreq, timeout=5).close()
                except Exception:
                    pass

                shutil.rmtree(staging, ignore_errors=True)
                _, new_ver = self._refresh_local()
                with self._lock:
                    self._state.update(
                        downloading=False,
                        applying=False,
                        available=False,
                        remote_version="",
                        progress_pct=100,
                        error="",
                    )
                msg = f"Đã cập nhật TodBotAgent Extension lên v{new_ver or manifest.get('version')} và gửi lệnh tải lại Chrome."
                self._log(msg)
                if self._on_notify:
                    try:
                        self._on_notify(msg)
                    except Exception:
                        pass
            except Exception as e:
                self._log(f"Lỗi cập nhật Extension: {e}")
                with self._lock:
                    self._state.update(downloading=False, applying=False, progress_pct=0, error=str(e))

        threading.Thread(target=worker, name="apply-ext-update", daemon=True).start()
        return {"ok": True, "message": f"Đang tải & cập nhật Extension v{manifest.get('version')}…"}
