"""Owned-preview activation audit only; no document, browser, provider job or input simulation."""
import time,json,ctypes,threading
from pathlib import Path
from ctypes import wintypes as w
from web_test import capture

def run_test(rt,api):
 out=Path(r'C:\Users\Admin\affinity-dev\queue_shots');out.mkdir(exist_ok=True,parents=True)
 report={'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Bangkok'),'paid_calls':0,'docs_touched':0};u=ctypes.windll.user32;u.GetForegroundWindow.restype=w.HWND
 def wait(f,sec=8):
  end=time.monotonic()+sec
  while time.monotonic()<end:
   if f():return
   time.sleep(.1)
  raise RuntimeError('Activation timeout (no input was sent)')
 try:
  wait(lambda:rt.desktop.ready.is_set());wait(lambda:rt.window.evaluate_js('!!S.routes'))
  rt.desktop.later(rt.desktop.hide);wait(lambda:rt.desktop.hidden);time.sleep(.3)
  pid=w.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));report['foreground_pid_before']=pid.value
  source=out/'dry_fixture.png'
  if not source.exists():
   from PIL import Image
   Image.new('RGB',(320,200),'#ece5fa').save(source)
  rt.capture({'id':'activation_only_preview','input':str(source),'output':str(out/'never_submitted.png'),'function':'edit','meta':{'node_name':'KIEM THU MO EDITOR'}})
  wait(lambda:hasattr(rt.desktop,'activation_done') and rt.desktop.activation_done.is_set())
  wait(lambda:rt.window.evaluate_js("document.activeElement?.id==='ed-prompt'"))
  report['foreground_handoff']=bool(rt.desktop.last_editor_foreground);report['prompt_focused']=True;report['foreground_main_hwnd']=u.GetForegroundWindow()==rt.window.native.Handle.ToInt64();report['restored_from_tray']=not rt.desktop.hidden;report['editor_visibly_raised']=getattr(rt.desktop,'editor_visible_raised',False);report['temporary_topmost_attention']=bool(getattr(rt.desktop,'editor_pin_until',0));report['foreground_lock_warning']=not rt.desktop.last_editor_foreground
  capture(rt.window,out/'06_editor_foreground_bounded_helper.png')
  report['ui_responsive']=bool(rt.window.evaluate_js('!!S.routes'))
 except Exception as e:report['error']=str(e)
 finally:(out/'queue_focus_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
