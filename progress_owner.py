"""Same-user local progress ownership lease. No sockets, tokens, prompts or images."""
import os,json,time,tempfile,ctypes
from pathlib import Path
LEASE=Path(tempfile.gettempdir())/'affinity_ai_manager_queue_owner.json'
def manager_active():
 try:
  d=json.loads(LEASE.read_text(encoding='utf-8'))
  if d.get('version')!=1 or not 0<=time.time()-float(d['heartbeat'])<5:return False
  pid=int(d['pid'])
  if os.name!='nt':os.kill(pid,0);return True
  from ctypes import wintypes as w
  k=ctypes.WinDLL('kernel32',use_last_error=True);k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
  h=k.OpenProcess(0x1000,False,pid)
  if not h:return False
  k.GetExitCodeProcess.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)];code=w.DWORD();ok=k.GetExitCodeProcess(h,ctypes.byref(code));k.CloseHandle(h)
  return bool(ok) and code.value==259
 except Exception:return False
def heartbeat():
 try:
  p=LEASE.with_suffix('.tmp');p.write_text(json.dumps({'version':1,'pid':os.getpid(),'heartbeat':time.time()}),encoding='utf-8');os.replace(p,LEASE)
 except Exception:pass
def release():
 try:
  if json.loads(LEASE.read_text(encoding='utf-8')).get('pid')==os.getpid():LEASE.unlink(missing_ok=True)
 except Exception:pass
