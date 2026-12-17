"""Shared, always-on-top, NEVER-ACTIVATING job-list window for AI Sửa ảnh v4 (parallel jobs).

Run:  pythonw job_window.py <state.json>      (started by todbot.py; one instance for all jobs)
State (rewritten atomically by the helper): {"hb": epoch, "active": n, "last_finished": epoch, "idle_close_s": 180,
  "rows": [{"seq", "provider", "layer", "doc", "prompt", "status": active|done|error, "stage", "caption", "pct",
            "created", "finished", "expect_s", "error", "dry"}]}
Pure Win32 via ctypes: WS_POPUP + WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TOPMOST, SW_SHOWNOACTIVATE,
SWP_NOACTIVATE on every move/resize, WM_MOUSEACTIVATE -> MA_NOACTIVATE; never SetForegroundWindow/SetFocus.
Closes itself: no rows (2 s), nothing active and last job finished > idle_close_s ago, state file gone (3 s),
heartbeat stale (30 s), 3 h cap.
Two looks (remembered in job_window_ui.json next to this file, or TODBOT_WINDOW_UI):
  full: compact list, "–" button in the header collapses it;
  mini: 52 px circle with an overall-progress ring + % (or job count when all done); click = expand, drag = move.
Mouse clicks are handled (WM_LBUTTON*, SetCapture for dragging) but the window never activates / takes focus.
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
DT_RIGHT = 0x2
WM_DESTROY, WM_PAINT, WM_ERASEBKGND, WM_TIMER, WM_MOUSEACTIVATE = 0x2, 0xF, 0x14, 0x113, 0x21
MA_NOACTIVATE = 3
DT_LEFT, DT_WORDBREAK, DT_SINGLELINE, DT_END_ELLIPSIS, DT_NOPREFIX = 0, 0x10, 0x20, 0x8000, 0x800
DT_CENTER, DT_VCENTER = 0x1, 0x4
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_CAPTURECHANGED, WM_SETCURSOR = 0x200, 0x201, 0x202, 0x215, 0x20
WM_APP_TOGGLE = 0x8001        # test hook: same as clicking the button/circle
g32.CreateEllipticRgn.restype = W.HRGN
u32.SetWindowRgn.argtypes = [W.HWND, W.HRGN, W.BOOL]
g32.CreatePen.restype = W.HPEN
g32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, W.COLORREF]
g32.Ellipse.argtypes = [W.HDC] + [ctypes.c_int] * 4
g32.Arc.argtypes = [W.HDC] + [ctypes.c_int] * 8
g32.SetArcDirection.argtypes = [W.HDC, ctypes.c_int]
g32.GetStockObject.restype = W.HGDIOBJ
u32.SetCapture.argtypes = [W.HWND]
u32.SetCursor.argtypes = [W.HANDLE]
u32.GetCursorPos.argtypes = [ctypes.POINTER(W.POINT)]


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


UI_FILE = os.environ.get("TODBOT_WINDOW_UI") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "job_window_ui.json")


def load_ui():
    try:
        with open(UI_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_ui(d):
    try:
        tmp = UI_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, UI_FILE)
    except Exception as e:
        _log("save_ui err %s" % e)


MAX_ROWS = 6


def _fmt(sec):
    sec = max(0, int(sec))
    m, s = divmod(sec, 60)
    return "%d:%02d" % (m, s)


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
    S = lambda v: int(round(v * sc))
    W0, HEAD, ROW, FOOT, D = S(340), S(26), S(36), S(22), S(52)
    BTN = S(22)
    wa = W.RECT()
    if not u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0):
        wa.right, wa.bottom = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    ui = load_ui()
    mode = {"m": "mini" if ui.get("mode") == "mini" else "full"}
    geo = {"w": W0, "h": HEAD + ROW + FOOT, "x": 0, "y": 0, "n": 1}
    margin = S(16)

    def clamp(x, y, w, h):
        x = max(wa.left, min(x, wa.right - w))
        y = max(wa.top, min(y, wa.bottom - h))
        return x, y

    def mini_pos():
        mx, my = ui.get("mx"), ui.get("my")
        if isinstance(mx, int) and isinstance(my, int):
            return clamp(mx, my, D, D)
        return wa.right - D - margin, wa.bottom - D - margin

    def layout():
        """compute geo for the current mode/row count (full window anchored to the circle's corner)."""
        if mode["m"] == "mini":
            geo["w"] = geo["h"] = D
            geo["x"], geo["y"] = mini_pos()
            return
        geo["w"], geo["h"] = W0, HEAD + max(1, geo["n"]) * ROW + FOOT
        if isinstance(ui.get("mx"), int):
            cx, cy = mini_pos()
            right = cx + D / 2 > (wa.left + wa.right) / 2
            bottom = cy + D / 2 > (wa.top + wa.bottom) / 2
            x = cx + D - geo["w"] if right else cx
            y = cy + D - geo["h"] if bottom else cy
        else:
            x, y = wa.right - geo["w"] - margin, wa.bottom - geo["h"] - margin
        geo["x"], geo["y"] = clamp(int(x), int(y), geo["w"], geo["h"])

    f_title = g32.CreateFontW(-S(13), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_row = g32.CreateFontW(-S(12), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_cap = g32.CreateFontW(-S(11), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_btn = g32.CreateFontW(-S(16), 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_pct = g32.CreateFontW(-S(14), 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    f_sub = g32.CreateFontW(-S(9), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    hinst = k32.GetModuleHandleW(None)
    cur_arrow = u32.LoadCursorW(None, ctypes.c_void_p(32512))
    cur_hand = u32.LoadCursorW(None, ctypes.c_void_p(32649))
    st = {"rows": [], "title": "AI Sửa ảnh", "foot": "", "seen": False, "missing": None, "empty": None,
          "start": time.time(), "sig": None, "snaps": 0, "snap_at": None, "last": {},
          "overall": 0.0, "n_act": 0, "n_done": 0, "n_err": 0, "drag": None}

    def paint(hwnd):
        w, h = geo["w"], geo["h"]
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

        g32.SetBkMode(mdc, 1)
        if mode["m"] == "mini":
            paint_mini(mdc, w, fill, text)
        else:
            fill(0, 0, w, h, "#3a4152")
            fill(1, 1, w - 1, h - 1, "#1f2430")
            p = S(10)
            # "–" collapse button (top-right)
            bx = w - BTN - S(4)
            fill(bx, S(2), bx + BTN, S(2) + BTN, "#2c3240")
            text("–", f_btn, "#ffffff", bx, S(2), bx + BTN, S(2) + BTN, DT_SINGLELINE | DT_CENTER | DT_VCENTER)
            text(st["title"], f_title, "#ffffff", p, S(5), bx - S(4), HEAD, DT_SINGLELINE | DT_END_ELLIPSIS)
            y = HEAD
            for r in st["rows"]:
                fill(p, y, w - p, y + 1, "#2c3240")
                col = {"done": "#7ee2a8", "error": "#ff8a80"}.get(r["k"], "#ffffff")
                text(r["right"], f_cap, col, w - p - S(80), y + S(3), w - p, y + S(18), DT_SINGLELINE | DT_RIGHT)
                text(r["line1"], f_row, "#e8ebf2", p, y + S(3), w - p - S(84), y + S(18), DT_SINGLELINE | DT_END_ELLIPSIS)
                text(r["line2"], f_cap, {"error": "#ffd0cc", "done": "#bdf0d2"}.get(r["k"], "#b8bfcd"), p,
                     y + S(18), w - p, y + S(31), DT_SINGLELINE | DT_END_ELLIPSIS)
                if r["k"] == "active":
                    by = y + S(32)
                    fill(p, by, w - p, by + S(3), "#353b4a")
                    fw = int((w - 2 * p) * max(0.0, min(100.0, r["pct"])) / 100.0)
                    if fw > 0:
                        fill(p, by, p + fw, by + S(3), "#4c9aff")
                y += ROW
            text(st["foot"], f_cap, "#9aa3b5", p, y + S(4), w - p, h - S(2), DT_SINGLELINE | DT_END_ELLIPSIS)
        g32.BitBlt(hdc, 0, 0, w, h, mdc, 0, 0, 0x00CC0020)
        g32.SelectObject(mdc, old)
        g32.DeleteObject(bmp)
        g32.DeleteDC(mdc)
        u32.EndPaint(hwnd, ctypes.byref(ps))

    def paint_mini(mdc, d, fill, text):
        fill(0, 0, d, d, "#1f2430")
        null_brush = g32.GetStockObject(5)          # NULL_BRUSH
        ob = g32.SelectObject(mdc, null_brush)
        bw = max(3, S(5))
        inset = bw // 2 + S(3)
        l, t, r, b = inset, inset, d - inset, d - inset
        pen = g32.CreatePen(0, 1, rgb("#3a4152"))
        op = g32.SelectObject(mdc, pen)
        g32.Ellipse(mdc, 1, 1, d - 1, d - 1)          # outer border
        g32.SelectObject(mdc, op); g32.DeleteObject(pen)
        track = g32.CreatePen(0, bw, rgb("#353b4a"))
        op = g32.SelectObject(mdc, track)
        g32.Ellipse(mdc, l, t, r, b)
        g32.SelectObject(mdc, op); g32.DeleteObject(track)
        act, done, err = st["n_act"], st["n_done"], st["n_err"]
        frac = (st["overall"] / 100.0) if act else 1.0
        col = "#4c9aff" if act else ("#7ee2a8" if done else "#ff8a80")
        if frac > 0.005:
            pen = g32.CreatePen(0, bw, rgb(col))
            op = g32.SelectObject(mdc, pen)
            cx, cy, rad = d / 2.0, d / 2.0, (r - l) / 2.0
            if frac >= 0.999:
                g32.Ellipse(mdc, l, t, r, b)
            else:
                g32.SetArcDirection(mdc, 2)             # AD_CLOCKWISE, starting at 12 o'clock
                a = -math.pi / 2 + 2 * math.pi * frac
                g32.Arc(mdc, l, t, r, b, int(cx), int(cy - rad - 5),
                        int(cx + (rad + 5) * math.cos(a)), int(cy + (rad + 5) * math.sin(a)))
            g32.SelectObject(mdc, op); g32.DeleteObject(pen)
        g32.SelectObject(mdc, ob)
        if act:
            big, small = "%d%%" % int(st["overall"]), "%d việc" % act
        elif done:
            big, small = "✓%d" % done, "xong"
        else:
            big, small = "!%d" % err, "lỗi"
        text(big, f_pct, "#ffffff", 0, S(11), d, S(31), DT_SINGLELINE | DT_CENTER)
        text(small, f_sub, "#b8bfcd", 0, S(30), d, S(42), DT_SINGLELINE | DT_CENTER)
        if act and err:      # small red dot = some job failed
            fill(d - S(14), S(8), d - S(8), S(14), "#ff5a4f")

    def apply_geo(hwnd, why):
        layout()
        if mode["m"] == "mini":
            u32.SetWindowRgn(hwnd, g32.CreateEllipticRgn(0, 0, D + 1, D + 1), True)
        else:
            u32.SetWindowRgn(hwnd, None, True)
        u32.SetWindowPos(hwnd, W.HWND(-1), geo["x"], geo["y"], geo["w"], geo["h"], SWP_NOACTIVATE | SWP_SHOWWINDOW)
        u32.InvalidateRect(hwnd, None, False)
        _log("%s mode=%s rows=%d rect=%d,%d,%d,%d fg=%s self=%s" % (why, mode["m"], geo["n"], geo["x"], geo["y"],
                                                                    geo["w"], geo["h"], u32.GetForegroundWindow(), hwnd))

    def toggle(hwnd):
        mode["m"] = "full" if mode["m"] == "mini" else "mini"
        ui["mode"] = mode["m"]
        save_ui(ui)
        apply_geo(hwnd, "toggle")
        st["snap_at"] = (time.time() + 0.4, "tg_" + mode["m"])

    def close(hwnd):
        _log("closing fg=%s self=%s" % (u32.GetForegroundWindow(), hwnd))
        u32.KillTimer(hwnd, 1)
        u32.ShowWindow(hwnd, SW_HIDE)
        u32.DestroyWindow(hwnd)

    def build(s, now):
        rows = s.get("rows") or []
        act = [r for r in rows if r.get("status") == "active"]
        done = [r for r in rows if r.get("status") == "done"]
        err = [r for r in rows if r.get("status") == "error"]
        parts = []
        if act:
            parts.append("%d đang chạy" % len(act))
        if done:
            parts.append("%d xong" % len(done))
        if err:
            parts.append("%d lỗi" % len(err))
        st["title"] = "AI Sửa ảnh · " + (" · ".join(parts) if parts else "không còn việc")
        out = []
        show = act + done + err
        show.sort(key=lambda r: r.get("seq") or 0)
        pcts = []
        for r in show:
            k = r.get("status")
            lay = (r.get("layer") or "").strip()
            line1 = "#%s  %s%s" % (r.get("seq"), r.get("provider") or "AI", (" · " + lay) if lay else "")
            if r.get("dry"):
                line1 += "  (thử)"
            el = now - float(r.get("created") or now)
            if k == "active":
                exp = float(r.get("expect_s") or 90)
                est = 95.0 * (1 - math.exp(-el / exp))
                pct = r.get("pct")
                pct = max(est, float(pct)) if pct is not None and r.get("stage") not in ("queued", "waiting_worker") else (float(pct or 3))
                pcts.append(pct)
                out.append({"k": k, "line1": line1, "right": _fmt(el), "pct": pct,
                            "line2": (r.get("caption") or "Đang xử lý…").replace("\n", " ")})
            elif k == "done":
                fin = float(r.get("finished") or now)
                out.append({"k": k, "line1": line1, "right": "Xong · " + _fmt(fin - float(r.get("created") or fin)),
                            "pct": 100, "line2": "Xong – chạy lại script để đặt ảnh"})
            else:
                out.append({"k": k, "line1": line1, "right": "Lỗi", "pct": 0,
                            "line2": (r.get("error") or "Có lỗi").replace("\n", " ")})
        more = max(0, len(out) - MAX_ROWS)
        out = out[:MAX_ROWS]
        st["overall"] = sum(pcts) / len(pcts) if pcts else 100.0
        st["n_act"], st["n_done"], st["n_err"] = len(act), len(done), len(err)
        if more:
            st["foot"] = "+%d việc nữa · bấm – để thu nhỏ" % more
        elif done or err:
            st["foot"] = "Có kết quả: chạy lại AI Sửa ảnh để đặt ảnh · – thu nhỏ"
        else:
            st["foot"] = "Affinity vẫn dùng được, gửi thêm việc thoải mái · – thu nhỏ"
        st["rows"] = out
        sig = "".join(r["k"][0] for r in out) + str(len(act))
        if mode["m"] == "mini":
            sig += "_%d" % (int(st["overall"]) // 25)
        return len(out), sig

    def snap(tag):
        if not SNAP or st["snaps"] >= 30:
            return
        st["snaps"] += 1
        try:
            from PIL import ImageGrab
            ImageGrab.grab(bbox=(geo["x"], geo["y"], geo["x"] + geo["w"], geo["y"] + geo["h"]), all_screens=True).save(
                os.path.join(SNAP, "jw_%02d_%s_%s.png" % (st["snaps"], mode["m"], tag)))
        except Exception as e:
            _log("snap err %s" % e)

    def tick(hwnd):
        managed = manager_active()
        if managed:
            if u32.IsWindowVisible(hwnd):u32.ShowWindow(hwnd, SW_HIDE)
        elif not u32.IsWindowVisible(hwnd):
            u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        now = time.time()
        s = read_state()
        if s is None:
            if st["seen"]:
                st["missing"] = st["missing"] or now
                if now - st["missing"] > 3:
                    return close(hwnd)
            elif now - st["start"] > 20:
                return close(hwnd)
            return
        if not s:
            return
        st["seen"], st["missing"], st["last"] = True, None, s
        rows = s.get("rows") or []
        if not rows:
            st["empty"] = st["empty"] or now
            if now - st["empty"] > 2:
                return close(hwnd)
        else:
            st["empty"] = None
        active = int(s.get("active") or 0)
        if now - float(s.get("hb") or now) > 30:
            return close(hwnd)
        if not active and rows and now - float(s.get("last_finished") or now) > float(s.get("idle_close_s") or 180):
            return close(hwnd)
        if now - st["start"] > 3 * 3600:
            return close(hwnd)
        if managed:return
        n, sig = build(s, now)
        if n != geo["n"] and n > 0:
            geo["n"] = n
            if mode["m"] == "full" and not st["drag"]:
                apply_geo(hwnd, "resize")
        if sig != st["sig"]:
            st["sig"] = sig
            st["snap_at"] = (now + 0.5, sig)
        if st["snap_at"] and now >= st["snap_at"][0]:
            snap(st["snap_at"][1])
            st["snap_at"] = None
        u32.InvalidateRect(hwnd, None, False)

    def screen_pos(lp):
        # client coords of the mouse message + window origin = screen coords (no GetCursorPos needed)
        x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
        return geo["x"] + x, geo["y"] + y

    def on_down(hwnd, lp):
        x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
        if mode["m"] == "full":
            bx = geo["w"] - BTN - S(4)
            if bx <= x <= bx + BTN and y <= S(2) + BTN + S(2):
                st["drag"] = {"btn": True}
                return
            if y > HEAD:            # body: nothing to do
                return
        cx, cy = screen_pos(lp)
        st["drag"] = {"btn": False, "cx": cx, "cy": cy, "wx": geo["x"], "wy": geo["y"], "moved": False}
        u32.SetCapture(hwnd)

    def on_move(hwnd, lp):
        d = st["drag"]
        if not d or d.get("btn"):
            return
        cx, cy = screen_pos(lp)
        dx, dy = cx - d["cx"], cy - d["cy"]
        if not d["moved"] and abs(dx) + abs(dy) < S(4):
            return
        d["moved"] = True
        nx, ny = clamp(d["wx"] + dx, d["wy"] + dy, geo["w"], geo["h"])
        geo["x"], geo["y"] = nx, ny
        u32.SetWindowPos(hwnd, W.HWND(-1), nx, ny, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)

    def on_up(hwnd):
        d, st["drag"] = st["drag"], None
        if not d:
            return
        if d.get("btn"):
            toggle(hwnd)
            return
        u32.ReleaseCapture()
        if d["moved"]:
            if mode["m"] == "mini":
                ui["mx"], ui["my"] = int(geo["x"]), int(geo["y"])
            else:   # dragging the full window by its header: remember the matching circle corner
                right = geo["x"] + geo["w"] / 2 > (wa.left + wa.right) / 2
                bottom = geo["y"] + geo["h"] / 2 > (wa.top + wa.bottom) / 2
                ui["mx"] = int(geo["x"] + geo["w"] - D if right else geo["x"])
                ui["my"] = int(geo["y"] + geo["h"] - D if bottom else geo["y"])
            save_ui(ui)
            _log("moved mode=%s to %d,%d fg=%s self=%s" % (mode["m"], geo["x"], geo["y"], u32.GetForegroundWindow(), hwnd))
        elif mode["m"] == "mini":
            toggle(hwnd)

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
            if msg == WM_LBUTTONDOWN:
                on_down(hwnd, lp)
                return 0
            if msg == WM_MOUSEMOVE:
                on_move(hwnd, lp)
                return 0
            if msg == WM_LBUTTONUP:
                on_up(hwnd)
                return 0
            if msg == WM_CAPTURECHANGED:
                return 0
            if msg == WM_SETCURSOR:
                u32.SetCursor(cur_hand if mode["m"] == "mini" else cur_arrow)
                return 1
            if msg == WM_APP_TOGGLE:
                toggle(hwnd)
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
        except Exception:
            import traceback
            _log("wndproc err msg=%s %s" % (msg, traceback.format_exc()[-600:]))
        return u32.DefWindowProcW(hwnd, msg, wp, lp)

    proc = WNDPROC(wndproc)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = proc
    wc.hInstance = hinst
    wc.hCursor = cur_arrow
    wc.lpszClassName = "TodBotAIEditJobs"
    u32.RegisterClassExW(ctypes.byref(wc))
    fg_before = u32.GetForegroundWindow()
    s0 = read_state() or {}
    if s0:
        n0, _ = build(s0, time.time())
        geo["n"] = max(1, n0)
    layout()
    hwnd = u32.CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST, wc.lpszClassName, "AI Sửa ảnh",
                               WS_POPUP, geo["x"], geo["y"], geo["w"], geo["h"], None, None, hinst, None)
    if not hwnd:
        return
    if mode["m"] == "mini":
        u32.SetWindowRgn(hwnd, g32.CreateEllipticRgn(0, 0, D + 1, D + 1), True)
    tick(hwnd)
    if not manager_active():
        u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        u32.SetWindowPos(hwnd, W.HWND(-1), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
    _log("shown mode=%s fg_before=%s fg_after=%s self=%s" % (mode["m"], fg_before, u32.GetForegroundWindow(), hwnd))
    u32.SetTimer(hwnd, 1, 250, None)
    msg = W.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))
    _log("exit fg=%s" % u32.GetForegroundWindow())


if __name__ == "__main__":
    main()
