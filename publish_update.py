# -*- coding: utf-8 -*-
"""Build and publish a clean LAN update package into bgremove/updates/."""
from __future__ import annotations
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path

ROOT = Path(r"D:\affinity-dev\ai-manager")
DEFAULT_UPDATES_DIR = Path(r"D:\affinity-dev\bgremove\updates")

TOP_FILES = [
    "ai_manager.py",
    "autostart.py",
    "clipboard_guard.py",
    "core.py",
    "desktop.py",
    "editor.py",
    "flicker_test.py",
    "legacy_ui.py",
    "package_client.py",
    "progress_owner.py",
    "prompt_store.py",
    "proxy.py",
    "publish_update.py",
    "queue_focus_test.py",
    "queue_progress.py",
    "queue_test.py",
    "release_github.py",
    "routing.py",
    "updater.py",
    "ui31_deep_test.py",
    "ui31_test.py",
    "web_test.py",
    "config.default.json",
    "version.json",
    "start_manager.vbs",
    "README.txt",
    "AGENT.md",
    "AffinityAIManager.spec",
]

FOLDERS = ["native", "web", "scripts", "helper_ui_patch", "dist/AffinityAIManager"]
SKIP_PARTS = (".bak_", "__pycache__", "provider_keys", "webview_cache", "_update_staging")
SKIP_NAMES = ("ActivateWindow.exe", "ActivateWindow.cs", "config.json", "return_queue.json")


def read_local_version(root: Path = ROOT) -> dict:
    vp = root / "version.json"
    if vp.is_file():
        return json.loads(vp.read_text(encoding="utf-8-sig"))
    return {"version": "3.2.0", "build": "20261210.1", "title": "", "notes": ""}


def collect_files(root: Path = ROOT) -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for name in TOP_FILES:
        p = root / name
        if p.is_file():
            files.append((p, f"ai-manager/{name}"))
    for folder in FOLDERS:
        base = root / folder
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if p.name in SKIP_NAMES or any(x in rel.lower() for x in SKIP_PARTS):
                continue
            files.append((p, f"ai-manager/{rel}"))
    return files


def publish(root: Path = ROOT, updates_dir: Path = DEFAULT_UPDATES_DIR) -> dict:
    dist_exe = root / "dist" / "AffinityAIManager" / "AffinityAIManager.exe"
    if not dist_exe.is_file():
        raise FileNotFoundError(f"Chưa thấy bản build tại {dist_exe}")

    updates_dir.mkdir(parents=True, exist_ok=True)
    meta = read_local_version(root)
    files = collect_files(root)
    zip_name = "AffinityAIManager_update.zip"
    tmp_zip = updates_dir / (zip_name + ".tmp")
    out_zip = updates_dir / zip_name

    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, arc in files:
            z.write(src, arc)

    with zipfile.ZipFile(tmp_zip) as z:
        if z.testzip() is not None:
            raise RuntimeError("Gói cập nhật bị lỗi kiểm tra CRC.")
        names = z.namelist()
        if any("provider_keys" in n.lower() or "config.json" == Path(n).name.lower() for n in names):
            raise RuntimeError("Từ chối đóng gói vì phát hiện file cấu hình/khóa nhạy cảm.")

    h = hashlib.sha256()
    with open(tmp_zip, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    sha256 = h.hexdigest()
    size = tmp_zip.stat().st_size

    os.replace(tmp_zip, out_zip)
    manifest = {
        "version": str(meta.get("version") or "3.2.0"),
        "build": str(meta.get("build") or ""),
        "title": str(meta.get("title") or ""),
        "notes": str(meta.get("notes") or ""),
        "filename": zip_name,
        "size": size,
        "sha256": sha256,
        "entries": len(names),
        "published_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    tmp_m = updates_dir / "manifest.json.tmp"
    tmp_m.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_m, updates_dir / "manifest.json")
    return manifest


if __name__ == "__main__":
    m = publish()
    print(json.dumps(m, ensure_ascii=False, indent=2))
