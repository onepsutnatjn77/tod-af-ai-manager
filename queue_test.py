"""Opt-in local queue audit. Dry extension jobs only, one owned SDK capture; no paid/browser calls."""
import json,time,threading,ctypes,subprocess,urllib.parse,os
from pathlib import Path
from web_test import capture

def run_test(rt,api):
 import core,progress_owner
 from System import Action
 from System.Drawing import Bitmap
 from System.Drawing.Imaging import ImageFormat
 from ctypes import wintypes as w
 out=Path(r'C:\Users\Admin\affinity-dev\queue_shots');out.mkdir(parents=True,exist_ok=True)
 report={'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Bangkok'),'paid_calls':0,'existing_documents_touched':0}
 js=rt.window.evaluate_js;u=ctypes.windll.user32;u.GetForegroundWindow.restype=w.HWND
 def persist(): (out/'queue_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 def wait(f,seconds=15):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   if f():return
   time.sleep(.12)
  raise RuntimeError('Queue fixture timeout')
 def shot(name):
  e=threading.Event()
  def save():
   try:
    rt.desktop.update();f=rt.desktop.form;b=Bitmap(f.Width,f.Height);f.DrawToBitmap(b,f.ClientRectangle);b.Save(str(out/name),ImageFormat.Png);b.Dispose()
   finally:e.set()
  rt.desktop.later(save);assert e.wait(8)
 def legacy_windows():
  rows=[];cb=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
  def f(h,l):
   c=ctypes.create_unicode_buffer(100);u.GetClassNameW(h,c,100)
   if c.value in ['TodBotAIEditJobs','TodBotAIEditProgress']:rows.append((int(h),bool(u.IsWindowVisible(h))))
   return True
  u.EnumWindows(cb(f),0);return rows
 def get(path):
  code,data=core.http_json('http://127.0.0.1:7860'+path,timeout=8)
  assert code==200 and data.get('ok'), 'Helper request failed'
  return data
 def audit(name):
  report['phase']=name;persist()
  js("window.__qm=0;window.__qp=ticks;window.__qn=$('#main').firstElementChild;window.__qo=new MutationObserver(r=>__qm+=r.length);__qo.observe(document.body,{subtree:true,attributes:true,childList:true,characterData:true});void(0)")
  for sec in (0,10,20,30):
   if sec:time.sleep(10)
   capture(rt.window,out/(name+f'_{sec:02}.png'))
  report[name]=js("__qo.disconnect();({mutations:__qm,polls:ticks-__qp,mainStable:$('#main').firstElementChild===__qn})")
  from PIL import Image,ImageChops
  with Image.open(out/(name+'_00.png')).convert('RGB') as a,Image.open(out/(name+'_30.png')).convert('RGB') as b:report[name]['pixels_identical']=ImageChops.difference(a,b).getbbox() is None
  persist()
 own=[]
 report['phase']='start';persist()
 try:
  wait(lambda:rt.desktop.ready.is_set());wait(lambda:js('!!S.routes'));wait(progress_owner.manager_active)
  rt.desktop.later(rt.desktop.hide);wait(lambda:rt.desktop.hidden)
  from PIL import Image,ImageDraw
  sample=out/'dry_fixture.png';im=Image.new('RGB',(320,200),'#edf0f6');ImageDraw.Draw(im).rectangle((90,30,230,170),fill='#ae95df');im.save(sample)
  # One Manager-linked dry helper job + one legacy dry job must render TWO, not three rows.
  mid='aabb0011ccdd';rt.set_progress(mid,'processing',job_id=mid,name='KIEM THU MANAGER',provider='ChatGPT',percent=None)
  for i,provider in enumerate(['chatgpt','mai']):
   output=out/('_aimgr_out_queue_'+mid+'.png' if i==0 else 'legacy_dry_result.png')
   q={'in':str(sample),'out':str(output),'provider':provider,'prompt':'Local dry verification only','dry':1,'dry_delay':6,'meta':json.dumps({'node_name':'KIEM THU '+('MANAGER' if i==0 else 'SCRIPT CU')})}
   own.append(get('/todbot/submit?'+urllib.parse.urlencode(q))['id'])
  wait(lambda:len(rt.progress_snapshot())==2);time.sleep(.5)
  report['dedup_rows']=len(rt.progress_snapshot());report['row_providers']=[x.get('provider') for x in rt.progress_snapshot()];report['legacy_visible_with_manager']=sum(v for _,v in legacy_windows());shot('01_two_jobs_one_queue.png')
  before=u.GetForegroundWindow();rt.set_progress('q_load','loading',name='Nap model · mo phong',provider='GPU',percent=37,note='Đang nạp BiRefNet HR · kiểm thử giao diện, không tải model.');time.sleep(.4);report['pill_did_not_take_focus']=u.GetForegroundWindow()==before;shot('02_model_stage.png')
  rt.desktop.later(lambda:rt.desktop.set_collapsed(True));time.sleep(.3);shot('03_queue_circle.png');rt.desktop.later(lambda:rt.desktop.set_collapsed(False))
  report['cancel_dry']=rt.cancel_progress('helper:'+own[1])['ok'];wait(lambda:all(j['status']!='active' for j in get('/todbot/jobs')['jobs'] if j['id'] in own),seconds=12)
  status={j['id']:j for j in get('/todbot/jobs')['jobs'] if j['id'] in own};report['dry_result_done']=status[own[0]]['status']=='done';report['cancelled_delivery_no_output']=status[own[1]]['status']=='error' and status[own[1]]['code']=='cancelled' and not (out/'legacy_dry_result.png').exists();shot('04_done_cancelled.png')
  get('/todbot/ack?ids='+'|'.join(own));own=[]
  with rt.progress_lock:rt.progress.clear()
  # Fallback ownership release/reclaim, dry only; main controller/server never stops.
  rt.monitor.stop()
  with rt.monitor.lock:rt.monitor.rows.clear()
  q={'in':str(sample),'out':str(out/'fallback_dry.png'),'provider':'chatgpt','prompt':'Dry fallback only','dry':1,'dry_delay':3,'meta':json.dumps({'node_name':'KIEM THU FALLBACK'})}
  own.append(get('/todbot/submit?'+urllib.parse.urlencode(q))['id']);wait(lambda:any(v for _,v in legacy_windows()))
  report['fallback_visible_without_owner']=True
  rt.monitor.start();wait(progress_owner.manager_active);wait(lambda:not any(v for _,v in legacy_windows()));report['fallback_hides_on_reclaim']=True
  wait(lambda:all(j['status']!='active' for j in get('/todbot/jobs')['jobs'] if j['id'] in own),seconds=8);get('/todbot/ack?ids='+'|'.join(own));own=[]
  with rt.monitor.lock:rt.monitor.rows.clear()
  report['phase']='foreground';persist()
  # Foreground-only smoke uses a synthetic local image, no new SDK document.
  # Real Gửi protocol capture was checked separately on GUID-guarded throwaways.
  fgpid=w.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(fgpid))
  report['foreground_process_before_editor']=fgpid.value
  rt.capture({'id':'queue_front_preview','input':str(sample),'output':str(out/'unused_focus_result.png'),'function':'edit','meta':{'node_name':'KIEM THU EDITOR FOREGROUND'}})
  wait(lambda:hasattr(rt.desktop,'activation_done') and rt.desktop.activation_done.is_set(),seconds=5)
  report['editor_foreground_api_result']=rt.desktop.last_editor_foreground
  wait(lambda:js("document.activeElement?.id==='ed-prompt'"),seconds=5)
  report['editor_foreground_from_tray']=u.GetForegroundWindow()==rt.window.native.Handle.ToInt64();report['editor_visibly_raised']=getattr(rt.desktop,'editor_visible_raised',False);report['temporary_topmost_attention']=bool(getattr(rt.desktop,'editor_pin_until',0));report['prompt_focused']=True;capture(rt.window,out/'05_editor_foreground.png')
  js("closeEditor();navigate('overview');void(0)");time.sleep(5);audit('idle_overview')
  # Open an owned preview directly in-page: no OS activation, no SDK/cloud call.
  rt.captures['queue_preview']={'id':'queue_preview','input':str(sample),'output':str(out/'unused.png'),'function':'expand','meta':{'node_name':'Kiem thu xem truoc'}}
  js("openEditor('queue_preview');void(0)");time.sleep(5);audit('idle_editor')
  report['legacy_visible_final']=sum(v for _,v in legacy_windows());report['native_error']=getattr(rt.desktop,'error',None);report['phase']='finished'
 except Exception as e:
  import traceback;report['error']=type(e).__name__;report['message']=str(e);(out/'queue_test_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
 finally:
  for jid in own:
   try:
    if next((j['status'] for j in get('/todbot/jobs')['jobs'] if j['id']==jid),'active')!='active':get('/todbot/ack?ids='+jid)
   except Exception:pass
  persist()
