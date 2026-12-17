"""Small always-on-top, NEVER-ACTIVATING progress window for TodBot ImageGen edits.
(Affinity is frozen during the synchronous call, so the helper shows progress in its own process.)

Run:  pythonw progress_window.py <state.json>
The helper (todbot.py) rewrites <state.json> atomically:
  {"t0": epoch, "provider": "ChatGPT", "stage": "<code>", "caption": "<vi>", "pct": 0..100|null,
   "expect_s": 90, "hb": epoch, "final": null|"done"|"error", "error": "<vi>"}

Pure Win32 via ctypes (no Tk): WS_POPUP + WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TOPMOST, shown with
SW_SHOWNOACTIVATE / SWP_NOACTIVATE, WM_MOUSEACTIVATE -> MA_NOACTIVATE. Nothing here ever calls
SetForegroundWindow/SetFocus/SetActiveWindow, so keyboard focus stays in Affinity, also when it closes.
Closes itself: done (1.5 s), error (~8 s), state file gone (3 s), heartbeat stale (90 s), 20 min cap.
"""
import ctypes, json, math, os, sys, time
from ctypes import wintypes as W
from progress_owner import manager_active

STATE = sys.argv[1] if len(sys.argv) > 1 else ""
LOG = os.environ.get("TODBOT_PROGRESS_LOG")    # test hook: foreground-window checks
SNAP = os.environ.get("TODBOT_PROGRESS_SNAP")  # test hook: capture of this window's own rectangle

u32, g32, k32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.DefWindowProcW.restype = LRESULT
u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
u32.CreateWindowExW.restype = W.HWND
u32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
u32.GetForegroundWindow.restype = W.HWND
u32.BeginPaint.restype = W.HDC
g32.CreateCompatibleDC.restype = W.HDC
g32.CreateCompatibleDC.argtypes = [W.HDC]
g32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
g32.CreateSolidBrush.argtypes = [W.COLORREF]
u32.LoadCursorW.argtypes = [W.HINSTANCE, ctypes.c_void_p]
u32.LoadCursorW.restype = W.HANDLE
u32.TranslateMessage.argtypes = [ctypes.c_void_p]
u32.DispatchMessageW.argtypes = [ctypes.c_void_p]
u32.GetMessageW.argtypes = [ctypes.c_void_p, W.HWND, W.UINT, W.UINT]
u32.RegisterClassExW.argtypes = [ctypes.c_void_p]
g32.CreateCompatibleBitmap.restype = W.HBITMAP
g32.CreateFontW.restype = W.HFONT
g32.CreateSolidBrush.restype = W.HBRUSH
g32.SelectObject.restype = W.HGDIOBJ
g32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]
g32.DeleteObject.argtypes = [W.HGDIOBJ]
u32.FillRect.argtypes = [W.HDC, ctypes.POINTER(W.RECT), W.HBRUSH]
u32.DrawTextW.argtypes = [W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT]
g32.BitBlt.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HDC, ctypes.c_int,
                       ctypes.c_int, W.DWORD]
g32.DeleteDC.argtypes = [W.HDC]
u32.EndPaint.argtypes = [W.HWND, ctypes.c_void_p]
u32.BeginPaint.argtypes = [W.HWND, ctypes.c_void_p]
u32.InvalidateRect.argtypes = [W.HWND, ctypes.c_void_p, W.BOOL]
u32.SetTimer.argtypes = [W.HWND, ctypes.c_size_t, W.UINT, ctypes.c_void_p]
u32.KillTimer.argtypes = [W.HWND, ctypes.c_size_t]
u32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
u32.DestroyWindow.argtypes = [W.HWND]
g32.SetTextColor.argtypes = [W.HDC, W.COLORREF]
g32.SetBkMode.argtypes = [W.HDC, ctypes.c_int]
k32.GetModuleHandleW.restype = W.HMODULE

WS_POPUP = 0x80000000
WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = 0x08000000, 0x00000080, 0x00000008
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40
WM_DESTROY, WM_PAINT, WM_ERASEBKGND, WM_TIMER, WM_MOUSEACTIVATE = 0x2, 0xF, 0x14, 0x113, 0x21
MA_NOACTIVATE = 3
DT_LEFT, DT_WORDBREAK, DT_SINGLELINE, DT_END_ELLIPSIS, DT_NOPREFIX = 0, 0x10, 0x20, 0x8000, 0x800


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE),
                ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR),
                ("hIconSm", W.HICON)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", W.HDC), ("fErase", W.BOOL), ("rcPaint", W.RECT), ("fRestore", W.BOOL),
                ("fIncUpdate", W.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


def rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16) | (int(h[2:4], 16) << 8) | (int(h[4:6], 16) << 16)


def _log(msg):
    if LOG:
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass


def read_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except Exception:
        return {}


class UI:
    def __init__(self):
        self.title, self.cap, self.info = "AI Sửa ảnh", "Đang chuẩn bị…", ""
        self.title_col, self.cap_col, self.pct = "#ffffff", "#d7dbe6", 0.0
        self.seen, self.last, self.missing_since, self.closing_at = False, {}, None, None
        self.start, self.snapped = time.time(), set()


ui = UI()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    dpi = 96
    try:
        dpi = u32.GetDpiForSystem()
    except Exception:
        pass
    sc = dpi / 96.0
    w, h = int(400 * sc), int(128 * sc)
    wa = W.RECT()
    if not u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0):
        wa.right, wa.bottom = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    x, y = wa.right - w - int(16 * sc), wa.bottom - h - int(16 * sc)
    f_title = g32.CreateFontW(-int(15 * sc), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_cap = g32.CreateFontW(-int(13 * sc), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_info = g32.CreateFontW(-int(12 * sc), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    hinst = k32.GetModuleHandleW(None)
    hwnd_box = [None]

    def paint(hwnd):
        ps = PAINTSTRUCT()
        hdc = u32.BeginPaint(hwnd, ctypes.byref(ps))
        mdc = g32.CreateCompatibleDC(hdc)
        bmp = g32.CreateCompatibleBitmap(hdc, w, h)
        old = g32.SelectObject(mdc, bmp)

        def fill(l, t, r, b, col):
            br = g32.CreateSolidBrush(rgb(col))
            rc = W.RECT(l, t, r, b)
            u32.FillRect(mdc, ctypes.byref(rc), br)
            g32.DeleteObject(br)

        def text(s, font, col, l, t, r, b, flags):
            g32.SelectObject(mdc, font)
            g32.SetTextColor(mdc, rgb(col))
            rc = W.RECT(l, t, r, b)
            u32.DrawTextW(mdc, s, -1, ctypes.byref(rc), flags | DT_NOPREFIX)

        fill(0, 0, w, h, "#3a4152")
        fill(1, 1, w - 1, h - 1, "#1f2430")
        g32.SetBkMode(mdc, 1)  # TRANSPARENT
        p = int(14 * sc)
        text(ui.title, f_title, ui.title_col, p, int(9 * sc), w - p, int(30 * sc), DT_SINGLELINE | DT_END_ELLIPSIS)
        err = ui.title_col == "#ff8a80"
        text(ui.cap, f_cap, ui.cap_col, p, int(32 * sc), w - p, int((86 if err else 70) * sc),
             DT_WORDBREAK | DT_END_ELLIPSIS)
        if not err:
            by = int(74 * sc)
            fill(p, by, w - p, by + int(8 * sc), "#353b4a")
            fw = int((w - 2 * p) * max(0.0, min(100.0, ui.pct)) / 100.0)
            if fw > 0:
                fill(p, by, p + fw, by + int(8 * sc), "#7ee2a8" if ui.pct >= 100 else "#4c9aff")
        text(ui.info, f_info, "#9aa3b5", p, int(88 * sc), w - p, h - int(6 * sc), DT_WORDBREAK)
        g32.BitBlt(hdc, 0, 0, w, h, mdc, 0, 0, 0x00CC0020)  # SRCCOPY
        g32.SelectObject(mdc, old)
        g32.DeleteObject(bmp)
        g32.DeleteDC(mdc)
        u32.EndPaint(hwnd, ctypes.byref(ps))

    def snap(tag):
        if SNAP and tag not in ui.snapped:
            ui.snapped.add(tag)
            try:
                from PIL import ImageGrab
                ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(os.path.join(SNAP, "pw_%s.png" % tag))
            except Exception as e:
                _log("snap err %s" % e)

    def close(hwnd):
        _log("closing fg=%s self=%s" % (u32.GetForegroundWindow(), hwnd))
        u32.KillTimer(hwnd, 1)
        u32.ShowWindow(hwnd, SW_HIDE)
        u32.DestroyWindow(hwnd)

    def tick(hwnd):
        managed = manager_active()
        if managed:
            if u32.IsWindowVisible(hwnd):u32.ShowWindow(hwnd, SW_HIDE)
        elif not u32.IsWindowVisible(hwnd):
            u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        now = time.time()
        s = read_state()
        if s is None:
            if ui.seen:
                ui.missing_since = ui.missing_since or now
                if now - ui.missing_since > 3:
                    return close(hwnd)
            elif now - ui.start > 20:
                return close(hwnd)
        elif s:
            ui.seen, ui.last, ui.missing_since = True, s, None
        for item in list(snap_later):
            if now >= item[0]:
                snap_later.remove(item)
                snap(item[1])
        if ui.closing_at:
            if now >= ui.closing_at:
                return close(hwnd)
            return
        if now - ui.start > 20 * 60:
            return close(hwnd)
        s = ui.last
        if not s:
            return
        prov = s.get("provider") or "AI"
        el = max(0, int(now - float(s.get("t0") or now)))
        fin = s.get("final")
        if fin == "done":
            ui.title, ui.title_col = "AI Sửa ảnh · " + prov + " — Xong", "#7ee2a8"
            ui.cap, ui.pct = s.get("caption") or "Xong! Đang thêm layer vào Affinity…", 100.0
            ui.info = "Hoàn tất sau %d giây." % el
            ui.closing_at = now + 1.5
        elif fin == "error":
            ui.title, ui.title_col = "AI Sửa ảnh · " + prov + " — Lỗi", "#ff8a80"
            ui.cap, ui.cap_col = (s.get("error") or "Có lỗi xảy ra.").replace("\n", " ")[:260], "#ffd0cc"
            ui.info = "Cửa sổ tự đóng sau vài giây. Chi tiết lỗi cũng hiện trong Affinity."
            ui.closing_at = now + 8
        else:
            ui.title, ui.title_col = "AI Sửa ảnh · " + prov, "#ffffff"
            ui.cap = s.get("caption") or "Đang xử lý…"
            exp = float(s.get("expect_s") or 90)
            est = 95.0 * (1 - math.exp(-el / exp))
            pct = s.get("pct")
            ui.pct = max(est, float(pct)) if pct is not None else est
            m, sec = divmod(el, 60)
            ui.info = "Đã chạy %d:%02d · thường mất 1–3 phút\nAffinity tạm đứng tới khi xong — đừng tắt Affinity." % (m, sec)
            if now - float(s.get("hb") or now) > 90:
                return close(hwnd)
        if managed:return
        u32.InvalidateRect(hwnd, None, False)
        if SNAP:
            tag = "done" if fin == "done" else "error" if fin == "error" else s.get("stage")
            if tag in ("uploading", "generating", "done", "error"):
                snap_later.append((now + 0.4, tag))

    snap_later = []

    def wndproc(hwnd, msg, wp, lp):
        try:
            if msg == WM_MOUSEACTIVATE:
                return MA_NOACTIVATE
            if msg == WM_ERASEBKGND:
                return 1
            if msg == WM_PAINT:
                paint(hwnd)
                return 0
            if msg == WM_TIMER:
                tick(hwnd)
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
        except Exception as e:
            import traceback
            _log("wndproc err msg=%s %s" % (msg, traceback.format_exc()[-600:]))
        return u32.DefWindowProcW(hwnd, msg, wp, lp)

    proc = WNDPROC(wndproc)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = proc
    wc.hInstance = hinst
    wc.hCursor = u32.LoadCursorW(None, ctypes.c_void_p(32512))
    wc.lpszClassName = "TodBotAIEditProgress"
    u32.RegisterClassExW(ctypes.byref(wc))
    fg_before = u32.GetForegroundWindow()
    hwnd = u32.CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST, wc.lpszClassName, "AI Sửa ảnh",
                               WS_POPUP, x, y, w, h, None, None, hinst, None)
    if not hwnd:
        return
    tick(hwnd)
    if not manager_active():
        u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        u32.SetWindowPos(hwnd, W.HWND(-1), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
    _log("shown fg_before=%s fg_after=%s self=%s" % (fg_before, u32.GetForegroundWindow(), hwnd))
    u32.SetTimer(hwnd, 1, 250, None)
    msg = W.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))
    _log("exit fg=%s" % u32.GetForegroundWindow())


if __name__ == "__main__":
    main()
