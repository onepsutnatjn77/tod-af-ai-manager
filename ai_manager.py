# Web UI entry point. The v2 controller/core/router/editor and v6 script protocol are retained.
import os,sys,json,time,threading,queue,copy,uuid,base64,io,re,ctypes,shutil,concurrent.futures
from pathlib import Path
if not getattr(sys,'frozen',False):
 p=Path(r'D:\affinity-dev\ai-manager-venv\Lib\site-packages')
 if p.is_dir():sys.path.append(str(p))
 p=Path(r'D:\affinity-dev\bgremove\.venv\Lib\site-packages')
 if p.is_dir():sys.path.append(str(p))
import core
from routing import FUNCTIONS,SUPPORTED,ENGINE_NAMES,DEFAULT_ROUTES,FAL_PRESETS
from editor import process
from prompt_store import PromptStore
from desktop import DesktopIntegration,SingleInstance
from queue_progress import ProgressMonitor
from autostart import is_autostart_enabled, set_autostart
from updater import UpdateManager, ExtensionUpdateManager
# Legacy editor imports this only if explicitly instantiated. No legacy editor is shown in UI3.
from legacy_ui import Tooltip
HERE=core.HERE
ASSETS=(Path(getattr(sys,'_MEIPASS',HERE))/'web') if getattr(sys,'frozen',False) else HERE/'web'

def fallback(message):
 if os.name=='nt':ctypes.windll.user32.MessageBoxW(None,message,'Affinity AI Manager',0x10)
 else:print(message)

def safe(value):
 if isinstance(value,dict):return {k:('••••••••' if re.fullmatch(r'(api_key|fal_key|key|token|server_token|bridge_token|secret|password|authorization)',k,re.I) else safe(v)) for k,v in value.items()}
 if isinstance(value,list):return [safe(v) for v in value]
 return value

def jid_alive(app,jid):
 try:return jid in app.job_results and not app.job_results[jid].get('collected')
 except Exception:return True

def get_desktop_dir():
 try:
  import winreg
  key=winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
  val,_=winreg.QueryValueEx(key,"Desktop")
  winreg.CloseKey(key)
  p=Path(os.path.expandvars(val))
  if p.is_dir():return p
 except Exception:pass
 p=Path(os.environ.get('USERPROFILE',''))/'OneDrive'/'Desktop'
 if p.is_dir():return p
 return Path(os.environ.get('USERPROFILE',''))/'Desktop'

def ensure_temp_dir():
 try:
  desk=get_desktop_dir()
  temp_dir=desk/'.ai_temp'
  if not temp_dir.is_dir():
   temp_dir.mkdir(parents=True,exist_ok=True)
   try:
    import subprocess
    subprocess.run(['attrib','+h',str(temp_dir)],shell=True,capture_output=True)
   except Exception:pass
  return temp_dir
 except Exception:return None

def cleanup_temp_files(max_age_sec=1800):
 try:
  desk=get_desktop_dir()
  temp_dir=desk/'.ai_temp'
  now=time.time()
  for d in (desk,temp_dir):
   if not d.is_dir():continue
   for p in d.iterdir():
    if not p.is_file():continue
    name=p.name
    if name.startswith(('_aimgr_','_aiedit_probe_')):
     try:
      if now-p.stat().st_mtime>max_age_sec:
       p.unlink(missing_ok=True)
     except Exception:pass
 except Exception:pass

def _watch_svg_progress(rt,jid):
 stop=threading.Event()
 def loop():
  while not stop.wait(1.0):
   if jid in rt.cancelled or rt.closing:break
   code,h=core.http_json('http://127.0.0.1:8081/health',timeout=1.0)
   if code==200 and isinstance(h,dict):
    if h.get('loading'):rt.set_progress(jid,'loading',percent=15,note='Đang nạp model Unlimited-SVG lên GPU…');continue
    if h.get('generating'):
     tok=int(h.get('tokens_generated') or 0);mx=max(1,int(h.get('max_new_tokens') or 16384));tps=float(h.get('tok_per_sec') or 0)
     if tok>0:rt.set_progress(jid,'processing',percent=min(96,max(5,round(tok/mx*95))),note=f'Đang vẽ SVG · {tok:,}/{mx:,} tokens · {tps:.1f} tok/s')
     else:rt.set_progress(jid,'processing',percent=3,note='Đang đọc ảnh 2048×2048 trên GPU…')
 threading.Thread(target=loop,daemon=True).start()
 return stop

def _watch_upscale_progress(rt,jid):
 stop=threading.Event()
 def loop():
  while not stop.wait(1.0):
   if jid in rt.cancelled or rt.closing:break
   code,h=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=1.5)
   if code==200 and isinstance(h,dict):
    sv=h.get('seedvr2') or {}
    if sv.get('upscaling'):
     idx=int(sv.get('tile_index') or 0);tot=max(1,int(sv.get('tile_total') or 1));el=int(sv.get('elapsed_s') or 0)
     pct=min(96,max(5,round((max(0,idx-1)+0.5)/tot*95))) if tot>1 else None
     note=f'Đang phóng to ô {idx}/{tot} · {el} giây' if tot>1 else f'Đang phóng to bằng SeedVR2 · {el} giây'
     rt.set_progress(jid,'processing',percent=pct,note=note)
 threading.Thread(target=loop,daemon=True).start()
 return stop

class Runtime:
 def __init__(self):
  self.monitor=ProgressMonitor(self);self.cancelled=set();self.app=None;self.window=None;self.ready=threading.Event();self.error=None;self.captures={};self._recent={};self._dedup_lock=threading.Lock();self.last_capture=None;self.logs=[];self.events=[];self.svg_history=[];self.testing='--web-test' in sys.argv;self.closing=False;self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=6);self.desktop=None;self.paused=False;self.progress={};self.progress_lock=threading.RLock();self.prompts=PromptStore(HERE/'data'/('prompts_ui31_test.json' if '--ui31-test' in sys.argv else 'prompts.json'))
  def _notify_tray(msg):
   try:
    if self.desktop and self.desktop.ready.is_set():
     self.desktop.later(lambda:self.desktop.tray.ShowBalloonTip(4000,'Affinity AI Manager',msg,self.desktop.TipIcon.Info))
   except Exception:pass
  def _quit_for_update():
   try:
    if self.desktop and self.desktop.ready.is_set():self.desktop.later(self.desktop.quit)
    else:os._exit(0)
   except Exception:os._exit(0)
  self.updater=UpdateManager(lambda:(self.app.cfg if self.app else {}),lambda:(self.app.mode if self.app else 'maykhach'),log=self.log,on_quit=_quit_for_update,on_notify=_notify_tray)
  self.ext_updater=ExtensionUpdateManager(lambda:(self.app.cfg if self.app else {}),log=self.log,on_notify=_notify_tray)
 def start(self):
  def tkloop():
   try:
    from legacy_ui import App
    a=App();a.withdraw();self.app=a
    original=a.log
    def log(text):original(text);self.log(text)
    a.log=log;a.open_capture=self.capture
    old_ack=a.ack_results
    def ack(ids):
     value=old_ack(ids)
     for ident in ids:
      job=a.job_results.get(ident,{})
      cid=job.get('capture_id') or job.get('capture',{}).get('id')
      if cid and job.get('status')=='done' and job.get('collected'):self.set_progress(ident,'done',percent=100,note='Hoàn tất · ảnh gốc được giữ lại.')
      out=job.get('out')
      if out:
       for ext in ['.prompt.txt','.mask.png','.png','_color.png']:
        try:
         f=Path(out).with_suffix(ext) if ext.startswith('.') else Path(out).with_name(Path(out).stem+ext)
         if f.is_file():f.unlink(missing_ok=True)
        except Exception:pass
      if cid and cid in self.captures:
       c=self.captures[cid]
       for k in ('input','mask','manifest'):
        p=c.get(k)
        if p and Path(p).is_file():
         try:Path(p).unlink(missing_ok=True)
         except Exception:pass
     return value
    a.ack_results=ack;a.router.ack_results=ack;self.ready.set();a.mainloop()
   except Exception as e:self.error=type(e).__name__;self.ready.set()
  threading.Thread(target=tkloop,name='v2-controller',daemon=True).start()
  ensure_temp_dir()
  cleanup_temp_files(max_age_sec=300)
  def cleaner_loop():
   while not self.closing:
    time.sleep(600)
    cleanup_temp_files(max_age_sec=1800)
  threading.Thread(target=cleaner_loop,name='temp-cleaner',daemon=True).start()
  if not self.ready.wait(20) or self.error:raise RuntimeError('Không bật được bộ điều phối. Xem hướng dẫn khôi phục v2.')
 def call(self,fn,timeout=15):
  event=threading.Event();result={}
  def run(_):
   try:result['value']=fn()
   except Exception:result['error']=True
   finally:event.set()
  self.app.q.put(('callback',run,None))
  if not event.wait(timeout):raise RuntimeError('Bộ điều phối chưa phản hồi. Đợi một chút rồi thử lại.')
  if result.get('error'):raise RuntimeError('Chưa hoàn tất thao tác. Kiểm tra thông tin và thử lại.')
  return result.get('value')
 def log(self,text):
  s=str(text)
  values=[self.app.cfg.get('server_token',''),*self.app.router.keys().values()]
  for v in values:
   if v:s=s.replace(v,'[đã ẩn]')
  self.logs.append({'time':time.strftime('%H:%M:%S'),'text':s});self.logs=self.logs[-150:]
 def capture(self,c):
  ident=str(c.get('id') or uuid.uuid4().hex[:12]);c=copy.deepcopy(c);c['id']=ident;self.captures[ident]=c;self.last_capture=ident
  try:
   from PIL import Image
   with Image.open(c['input']) as image:w,h=image.size
   size=Path(c['input']).stat().st_size;unit=f'{size/1024/1024:.1f} MB' if size>1024*1024 else f'{size/1024:.1f} KB'
   c['source_size']=f'{w} × {h} px · {unit}'
   self.set_progress(ident,'received',percent=3,size=f'{w} × {h} px · {unit}',note=f'{w} × {h} px · {unit}')
  except Exception:self.set_progress(ident,'received',percent=3,note='Đang kiểm tra ảnh nguồn…')
  def show():
   if self.window and not c.get('quick'):
    try:
     self.window.run_js('window.openEditor('+json.dumps(ident)+').then(()=>'+('document.querySelector("#ed-prompt")?.focus({preventScroll:true})' if self.app.cfg.get('editor_foreground',True) else 'void(0)')+'); void(0)')
     if os.name=='nt':
      self.desktop.restore(editor=True) if self.desktop and self.app.cfg.get('editor_foreground',True) else None
    except Exception:pass
   fixture=self.testing and c.get('meta',{}).get('node_name','').startswith('UI3TEST')
   if c.get('quick'):
    self.submit({'capture_id':ident,'function':c.get('function','bg'),'use_selection':bool(c.get('mask'))},mock=fixture and not c.get('test_real'))
   elif fixture:
    time.sleep(.8);self.submit({'capture_id':ident,'function':'edit','prompt':'UI3 mock only','engine':'extension','model':'chatgpt'},mock=True)
  threading.Thread(target=show,daemon=True).start()
  return ident
 def submit(self,v,mock=False):
  a=self.app;c=copy.deepcopy(self.captures.get(v.get('capture_id')))
  # v6.3: one click = one job. A repeated identical submit within 8 s returns the existing job instead of calling the provider again.
  dkey=json.dumps([v.get('capture_id'),v.get('function'),v.get('prompt',''),v.get('extent'),v.get('engine'),v.get('model'),v.get('factor'),v.get('strokes'),v.get('params')],sort_keys=True,default=str)
  with self._dedup_lock:
   hit=self._recent.get(dkey)
   if hit and time.monotonic()-hit[1]<8 and not mock and jid_alive(a,hit[0]):return {'ok':True,'id':hit[0],'duplicate':True}
  if not c:raise ValueError('Chưa có ảnh nguồn. Chạy “Gửi sang AI Manager” trong Affinity.')
  mock=bool(mock and self.testing)
  fn=v.get('function',c.get('function','edit'));route=copy.deepcopy(a.cfg['routes'].get(fn,DEFAULT_ROUTES['edit']));route['engine']=v.get('engine',route['engine']);route['model']=v.get('model',route.get('model',''));route['params']=v.get('params',route.get('params',{})) or {}
  if fn not in FUNCTIONS or route['engine'] not in SUPPORTED[fn]:raise ValueError('Cách xử lý chưa hỗ trợ chức năng này.')
  if '--ui31-test' in sys.argv and c.get('meta',{}).get('node_name','').startswith(('UI31','UI3TEST')) and route['engine']!='local' and not mock:raise ValueError('Kiểm thử chỉ dùng GPU miễn phí hoặc mock.')
  if route['engine']=='generic':route['provider']=v.get('provider') or route.get('provider','')
  if fn=='expand':route['params'].update(dict(zip(('left','right','top','bottom'),[max(0,int(x)) for x in v.get('extent',[0,0,0,0])])))
  if fn=='upscale':route['params']['factor']=float(v.get('factor',route['params'].get('factor',2)))
  if route['engine']=='extension':
   b_model=v.get('browser_model') or route.get('params',{}).get('model')
   if b_model:route['params']['model']=b_model
   elif route['model']=='mai':route['params']['model']=(a.cfg.get('mai_models') or ['MAI-Image-2.6'])[0]
  if fn=='edit' and not str(v.get('prompt','')).strip():raise ValueError('Nhập mô tả muốn sửa trước khi gửi.')
  c.update(function=fn,prompt=str(v.get('prompt','')),refs=v.get('refs',[]),use_selection=bool(v.get('use_selection',bool(c.get('mask')))),strokes=v.get('strokes',[]),route=route)
  jid=uuid.uuid4().hex[:12]
  with self._dedup_lock:self._recent[dkey]=(jid,time.monotonic())
  # Unique output per submission: keep parallel jobs on the same capture independent.
  c['output']=str(Path(c['output']).with_name(Path(c['output']).stem+'_'+jid+'.png'))
  def register():a.job_results[jid]={'id':jid,'status':'running','capture':c,'created':time.time(),'quick':bool(c.get('quick'))};a.persist_results()
  self.call(register)
  try:self.prompts.add(c.get('prompt',''),fn,route)
  except Exception:self.log('Chưa lưu được lịch sử prompt; tác vụ vẫn tiếp tục.')
  self.set_progress(jid,'received',provider={'local':'GPU · '+str(route.get('model','')),'fal':'fal.ai · '+str(route.get('model','')),'extension':str(route.get('model','')),'generic':str(route.get('provider',''))}.get(route['engine'],route['engine']),name=c.get('meta',{}).get('node_name','Ảnh'),function=fn,percent=3,size=c.get('source_size',self.progress.get(c['id'],{}).get('size','')),note=c.get('source_size',self.progress.get(c['id'],{}).get('size','Đã nhận ảnh nguồn.')),job_id=jid,capture_id=c['id'])
  with self.progress_lock:self.progress.pop(c['id'],None)
  def work():
   try:
    while self.paused and not self.closing and jid not in self.cancelled:
     self.set_progress(jid,'paused',percent=None,note='Mở menu khay → Tiếp tục xử lý.');time.sleep(.25)
    if self.closing:raise RuntimeError('Manager đang thoát.')
    if jid in self.cancelled:raise RuntimeError('Đã hủy nhận.')
    if route['engine']=='local' and not mock:
     # Preserve existing lifecycle/model logic; merely make auto-loading visible in UI.
     code,health=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=6)
     if code!=200 or not health.get('ok'):
      if a.mode=='maychu':
       self.set_progress(jid,'loading',percent=0,note='Đang bật máy chủ AI…');a.server.start()
      else:raise RuntimeError('Máy khách chưa kết nối được máy chủ.')
     key=route.get('model') or ('hr' if fn=='bg' else 'unlimited_svg' if fn=='svg' else 'seedvr2' if fn=='upscale' else 'lama')
     code,health=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=6)
     loaded=(health.get('lama') or {}).get('loaded') if key=='lama' else key in (health.get('models_loaded') or [])
     if not loaded:
      load_started=time.monotonic();expected=float(a.cfg.get('load_timings',{}).get(key,40 if key in ('hr','matting') else 18 if key=='unlimited_svg' else 12))
      self.set_progress(jid,'loading',percent=0,note='Đang chuẩn bị '+{'hr':'BiRefNet HR','matting':'BiRefNet Matting','lama':'LaMa','qwen_edit':'Qwen Edit 2.1','flux3_klein':'FLUX 3 Klein','unlimited_svg':'Unlimited-SVG','seedvr2':'SeedVR2 3B (INT8)'}.get(key,key))
      def begin_load():
       a.health=health
       if key not in a.ops:a.toggle_model(key)
      self.call(begin_load)
      deadline=time.monotonic()+300
      while time.monotonic()<deadline:
       if jid in self.cancelled:raise RuntimeError('Đã hủy nhận.')
       if key in a.errors:raise RuntimeError('Chưa nạp được model.')
       code,hh=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=6)
       ready=(hh.get('lama') or {}).get('loaded') if key=='lama' else key in (hh.get('models_loaded') or [])
       if ready:break
       op=a.ops.get(key,{})
       expected=float(op.get('expected',expected));elapsed=time.monotonic()-load_started
       self.set_progress(jid,'loading',percent=min(92,round(elapsed/max(1,expected)*90)),note=f'Đang nạp model · {int(elapsed)} giây · chưa sẵn sàng')
       time.sleep(.35)
      else:raise RuntimeError('Hết thời gian chờ nạp model.')
    self.set_progress(jid,'processing',percent=None,note='Đang xử lý ảnh · bạn vẫn làm việc bình thường.')
    if jid in self.cancelled:raise RuntimeError('Đã hủy nhận.')
    svg_stop=_watch_svg_progress(self,jid) if (fn=='svg' and not mock) else (_watch_upscale_progress(self,jid) if (fn=='upscale' and route['engine']=='local' and not mock) else None)
    try:result=process(a,c,jid,mock=mock)
    finally:
     if svg_stop:svg_stop.set()
    if fn=='svg' and result.get('status')=='done' and result.get('svg_path'):
     self.svg_history=([{'id':jid,'name':c.get('meta',{}).get('node_name','Ảnh'),'svg_path':result['svg_path'],'created':time.time()}]+self.svg_history)[:20]
   except Exception as e:
    self.log(f'Lỗi xử lý ({fn}): {e}')
    result={'id':jid,'status':'error','meta':c.get('meta',{}),'error':str(e) if fn=='svg' else 'Chưa xử lý được. Kiểm tra model, mô tả hoặc cấu hình nhà cung cấp rồi thử lại.'}
   if jid in self.cancelled:result={'id':jid,'status':'error','meta':c.get('meta',{}),'error':'Đã hủy nhận kết quả. Ảnh nguồn được giữ nguyên.'}
   result['created']=time.time();result['quick']=bool(c.get('quick'));result['function']=fn;result['capture_id']=c['id']
   def finish():
    if jid in self.cancelled:result.update(status='error',error='Đã hủy nhận kết quả. Ảnh nguồn được giữ nguyên.')
    a.job_results[jid]=result;a.persist_results();self.set_progress(jid,'cancelled' if jid in self.cancelled else ('waiting' if result['status']=='done' else 'error'),percent=100 if result['status']=='done' else 0,note='Đã hủy nhận ảnh · ảnh nguồn không thay đổi.' if jid in self.cancelled else ('Ảnh đã sẵn sàng · đang chờ Affinity nhận.' if result['status']=='done' else 'Không tự gửi lại. Kiểm tra model/kết nối rồi chạy lại script.'));self.log('Ảnh đã xong — chờ Affinity nhận.' if result['status']=='done' else result['error'])
   try:self.call(finish)
   except Exception:pass
   if self.paused:self.unload_when_idle()
  self.pool.submit(work);return {'ok':True,'id':jid}
 def set_progress(self,ident,stage,**values):
  with self.progress_lock:
   old=self.progress.get(ident,{});now=time.time();history=old.get('stages',[])
   if old.get('stage')!=stage:history=(history+[{'stage':stage,'at':now}])[-12:]
   self.progress[ident]={**old,'id':ident,'stage':stage,'started':old.get('started',now),'updated':now,'stages':history,**values}
   if len(self.progress)>120:
    for key in list(self.progress)[:-100]:self.progress.pop(key,None)
 def progress_snapshot(self):
  with self.progress_lock:
   now=time.time();rows=[]
   for value in self.progress.values():
    if value['stage'] in ('done','error','waiting','cancelled') and now-value['updated']>(7 if value['stage']=='done' else 22):continue
    # An editor source waiting for Send must not keep a busy pill on screen forever.
    if value['stage']=='received' and not value.get('job_id') and now-value['updated']>5:continue
    rows.append(copy.deepcopy(value))
   rows.sort(key=lambda x:(x['stage'] in ('received','loading','processing','paused'),x['started']))
   return self.monitor.merge(rows)
 def cancel_progress(self,ident):
  return self.monitor.cancel(str(ident))
 def toggle_pause(self):
  self.paused=not self.paused
  if self.paused:
   def drain():
    while self.paused and not self.closing and jid not in self.cancelled:
     with self.progress_lock:busy=any(v['stage'] in ('loading','processing','cancelling') or (v['stage']=='received' and v.get('job_id')) for v in self.progress.values())
     if not busy:self.unload_when_idle();return
     time.sleep(.3)
   threading.Thread(target=drain,daemon=True).start()
  self.log('Đã tạm dừng. Tác vụ đang xử lý sẽ chạy xong; tác vụ mới đợi tiếp tục.' if self.paused else 'Đã tiếp tục xử lý ảnh.')
 def unload_when_idle(self):
  with self.progress_lock:
   if any(v['stage'] in ('loading','processing','cancelling') for v in self.progress.values()):return
  if not self.paused:return
  def unload():
   a=self.app
   for key in ['hr','matting','lama','bonsai','qwen_edit','flux3_klein','unlimited_svg','seedvr2']:
    loaded=a.health.get('lama',{}).get('loaded') if key=='lama' else key in a.health.get('models_loaded',[])
    if loaded and key not in a.ops:a.toggle_model(key)
  try:self.call(unload)
  except Exception:pass
 def close(self):
  if self.closing:return
  self.closing=True;self.monitor.stop()
  try:self.updater.stop()
  except Exception:pass
  try:self.ext_updater.stop()
  except Exception:pass
  try:cleanup_temp_files(max_age_sec=60)
  except Exception:pass
  try:self.call(lambda:self.app.close(),timeout=4)
  except Exception:pass
  self.pool.shutdown(wait=False)

class Api:
 def __init__(self,runtime):self._rt=runtime
 def state(self):
  r=self._rt;a=r.app
  def read():
   h=a.health;b=a.bridge_h;cfg=a.cfg;ops={}
   for k,v in a.ops.items():
    elapsed=time.monotonic()-v['start'];ops[k]={'stage':v['label'],'elapsed':round(elapsed,1),'expected':v['expected'],'percent':min(92,round(elapsed/max(1,v['expected'])*90))}
   jobs=[];quick=[]
   for j in a.job_results.values():
    meta=j.get('meta') or (j.get('capture') or {}).get('meta',{});item={'id':j['id'],'name':meta.get('node_name','Ảnh'),'status':j.get('status'),'created':j.get('created',time.time()),'error':j.get('error',''),'collected':bool(j.get('collected')),'svg_path':j.get('svg_path') or meta.get('svg_path','')}
    if j.get('quick'):quick.append({**item,'function':j.get('function') or j.get('capture',{}).get('function'),'capture_id':j.get('capture_id') or j.get('capture',{}).get('id')})
    if not j.get('collected'):jobs.append(item)
   profile='Chưa đọc được';firewall='Chưa đọc được'
   text=a.net.get('text','');decoder=json.JSONDecoder();rest=text.strip()
   while rest:
    try:obj,n=decoder.raw_decode(rest);rest=rest[n:].strip()
    except Exception:break
    for row in obj if isinstance(obj,list) else [obj]:
     if 'NetworkCategory' in row:profile='Riêng tư (Private)' if row['NetworkCategory'] in (1,'Private') else 'Công cộng (Public)'
     if row.get('Name')=='Private' and 'Enabled' in row:firewall='Đang bật' if row['Enabled'] else 'Đang tắt'
   return safe({'mode':a.mode,'server':bool(h.get('ok')),'bridge':b.get('status')=='online','extension':bool(b.get('worker_connected')),'fal':bool((h.get('cloud') or {}).get('has_key')),'models_loaded':h.get('models_loaded',[]),'loading':h.get('loading',[]),'lama':h.get('lama',{}),'bonsai':h.get('bonsai',{}),'qwen_edit':h.get('qwen_edit',{}),'flux3_klein':h.get('flux3_klein',{}),'unlimited_svg':h.get('unlimited_svg',{}),'seedvr2':h.get('seedvr2',{}),'ops':ops,'errors':a.errors,'gpu':{'name':h.get('gpu_name') or h.get('name','GPU máy chủ'),'used':h.get('gpu_used_mb') or h.get('vram_allocated_mb',0),'total':h.get('gpu_total_mb') or h.get('vram_total_mb',0),'free':h.get('gpu_free_mb',0)},'idle_minutes':cfg.get('idle_unload_min',10),'idle_seconds':round(a.idle_age()),'host':cfg.get('server_host',''),'token_set':bool(cfg.get('server_token')),'share':cfg.get('lan_share',True),'lan':a.lan_h,'profile':profile,'firewall':firewall,'routes':cfg['routes'],'functions':FUNCTIONS,'supported':SUPPORTED,'providers':cfg.get('providers',{}),'extension_providers':cfg.get('extension_providers',[]),'extension_models':cfg.get('extension_models',{}),'extension_data':a.ext.get('providers',{}),'mai_models':cfg.get('mai_models',[]),'jobs':jobs,'quick_jobs':quick[-8:],'svg_history':r.svg_history,'logs':r.logs[-80:],'capture_id':r.last_capture,'theme':cfg.get('ui3_theme','light'),'heartbeats':a.ui_heartbeats,'editor_foreground':cfg.get('editor_foreground',True),'close_behavior':cfg.get('close_behavior','tray'),'autostart':is_autostart_enabled(),'paused':r.paused,'job_progress':r.progress_snapshot(),'update':r.updater.status(),'ext_update':r.ext_updater.status(),'app_version':r.updater.local()})
  try:return r.call(read)
  except Exception:return {'error':'Đang kết nối bộ điều phối…'}
 def action(self,name,value=None):
  r=self._rt;a=r.app
  def run():
   if name=='pause':r.toggle_pause()
   elif name=='model':a.toggle_model(value)
   elif name=='open_url':
    import webbrowser;webbrowser.open(value or 'http://localhost:8080')
   elif name=='server_start':a.begin('server',a.server.start,15)
   elif name=='server_stop':a.begin('server',lambda:(a.server.stop(),True)[1],8,record_timing=False)
   elif name=='bridge':a.begin('bridge',a.bridge.start,8)
   elif name=='lan_test':a.test_lan()
   elif name=='extension_refresh':a.refresh_ext()
   elif name=='open_providers_file':
    import os
    ext=core.discover_extension_dir(a.cfg)
    pj=(ext/'providers.json') if ext else None
    if pj and pj.is_file():
     os.startfile(str(pj))
     return {'ok':True,'message':'Đã mở providers.json.'}
    return {'ok':False,'message':'Không tìm thấy providers.json trong extension.'}
   elif name=='add_extension_model':
    p=(value or {}).get('provider')
    m=str((value or {}).get('model','')).strip()
    if p and m:
     cur=a.cfg.setdefault('extension_models',{}).setdefault(p,[])
     if m not in cur:cur.append(m)
     if p=='mai':
      mcur=a.cfg.setdefault('mai_models',[])
      if m not in mcur:mcur.append(m)
     a.save();a.refresh_ext()
     return {'ok':True,'message':f'Đã thêm model {m} cho {p}.'}
    return {'ok':False,'message':'Thiếu tên model hoặc nhà cung cấp.'}
   elif name=='share':a.share.set(bool(value));a.save_share()
   elif name=='mode':a.cfg['mode']=value;a.save()
   else:return {'ok':False,'message':'Thao tác chưa được hỗ trợ.'}
   return {'ok':True,'message':'Đã lưu. Đóng và mở lại Manager để áp dụng.' if name=='mode' else ('Đã lưu chia sẻ; khởi động lại máy chủ để áp dụng.' if name=='share' else 'Đang thực hiện…')}
  try:return r.call(run)
  except Exception:return {'ok':False,'message':'Chưa thực hiện được. Đợi một chút rồi thử lại.'}
 def save_lan(self,host,new_token=''):
  def run():
   a=self._rt.app;a.host.set(str(host).strip())
   if new_token:a.token.set(str(new_token).strip())
   a.save_lan();return {'ok':True,'message':'Đã lưu kết nối. Đang kiểm tra…'}
  return self._rt.call(run)
 def reveal_lan(self):
  # The ONLY secret-returning method. UI calls only after an explicit Reveal click.
  return self._rt.call(lambda:self._rt.app.cfg.get('server_token',''))
 def save_idle(self,minutes):
  def run():
   a=self._rt.app;a.idle_on.set(float(minutes)>0);a.idle.set(max(1,min(60,float(minutes) or 10)));a.save_idle();return {'ok':True,'message':'Đã lưu thời gian nhả bộ nhớ.'}
  return self._rt.call(run)
 def save_routes(self,rows):
  try:
   for row in rows:
    fn=row['id'];assert row['engine']!='generic' or row.get('provider') in self._rt.app.cfg.get('providers',{});assert fn in FUNCTIONS and row['engine'] in SUPPORTED[fn];assert isinstance(row.get('params',{}),dict)
   def run():
    a=self._rt.app
    for row in rows:
     ev,mv,pv=a.route_vars[row['id']];ev.set(ENGINE_NAMES[row['engine']]);mv.set(row.get('provider','') if row['engine']=='generic' else row.get('model',''));pv.set(json.dumps(row.get('params',{})))
    a.save_routes()
    for row in rows:
     if row['engine']=='generic' and row.get('model'):a.cfg['routes'][row['id']]['model']=row['model']
    a.save();return {'ok':True,'message':'Đã lưu mặc định. Script tự dùng cấu hình mới.'}
   return self._rt.call(run)
  except Exception:return {'ok':False,'message':'Kiểm tra nhà cung cấp, model và tham số JSON.'}
 def provider_save(self,v):
  try:
   a=self._rt.app;pid=str(v.get('id','')).strip()
   if pid=='fal':
    key=str(v.get('key','')).strip()
    if key:
     if a.mode!='maychu':return {'ok':False,'message':'Hãy đổi khóa fal trong Manager trên máy chủ GPU.'}
     path=Path(r'D:\affinity-dev\ai-tools\config.json');cfg=json.loads(path.read_text(encoding='utf-8-sig'));backup=Path(str(path)+'.bak_pre_ui3_20261108')
     if not backup.exists():shutil.copy2(path,backup)
     cfg['fal_key']=key;path.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
   else:
    if not re.fullmatch(r'[a-z0-9_-]{1,40}',pid):raise ValueError()
    p={k:v.get(k,'') for k in ('name','base_url','endpoint','auth_header','auth_prefix','response_field')}
    if not p['base_url'].startswith('https://'):raise ValueError()
    p['models']=[str(x).strip() for x in v.get('models',[]) if str(x).strip()];p['request']=v.get('request',{})
    if not isinstance(p['request'],dict):raise ValueError()
    self._rt.call(lambda:(a.cfg.setdefault('providers',{}).__setitem__(pid,p),a.save()))
    if v.get('key'):a.router.set_key(pid,str(v['key']))
   return {'ok':True,'message':'Đã lưu. Khóa không được ghi vào nhật ký.'}
  except Exception:return {'ok':False,'message':'Chưa lưu. Kiểm tra ID, HTTPS và JSON ánh xạ.'}
 def provider_remove(self,pid):
  if pid=='fal':return {'ok':False,'message':'fal.ai là tích hợp có sẵn.'}
  def run():a=self._rt.app;a.cfg.get('providers',{}).pop(pid,None);a.save();return {'ok':True,'message':'Đã xóa cấu hình nhà cung cấp.'}
  return self._rt.call(run)
 def provider_check(self,pid):
  # Same free configuration-only check as v2; never issues a paid/auth request.
  if pid=='fal':return {'ok':True,'message':'Đã có khóa trong máy chủ; chưa gọi tạo ảnh.' if self._rt.app.health.get('cloud',{}).get('has_key') else 'Chưa có khóa hoặc máy chủ chưa bật.'}
  p=self._rt.app.cfg.get('providers',{}).get(pid,{})
  return {'ok':bool(p.get('base_url','').startswith('https://')),'message':'Cấu hình HTTPS hợp lệ; chưa gọi API tạo ảnh.' if p.get('base_url','').startswith('https://') else 'Kiểm tra địa chỉ HTTPS.'}
 def add_mai(self,label):
  if not str(label).strip() or len(str(label))>120:return {'ok':False,'message':'Nhập đúng tên model có trên trang MAI.'}
  def run():
   a=self._rt.app;a.cfg['mai_models']=list(dict.fromkeys(a.cfg.get('mai_models',[])+[str(label).strip()]));a.save();return {'ok':True,'message':'Đã thêm tên phiên bản MAI, chưa tạo ảnh.'}
  return self._rt.call(run)
 def select_adapter(self):
  import webview
  files=self._rt.window.create_file_dialog(webview.FileDialog.OPEN,file_types=('JavaScript (*.js)',))
  if not files:return {'ok':False,'message':'Chưa chọn file.'}
  p=Path(files[0]);dst=HERE/'adapters_pending';dst.mkdir(exist_ok=True);shutil.copy2(p,dst/p.name)
  return {'ok':True,'message':'Đã lưu adapter chờ. Cần review sites/*.js, IG_PROVIDERS và manifest rồi tự tải lại Chrome.'}
 def save_close_behavior(self,value):
  if value not in ('tray','exit'):return {'ok':False,'message':'Chọn cách đóng cửa sổ hợp lệ.'}
  def save():self._rt.app.cfg['close_behavior']=value;self._rt.app.save();return {'ok':True,'message':'Đã lưu cách đóng cửa sổ.'}
  return self._rt.call(save)
 def cancel_progress(self,ident):return self._rt.cancel_progress(ident)
 def save_editor_foreground(self,value):
  def save():self._rt.app.cfg['editor_foreground']=bool(value);self._rt.app.save();return {'ok':True,'message':'Đã lưu cách mở cửa sổ sửa ảnh.'}
  return self._rt.call(save)
 def save_autostart(self,value):
  ok,msg=set_autostart(bool(value))
  if ok:
   def save():self._rt.app.cfg['autostart']=bool(value);self._rt.app.save();return {'ok':True,'message':msg}
   return self._rt.call(save)
  return {'ok':False,'message':msg}
 def check_update(self):return self._rt.updater.check_now(quiet=False,prompt_user=True)
 def apply_update(self):return self._rt.updater.apply_update()
 def check_ext_update(self):return self._rt.ext_updater.check_now(quiet=False,prompt_user=True)
 def apply_ext_update(self):return self._rt.ext_updater.apply_update()
 def publish_update(self):return self._rt.updater.publish_local_update()
 def save_erase_params(self,grow,feather):
  try:
   grow=max(0,int(grow));feather=max(0,int(feather))
   def run():
    a=self._rt.app
    params={'grow':grow,'feather':feather}
    a.cfg.setdefault('routes',{}).setdefault('erase',{})['params']=params
    if hasattr(a,'route_vars') and 'erase' in a.route_vars:
     try:
      _,_,pv=a.route_vars['erase']
      pv.set(json.dumps(params))
     except Exception:pass
    if hasattr(a,'save_routes'):
     try:a.save_routes()
     except Exception:pass
    a.save()
    return {'ok':True,'message':f'Đã lưu thông số xóa: Nới vùng {grow}px, Làm mềm {feather}px.'}
   return self._rt.call(run)
  except Exception as e:return {'ok':False,'message':str(e)}
 def editor_release(self):
  if self._rt.desktop:self._rt.desktop.later(self._rt.desktop.release_editor)
  return {'ok':True}
 def prompt_list(self):return self._rt.prompts.list()
 def prompt_favorite(self,value):
  try:self._rt.prompts.favorite(value);return {'ok':True,'message':'Đã lưu vào Prompt hay dùng.'}
  except Exception:return {'ok':False,'message':'Chưa lưu được. Kiểm tra tên và nội dung prompt.'}
 def prompt_delete(self,kind,ident):
  try:self._rt.prompts.delete(kind,ident);return {'ok':True,'message':'Đã xóa prompt đã chọn.'}
  except Exception:return {'ok':False,'message':'Chưa xóa được. Thử lại sau.'}
 def prompt_import(self):
  import webview
  files=self._rt.window.create_file_dialog(webview.FileDialog.OPEN,file_types=('Prompt (*.json;*.txt)',))
  if not files:return {'ok':False,'message':'Chưa chọn file.'}
  try:
   p=Path(files[0])
   if p.stat().st_size>10*1024*1024:raise ValueError()
   count=self._rt.prompts.import_text(p.read_text(encoding='utf-8-sig'),plain=p.suffix.lower()=='.txt')
   return {'ok':True,'message':f'Đã nhập {count} prompt. Lịch sử giữ 500 mục mới nhất.'}
  except Exception:return {'ok':False,'message':'Không đọc được. Chọn JSON xuất từ Manager hoặc TXT, mỗi dòng một prompt (dưới 10 MB).'}
 def prompt_export(self):
  import webview
  files=self._rt.window.create_file_dialog(webview.FileDialog.SAVE,save_filename='Affinity_Prompts.json',file_types=('JSON (*.json)',))
  if not files:return {'ok':False,'message':'Chưa chọn nơi lưu.'}
  try:Path(files[0]).write_text(self._rt.prompts.export_text(),encoding='utf-8');return {'ok':True,'message':'Đã xuất prompt. File có nội dung mô tả, không có khóa API.'}
  except Exception:return {'ok':False,'message':'Chưa ghi được file. Chọn thư mục có quyền ghi.'}
 def capture_info(self,ident):
  c=self._rt.captures.get(ident)
  if not c:return {'ok':False,'message':'Chưa nhận ảnh từ Affinity.'}
  return {'ok':True,'id':ident,'name':c.get('meta',{}).get('node_name','Ảnh'),'function':c.get('function','edit'),'has_selection':bool(c.get('mask')),'preview':self._preview(c['input']),'width':self._size(c['input'])[0],'height':self._size(c['input'])[1]}
 def _size(self,path):
  from PIL import Image
  with Image.open(path) as im:return im.size
 def _preview(self,path):
  from PIL import Image
  with Image.open(path) as im:
   im=im.convert('RGBA');im.thumbnail((1400,1100));b=io.BytesIO();im.save(b,format='PNG',compress_level=3);return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
 def select_refs(self):
  import webview
  files=self._rt.window.create_file_dialog(webview.FileDialog.OPEN,allow_multiple=True,file_types=('Ảnh (*.png;*.jpg;*.jpeg;*.webp)',))
  out=[]
  for path in (files or [])[:5]:
   try:out.append({'path':str(path),'name':Path(path).name,'preview':self._preview(path)})
   except Exception:pass
  return out
 def submit(self,value):
  try:return self._rt.submit(value,mock=False)
  except ValueError as e:return {'ok':False,'message':str(e)}
  except Exception:return {'ok':False,'message':'Chưa gửi được. Kiểm tra ảnh và tùy chọn rồi thử lại.'}
 def open_svg_folder(self):
  p=Path(r'D:\affinity-dev\svg-outputs');p.mkdir(parents=True,exist_ok=True)
  try:os.startfile(str(p));return {'ok':True}
  except Exception:return {'ok':False,'message':'Không mở được thư mục SVG.'}
 def open_svg_file(self,path):
  p=Path(str(path or ''))
  if p.suffix.lower()!='.svg' or not p.is_file():return {'ok':False,'message':'Không tìm thấy file SVG.'}
  try:os.startfile(str(p));return {'ok':True}
  except Exception:return {'ok':False,'message':'Không mở được file SVG.'}
 def save_svg_as(self,src_path):
  import webview
  src=Path(str(src_path or ''))
  if src.suffix.lower()!='.svg' or not src.is_file():return {'ok':False,'message':'Không tìm thấy file SVG nguồn.'}
  files=self._rt.window.create_file_dialog(webview.FileDialog.SAVE,save_filename=src.name,file_types=('SVG Vector (*.svg)',))
  if not files:return {'ok':False,'message':'Chưa chọn nơi lưu.'}
  try:
   dst=files[0] if isinstance(files,(list,tuple)) else files
   if not str(dst).lower().endswith('.svg'):dst=str(dst)+'.svg'
   shutil.copy2(src,dst)
   return {'ok':True,'message':f'Đã lưu file SVG tại {Path(dst).name}.','path':str(dst)}
  except Exception:return {'ok':False,'message':'Chưa lưu được file SVG.'}
 def vectorize_file(self,temperature=0.0,max_new_tokens=16384):
  import webview
  files=self._rt.window.create_file_dialog(webview.FileDialog.OPEN,file_types=('Ảnh (*.png;*.jpg;*.jpeg;*.webp;*.bmp)',))
  if not files:return {'ok':False,'message':'Chưa chọn ảnh.'}
  src=Path(files[0]);svg_dir=Path(r'D:\affinity-dev\svg-outputs');svg_dir.mkdir(parents=True,exist_ok=True)
  jid=uuid.uuid4().hex[:10];stem=re.sub(r'[^a-zA-Z0-9_-]+','_',src.stem).strip('_') or 'image'
  out_svg=svg_dir/f'{stem}_{jid}.svg'
  rt=self._rt;a=rt.app
  rt.set_progress(jid,'loading',provider='GPU · unlimited_svg',name=src.name,function='svg',percent=5,note='Đang chuẩn bị Unlimited-SVG…',job_id=jid)
  def run():
   try:
    code,health=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=6)
    if code!=200 or not health.get('ok'):
     if a.mode=='maychu':a.server.start()
     else:raise RuntimeError('Máy khách chưa kết nối được máy chủ.')
    rt.set_progress(jid,'processing',percent=2,note='Đang đọc ảnh 2048×2048 trên GPU…')
    payload=json.dumps({'input_path':str(src),'svg_path':str(out_svg),'temperature':float(temperature),'max_new_tokens':int(max_new_tokens)}).encode('utf-8')
    svg_stop=_watch_svg_progress(rt,jid)
    try:code,res=core.http_json('http://127.0.0.1:7860/unlimited_svg',timeout=900,method='POST',data=payload,headers={'Content-Type':'application/json'})
    finally:svg_stop.set()
    if code!=200 or not res.get('ok'):raise RuntimeError(res.get('error','Lỗi chuyển ảnh sang SVG.'))
    rt.svg_history=([{'id':jid,'name':src.name,'svg_path':str(out_svg),'created':time.time()}]+rt.svg_history)[:20]
    rt.set_progress(jid,'done',percent=100,note=f'Đã tạo {out_svg.name} ({res.get("tokens_generated",0):,} tokens · {round(res.get("elapsed_ms",0)/1000,1)}s)')
    rt.log(f'Unlimited-SVG: đã tạo {out_svg.name} ({res.get("tokens_generated",0)} tokens, {res.get("elapsed_ms",0)} ms)')
   except Exception as e:
    rt.log(f'Lỗi Unlimited-SVG: {e}')
    rt.set_progress(jid,'error',percent=0,note=str(e)[:120])
  rt.pool.submit(run)
  return {'ok':True,'id':jid,'message':f'Đang chuyển {src.name} thành SVG…'}


def main():
 if '--enable-autostart' in sys.argv:
  ok,msg=set_autostart(True);print(msg);return
 if '--disable-autostart' in sys.argv:
  ok,msg=set_autostart(False);print(msg);return
 if '--status-autostart' in sys.argv:
  print('enabled' if is_autostart_enabled() else 'disabled');return
 start_hidden=any(arg in sys.argv for arg in ('--tray','--hidden','--minimized','--startup','--background'))
 instance=SingleInstance()
 if not instance.acquire('--quit' in sys.argv, tray_only=start_hidden):return
 try:import webview
 except Exception:fallback('Chưa có thư viện giao diện WebView. Dùng bản exe đầy đủ hoặc môi trường D:\\affinity-dev\\ai-manager-venv.');return
 try:
  runtime=Runtime();runtime.start();api=Api(runtime)
  html=(ASSETS/'index.html').read_text(encoding='utf-8').replace('/*APP_CSS*/',(ASSETS/'app.css').read_text(encoding='utf-8')).replace('/*APP_JS*/',(ASSETS/'app.js').read_text(encoding='utf-8')).replace('INTER_FONT_DATA',base64.b64encode((ASSETS/'InterVariable.woff2').read_bytes()).decode())
  webview.settings['ALLOW_DOWNLOADS']=False;webview.settings['ALLOW_FILE_URLS']=False;webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER']=False;webview.settings['OPEN_DEVTOOLS_IN_DEBUG']=False;webview.settings['REMOTE_DEBUGGING_PORT']=None
  window=webview.create_window('Affinity AI Manager · bản 3.1',html=html,js_api=api,width=1120,height=720,min_size=(960,650),background_color='#f7f8fb',text_select=True,hidden=start_hidden)
  runtime.window=window;runtime.desktop=DesktopIntegration(runtime,instance,ASSETS/'app.ico',start_hidden=start_hidden);instance.callback=runtime.desktop.command;window.events.closing+=runtime.desktop.on_closing;window.events.closed+=runtime.close
  def choose_export_folder():
   # The HTTP handler runs on a worker thread; the native COM dialog needs the UI's STA thread.
   from System import Action
   from webview.platforms.winforms import BrowserView
   view=BrowserView.instances.get(window.uid)
   if not view:raise RuntimeError('Cửa sổ Manager chưa sẵn sàng.')
   result={}
   def show():
    try:result['files']=window.create_file_dialog(webview.FileDialog.FOLDER)
    except Exception as e:result['error']=e
   view.Invoke(Action(show))
   if result.get('error'):raise result['error']
   files=result.get('files')
   return files[0] if files else None
  runtime.app.router.choose_export_folder=choose_export_folder
  def loaded():
   runtime.desktop.setup();runtime.monitor.start();runtime.updater.start();runtime.ext_updater.start()
   if '--queue-focus-test' in sys.argv:
    from queue_focus_test import run_test
    threading.Thread(target=run_test,args=(runtime,api),daemon=True).start()
   elif '--queue-test' in sys.argv:
    from queue_test import run_test
    threading.Thread(target=run_test,args=(runtime,api),daemon=True).start()
   elif '--ui31-test' in sys.argv:
    from ui31_test import run_test
    threading.Thread(target=run_test,args=(runtime,api),daemon=True).start()
   elif '--flicker-test' in sys.argv:
    from flicker_test import run_test
    threading.Thread(target=run_test,args=(runtime,api),daemon=True).start()
   elif runtime.testing:
    from web_test import run_test
    threading.Thread(target=run_test,args=(runtime,api),daemon=True).start()
  window.events.loaded+=loaded
  webview.start(gui='edgechromium',http_server=False,debug=False,private_mode=True,storage_path=str(HERE/'webview_cache'),icon=str(ASSETS/'app.ico'))
  runtime.desktop.dispose();runtime.close();instance.release()
  os._exit(0)
 except Exception as e:
  try:(HERE/'ui3_startup_error.txt').write_text(type(e).__name__,encoding='utf-8')
  except Exception:pass
  fallback('Không bật được giao diện WebView2. Kiểm tra Microsoft Edge WebView2 Runtime và .NET Framework 4.6.2 trở lên. Có thể chạy ROLLBACK_v2.bat trong D:\\affinity-dev\\ai-manager_v2_20261108 để quay lại. Không cần đóng tài liệu Affinity.')
  runtime.desktop.dispose();runtime.close();instance.release()
  os._exit(0)
 except Exception as e:
  (HERE/'main_trace.log').write_text((HERE/'main_trace.log').read_text(encoding='utf-8')+f"Step Exception: {e}\n", encoding='utf-8')
  try:(HERE/'ui3_startup_error.txt').write_text(type(e).__name__,encoding='utf-8')
  except Exception:pass
  fallback('Không bật được giao diện WebView2. Kiểm tra Microsoft Edge WebView2 Runtime và .NET Framework 4.6.2 trở lên. Có thể chạy ROLLBACK_v2.bat trong D:\\affinity-dev\\ai-manager_v2_20261108 để quay lại. Không cần đóng tài liệu Affinity.')

if __name__=='__main__':main()
