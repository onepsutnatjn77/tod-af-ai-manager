"""Windows autostart registration for Affinity AI Manager (starts hidden in tray)."""
import os
import sys
import winreg
from pathlib import Path

REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "AffinityAIManager"

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        # If in dist/AffinityAIManager/AffinityAIManager.exe
        if (exe.parent.parent / "ai_manager.py").is_file():
            return exe.parent.parent
        return exe.parent
    try:
        from core import HERE
        return Path(HERE).resolve()
    except Exception:
        return Path(__file__).resolve().parent

def get_autostart_cmd() -> str:
    base = get_base_dir()
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        return f'"{exe}" --tray'
    
    dist_exe = base / "dist" / "AffinityAIManager" / "AffinityAIManager.exe"
    if dist_exe.is_file():
        return f'"{dist_exe.resolve()}" --tray'
    
    vbs = base / "start_manager.vbs"
    if vbs.is_file():
        return f'wscript.exe "{vbs.resolve()}" --tray'
    
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.is_file():
        pyw = Path(sys.executable)
    script = base / "ai_manager.py"
    return f'"{pyw.resolve()}" "{script.resolve()}" --tray'

def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val and str(val).strip())
    except FileNotFoundError:
        return False
    except Exception:
        return False

def get_current_cmd() -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return str(val) if val else ""
    except Exception:
        return ""

def set_autostart(enabled: bool) -> tuple[bool, str]:
    try:
        if enabled:
            cmd = get_autostart_cmd()
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            return True, "Đã bật tự khởi động cùng Windows (chạy ẩn ở khay hệ thống)."
        else:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
            return True, "Đã tắt tự khởi động cùng Windows."
    except Exception as e:
        return False, f"Không thể lưu thiết lập khởi động cùng Windows: {e}"

if __name__ == "__main__":
    if "--enable" in sys.argv:
        ok, msg = set_autostart(True)
        print(msg)
    elif "--disable" in sys.argv:
        ok, msg = set_autostart(False)
        print(msg)
    elif "--status" in sys.argv:
        enabled = is_autostart_enabled()
        print(f"Autostart enabled: {enabled}")
        if enabled:
            print(f"Command: {get_current_cmd()}")
    else:
        print(f"Autostart enabled: {is_autostart_enabled()}")
        print(f"Target command: {get_autostart_cmd()}")
