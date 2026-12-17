"""Watch explicit vector copies. Never open, clear or read clipboard payloads."""
import ctypes as c
from ctypes import wintypes as w
import threading
import time
from pathlib import Path

CTRL, C = 17, 67
BLOCK = (1, 2, 4, 5, 6, 16, 18, 91, 92, 86, 88, 13, 27, 9)
class LastInput(c.Structure):
    _fields_ = [('size', w.UINT), ('tick', w.DWORD)]
class Keyboard(c.Structure):
    _fields_ = [('vk',w.WORD), ('scan',w.WORD), ('flags',w.DWORD),
                ('time',w.DWORD), ('extra',c.c_size_t)]
class Payload(c.Union):
    _fields_ = [('kb',Keyboard), ('mouse',c.c_byte * (32 if c.sizeof(c.c_void_p)==8 else 24))]
class Input(c.Structure):
    _fields_ = [('kind',w.DWORD), ('data',Payload)]

class Windows:
    def __init__(self):
        u=self.u=c.WinDLL('user32',use_last_error=True)
        k=self.k=c.WinDLL('kernel32',use_last_error=True)
        u.GetForegroundWindow.restype=u.GetClipboardOwner.restype=w.HWND
        u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
        u.GetClipboardSequenceNumber.restype=w.DWORD
        u.RegisterClipboardFormatW.argtypes=[w.LPCWSTR]
        u.SendInput.argtypes=[w.UINT,c.POINTER(Input),c.c_int]
        k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
        k.OpenProcess.restype=w.HANDLE
        k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
        k.CloseHandle.argtypes=[w.HANDLE]
        self.nodes=u.RegisterClipboardFormatW('Affinity Nodes')
        self.pdf=u.RegisterClipboardFormatW('Portable Document Format')
        if not (self.nodes and self.pdf): raise OSError('clipboard formats')
    def pid(self, hwnd):
        pid=w.DWORD()
        if hwnd: self.u.GetWindowThreadProcessId(hwnd,c.byref(pid))
        return pid.value
    def affinity(self, hwnd):
        pid=self.pid(hwnd)
        handle=self.k.OpenProcess(0x1000,False,pid)
        if not handle: return 0
        try:
            buf=c.create_unicode_buffer(2048)
            length=w.DWORD(len(buf))
            if self.k.QueryFullProcessImageNameW(handle,0,buf,c.byref(length)):
                if Path(buf.value).name.lower()=='affinity.exe': return pid
            return 0
        finally: self.k.CloseHandle(handle)
    def down(self,key): return bool(self.u.GetAsyncKeyState(key)&0x8000)
    def stamp(self):
        s=LastInput(c.sizeof(LastInput),0)
        if not self.u.GetLastInputInfo(c.byref(s)): raise OSError('last input')
        return s.tick
    def status(self,pid):
        if self.pid(self.u.GetClipboardOwner())!=pid: return 'other'
        has=self.u.IsClipboardFormatAvailable
        if has(self.nodes): return 'native'
        if has(self.pdf) and (has(8) or has(17)) and not any(has(i) for i in (1,13,15)):
            return 'fallback'
        return 'other'
    def copy(self):
        keys=((CTRL,0),(C,0),(C,2),(CTRL,2))
        batch=(Input*4)(*(Input(1,Payload(kb=Keyboard(v,0,f,0,0))) for v,f in keys))
        n=self.u.SendInput(4,batch,c.sizeof(Input))
        if 0<n<4:
            releases=(Input*2)(batch[2],batch[3])
            self.u.SendInput(2,releases,c.sizeof(Input))
        return n==4

class ClipboardGuard:
    def __init__(self,enabled,report,api=None):
        self.api=api or Windows()
        self.report=report
        self.enabled=enabled
        self.stop=threading.Event()
        self.pending=None
        self.prev=None
        self.held=False
        self.window=None
        self.pid=0
    def start(self):
        threading.Thread(target=self.run,name='affinity-clipboard',daemon=True).start()
    def run(self):
        while not self.stop.is_set():
            try:
                self.tick(time.monotonic())
                self.stop.wait(.012 if self.pid and self.enabled else .08)
            except Exception as exc:
                self.pending=None
                self.report('Đã dừng kiểm tra clipboard ('+type(exc).__name__+').',True)
                return
    def finish(self,msg='',warn=False):
        self.pending=None
        if msg: self.report(msg,warn)
    def tick(self,now):
        a=self.api
        u=a.u
        win=u.GetForegroundWindow()
        seq=u.GetClipboardSequenceNumber()
        old,self.prev=self.prev,seq
        if win!=self.window or not self.enabled:
            self.window=win if self.enabled else None
            self.pid=a.affinity(win) if self.enabled else 0
            self.held=bool(self.pid and a.down(C))
            self.finish()
            return
        if not self.pid: return
        ctrl,key=a.down(CTRL),a.down(C)
        edge=ctrl and key and not self.held
        self.held=key
        if not self.pending:
            if not edge or old is None or any(a.down(k) for k in BLOCK): return
            self.pending=dict(before=old,tries=0,start=now,stamp=None,seq=None)
        p=self.pending
        if any(a.down(k) for k in BLOCK) or now-p['start']>1.6:
            return self.finish('Không nhận được bản copy mới. Hãy dùng Ctrl+J.',True) if p['tries'] and now-p['start']>1.6 else self.finish()
        if p['stamp'] is not None and a.stamp()!=p['stamp']: return self.finish()
        if ctrl or key:
            if p['stamp'] is not None: return self.finish()
        elif p['stamp'] is None:
            p.update(stamp=a.stamp(),released=now)
        if seq==p['before']: return
        if p['seq'] is None:
            p.update(seq=seq,seen=now)
        if p['seq']!=seq: return self.finish()
        if p['stamp'] is None or now-max(p['seen'],p['released'])<.12: return
        state=a.status(self.pid)
        if state=='native':
            return self.finish('Đã có Affinity Nodes sau %d lần thử lại.'%p['tries'] if p['tries'] else 'Đã copy với Affinity Nodes.')
        if state!='fallback': return self.finish()
        if p['tries']>=3:
            return self.finish('Vẫn thiếu Affinity Nodes sau 3 lần thử. Dùng Ctrl+J để giữ nhóm và nét.',True)
        if (not self.enabled or self.stop.is_set() or a.affinity(win)!=self.pid
            or u.GetForegroundWindow()!=win or u.GetClipboardSequenceNumber()!=seq
            or a.stamp()!=p['stamp'] or any(a.down(k) for k in BLOCK+(CTRL,C))):
            return self.finish()
        if not a.copy(): return self.finish('Windows không nhận lệnh copy. Hãy dùng Ctrl+J.',True)
        p.update(before=seq,seq=None,tries=p['tries']+1,start=now,stamp=a.stamp(),released=now)
        self.report('Thiếu Affinity Nodes ở lượt #%d. Đang copy lại lần %d/3.'%(seq,p['tries']),False)
