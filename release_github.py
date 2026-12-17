# -*- coding: utf-8 -*-
"""Build (optional), package, and publish AffinityAIManager_update.zip + manifest.json to GitHub Releases."""
from __future__ import annotations
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import publish_update

ROOT = Path(r"D:\affinity-dev\ai-manager")
REPO = "onepsutnatjn77/tod-af-ai-manager"
OUT_DIR = ROOT / "_release_out"
VENV_PYINSTALLER = Path(r"D:\affinity-dev\ai-manager-venv\Scripts\pyinstaller.exe")


def update_version_json(version: str | None, build: str | None, title: str | None, notes: str | None) -> dict:
    vp = ROOT / "version.json"
    meta = json.loads(vp.read_text(encoding="utf-8-sig")) if vp.is_file() else {}
    if version:
        meta["version"] = version.lstrip("vV").strip()
    if build:
        meta["build"] = build.strip()
    elif version:
        meta["build"] = time.strftime("%Y%m%d.1")
    if title is not None:
        meta["title"] = title.strip()
    if notes is not None:
        meta["notes"] = notes.strip()
    vp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def run_build() -> None:
    if not VENV_PYINSTALLER.is_file():
        raise FileNotFoundError(f"Không tìm thấy PyInstaller tại {VENV_PYINSTALLER}")
    cmd = [
        str(VENV_PYINSTALLER),
        "--noconfirm",
        "--clean",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        str(ROOT / "AffinityAIManager.spec"),
    ]
    print(">>> Building EXE:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def upload_via_api(repo: str, token: str, tag: str, title: str, notes: str, files: list[Path]) -> str:
    headers = {
        "User-Agent": "AffinityAIManager-Release/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
    }
    api_base = f"https://api.github.com/repos/{repo}/releases"
    # Check if release for tag already exists
    rel = None
    try:
        req = urllib.request.Request(f"{api_base}/tags/{tag}", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise

    if rel is None:
        payload = json.dumps({
            "tag_name": tag,
            "name": title or tag,
            "body": notes or "",
            "draft": False,
            "prerelease": False,
        }).encode("utf-8")
        req = urllib.request.Request(api_base, data=payload, headers={**headers, "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.loads(r.read().decode("utf-8"))

    # Remove existing assets with same names
    existing = {a["name"]: a["id"] for a in rel.get("assets") or []}
    for f in files:
        if f.name in existing:
            del_req = urllib.request.Request(f"{api_base}/assets/{existing[f.name]}", headers=headers, method="DELETE")
            urllib.request.urlopen(del_req, timeout=20).close()

    upload_base = rel["upload_url"].split("{")[0]
    for f in files:
        ctype = "application/json" if f.suffix == ".json" else "application/zip"
        data = f.read_bytes()
        up_req = urllib.request.Request(
            f"{upload_base}?name={f.name}",
            data=data,
            headers={**headers, "Content-Type": ctype, "Content-Length": str(len(data))},
            method="POST",
        )
        with urllib.request.urlopen(up_req, timeout=300) as r:
            res = json.loads(r.read().decode("utf-8"))
            print(f"    Uploaded {f.name} -> {res.get('browser_download_url')}")
    return str(rel.get("html_url") or "")


def _get_git_credential_token(owner: str = "") -> str:
    """Ask Git Credential Manager for the already-authenticated github.com token (never logged)."""
    payload = "protocol=https\nhost=github.com\n"
    if owner:
        payload += f"username={owner}\n"
    payload += "\n"
    try:
        p = subprocess.run(
            ["git", "credential", "fill"],
            input=payload,
            text=True,
            capture_output=True,
            timeout=15,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
        )
        if p.returncode == 0:
            for line in p.stdout.splitlines():
                if line.startswith("password="):
                    return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return ""


def main() -> None:
    ap = argparse.ArgumentParser(description="Package & publish Affinity AI Manager release to GitHub.")
    ap.add_argument("--build", action="store_true", help="Rebuild EXE with PyInstaller before packaging.")
    ap.add_argument("--version", help="New version string, e.g. 3.2.2")
    ap.add_argument("--build-id", help="Optional build ID, e.g. 20261217.1")
    ap.add_argument("--title", help="Release title")
    ap.add_argument("--notes", help="Release notes")
    ap.add_argument("--repo", default=REPO, help=f"GitHub owner/repo (default: {REPO})")
    ap.add_argument("--no-upload", action="store_true", help="Only build & package into _release_out/")
    args = ap.parse_args()

    meta = update_version_json(args.version, args.build_id, args.title, args.notes)
    if args.build:
        run_build()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = publish_update.publish(ROOT, OUT_DIR)
    zip_path = OUT_DIR / manifest["filename"]
    manifest_path = OUT_DIR / "manifest.json"
    print(f">>> Packaged v{manifest['version']} ({manifest['build']}) -> {zip_path} ({round(manifest['size']/(1024*1024), 1)} MB)")
    print(f"    SHA256: {manifest['sha256']}")

    if args.no_upload:
        return

    tag = f"v{manifest['version']}"
    title = f"v{manifest['version']} — {manifest.get('title') or 'Affinity AI Manager'}"
    notes = manifest.get("notes") or ""

    owner = args.repo.split("/", 1)[0] if "/" in args.repo else ""
    token = os.environ.get("GITHUB_TOKEN", "").strip() or _get_git_credential_token(owner)
    if token:
        url = upload_via_api(args.repo, token, tag, title, notes, [zip_path, manifest_path])
        print(f">>> Published GitHub Release: {url}")
        return

    if shutil.which("gh"):
        cmd = ["gh", "release", "create", tag, str(zip_path), str(manifest_path), "--repo", args.repo, "--title", title, "--notes", notes]
        subprocess.run(cmd, cwd=str(ROOT), check=True)
        return

    print("\n[!] Chưa có GITHUB_TOKEN hoặc gh CLI để upload tự động.")
    print(f"    File đã đóng gói sẵn tại: {OUT_DIR}")
    print(f"    Tải 2 file lên: https://github.com/{args.repo}/releases/new?tag={tag}")


if __name__ == "__main__":
    main()
