"""Loopback-only generic job facade. Old backend endpoints stay untouched."""
import base64, concurrent.futures, copy, io, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ENGINE_NAMES={'local':'GPU máy chủ','fal':'fal.ai','extension':'Chrome máy này','generic':'API tùy chọn'}
FAL_PRESETS={'bg':'fal-ai/birefnet/v2','expand':'fal-ai/flux-2-pro/outpaint','erase':'fal-ai/object-removal/mask','upscale':'fal-ai/seedvr/upscale/image'}
FUNCTIONS = {'bg':'Xóa nền','expand':'Mở rộng ảnh','erase':'Xóa vật thể','upscale':'Phóng to ảnh','edit':'AI Sửa ảnh','svg':'Chuyển thành SVG'}
DEFAULT_ROUTES = {
 'bg': {'engine':'local','model':'hr','params':{}},
 'expand': {'engine':'fal','model':'','params':{}},
 'erase': {'engine':'local','model':'lama','params':{'grow':4,'feather':2}},
 'upscale': {'engine':'local','model':'seedvr2','params':{'factor':2,'color_correction':'lab','scale_method':'lanczos','tile_size':512,'denoise':1.0,'seed':0}},
 'edit': {'engine':'extension','model':'chatgpt','params':{}},
 'svg': {'engine':'local','model':'unlimited_svg','params':{'temperature':0.0,'max_new_tokens':16384}},
}
SUPPORTED = {'bg':['local','fal','generic'], 'expand':['fal','generic'], 'erase':['local','fal','generic'], 'upscale':['local','fal','generic'], 'edit':['local','extension','generic'], 'svg':['local']}
from core import HERE

class Router:
 def __init__(self,cfg,save,log=lambda x:None):
  self.cfg=cfg;self.save=save;self.log=log;self.server=None;self.jobs={};self.lock=threading.RLock();self.claims={}
  self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=4)
  self.cfg.setdefault('routes',copy.deepcopy(DEFAULT_ROUTES));self.cfg.setdefault('providers',{})
  for k,v in DEFAULT_ROUTES.items():self.cfg['routes'].setdefault(k,copy.deepcopy(v))
  self.secrets=HERE/'provider_keys.json';self.on_capture=None;self.get_results=lambda:[];self.ack_results=lambda ids:0;self.choose_export_folder=None;self.folder_dialog_lock=threading.Lock()
 def keys(self):
  try:return json.loads(self.secrets.read_text(encoding='utf-8-sig'))
  except Exception:return {}
 def set_key(self,pid,key):
  # Always stays beside app on D:/E:, never returned over options/API/logs.
  keys=self.keys();keys[pid]=key
  tmp=self.secrets.with_suffix('.tmp');tmp.write_text(json.dumps(keys),encoding='utf-8');os.replace(tmp,self.secrets)
  if os.name=='nt':
   import subprocess
   user=os.environ.get('USERNAME','Admin')
   subprocess.run(['icacls',str(self.secrets),'/inheritance:r','/grant:r',f'{user}:(F)','SYSTEM:(F)'],capture_output=True,creationflags=0x08000000)
 def options(self):
  return {'ok':True,'version':6,'functions':[{'id':k,'name':v,'engines':SUPPORTED[k],**self.cfg['routes'].get(k,DEFAULT_ROUTES[k])} for k,v in FUNCTIONS.items()], 'providers':[{ 'id':k,'name':p.get('name',k),'models':p.get('models',[])} for k,p in self.cfg.get('providers',{}).items()], 'extension_providers':self.cfg.get('extension_providers',['chatgpt','mai']), 'extension_models':self.cfg.get('extension_models',{})}
 def request(self,path,q,timeout=300):
  url='http://127.0.0.1:7860'+path+'?'+urllib.parse.urlencode(q)
  try:
   with urllib.request.urlopen(url,timeout=timeout) as r:return json.loads(r.read())
  except urllib.error.HTTPError as e:
   try:j=json.loads(e.read())
   except Exception:j={}
   raise RuntimeError(j.get('error','Dịch vụ AI từ chối yêu cầu. Mở Tổng quan để kiểm tra.')) from None
 def dispatch(self,fn,q):
  if fn not in FUNCTIONS:raise ValueError('Chức năng chưa được hỗ trợ.')
  # test endpoint cannot accidentally spend quota
  if str(q.get('mock','0'))=='1':return {'ok':True,'mock':True,'function':fn,'route':copy.deepcopy(self.cfg['routes'].get(fn,DEFAULT_ROUTES[fn]))}
  route=self.cfg['routes'].get(fn,DEFAULT_ROUTES[fn]);engine=route['engine']
  if engine not in SUPPORTED[fn]:raise ValueError('Cách xử lý này chưa hỗ trợ chức năng đã chọn.')
  p=dict(route.get('params',{}));p.update(q);p.pop('mock',None)
  # Stored model/provider are authoritative. Scripts do not hard-code providers.
  if engine=='local':
   p['model']=route.get('model') or ('hr' if fn=='bg' else 'seedvr2' if fn=='upscale' else 'unlimited_svg' if fn=='svg' else 'lama')
   if fn=='bg':
    if 'in' in p:p['input']=p.pop('in')
    if 'out' in p:p['output']=p.pop('out')
    p['out']='alpha'
    return self.request('/mask_file',p)
   if fn=='edit':
    p['model']=route.get('model') or 'qwen_edit'
    if 'in' in p:p['input']=p.pop('in')
    if 'out' in p:p['output']=p.pop('out')
    ep='/flux3_klein' if p['model'] in ('flux3_klein','flux_klein','flux3') else '/qwen_edit'
    return self.request(ep,p)
   if fn=='svg':
    p['model']=route.get('model') or 'unlimited_svg'
    if 'in' in p:p['input']=p.pop('in')
    if 'out' in p:p['output']=p.pop('out')
    return self.request('/unlimited_svg',p,600)
   if fn=='upscale':
    p['model']=route.get('model') or 'seedvr2'
    if 'in' in p:p['input']=p.pop('in')
    if 'out' in p:p['output']=p.pop('out')
    return self.request('/seedvr2_upscale',p,1800)
   if 'in' in p:p['input']=p.pop('in')
   if 'out' in p:p['output']=p.pop('out')
   return self.request('/inpaint_file',p)
  if engine=='extension':
   provider=route.get('model') or 'chatgpt'
   p['provider']=provider
   if route.get('params',{}).get('model'):p['model']=route['params']['model']
   return self.request('/todbot/submit',p,120)
  if engine=='fal':
   p['task']=fn
   if 'input' in p:p['in']=p.pop('input')
   if 'output' in p:p['out']=p.pop('output')
   p.pop('model',None)
   if not q.get('provider')=='mock':p.pop('provider',None)
   # Existing fal backend owns its verified per-task models and secret. No extra paid call here.
   return self.request('/cloud',p,600)
  return self.generic(fn,p,route)
 def generic(self,fn,q,route):
  pid=route.get('provider');p=self.cfg['providers'].get(pid,{})
  base=p.get('base_url','').rstrip('/');endpoint=p.get('endpoint','')
  if not base.startswith('https://'):raise ValueError('Nhà cung cấp cần địa chỉ HTTPS.')
  # This generic template supports synchronous JSON/data-URL responses. It never executes code.
  image=q.get('in') or q.get('input');out=q.get('out') or q.get('output')
  def data_url(path,w,h,fmt):
   if not path:return ''
   from proxy import png_file_or_raw,_ensure_pil
   _ensure_pil(self.cfg.get('helper_dir'))
   b=png_file_or_raw(path,int(w or 0),int(h or 0),fmt or 'rgba8')
   return 'data:image/png;base64,'+base64.b64encode(b).decode()
  vals={'model':route.get('model',''),'function':fn,'prompt':q.get('prompt',''),'image':data_url(image,q.get('w'),q.get('h'),q.get('fmt')),'mask':data_url(q.get('mask'),q.get('mw'),q.get('mh'),q.get('mfmt'))}
  vals['references']=[data_url(x,0,0,'') for x in str(q.get('refs','')).split('|') if x][:5];vals['parameters']=route.get('params',{})
  if q.get('prompt_file'):vals['prompt']=Path(q['prompt_file']).read_text(encoding='utf-8-sig')
  template=p.get('request',{'model':'{model}','image':'{image}','prompt':'{prompt}'})
  def expand(v):
   if isinstance(v,dict):return {k:expand(x) for k,x in v.items()}
   if isinstance(v,list):return [expand(x) for x in v]
   if isinstance(v,str):
    if v.startswith('{') and v.endswith('}') and v[1:-1] in vals:return vals[v[1:-1]]
    for k,x in vals.items():v=v.replace('{'+k+'}',str(x))
   return v
  headers={'Content-Type':'application/json'};key=self.keys().get(pid,'')
  auth=p.get('auth_header','Authorization');prefix=p.get('auth_prefix','Bearer ')
  if key:headers[auth]=prefix+key
  req=urllib.request.Request(base+'/'+endpoint.lstrip('/'),data=json.dumps(expand(template)).encode(),headers=headers,method='POST')
  # Never surface provider response/errors verbatim: may contain request/key.
  try:
   with urllib.request.urlopen(req,timeout=300) as r:res=json.loads(r.read())
  except Exception:raise RuntimeError('Nhà cung cấp chưa trả ảnh. Kiểm tra URL, khóa và ánh xạ dữ liệu trong API & Nhà cung cấp.') from None
  field=p.get('response_field','data.0.b64_json')
  try:
   for seg in field.split('.'):res=res[int(seg)] if isinstance(res,list) else res[seg]
   if not isinstance(res,str):raise ValueError()
   data=base64.b64decode(res.split('base64,',1)[-1],validate=True)
   if len(data)>200*1024*1024:raise ValueError()
   if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError()
   Path(out).write_bytes(data)
  except Exception:raise RuntimeError('Ánh xạ trả về chưa đúng. Bản mẫu này cần ảnh PNG base64 (không hỗ trợ URL hoặc tác vụ chờ).') from None
  w,h=__import__('struct').unpack('>II',data[16:24])
  return {'ok':True,'output':str(out),'width':w,'height':h}
 # v6.3: atomic per-job claim so that several receivers (old timers, "Nhan anh" runs, other windows) can never place one job twice.
 def is_claimed(self,jid):
  with self.lock:
   c=self.claims.get(jid);return bool(c and time.time()<c['until'])
 def claim(self,jid,owner,ttl=600):
  now=time.time()
  with self.lock:
   alive={j.get('id') for j in self.get_results() if j.get('status') in ('done','error')}
   if jid not in alive:return {'ok':True,'claimed':False,'reason':'gone'}
   c=self.claims.get(jid)
   if c and now<c['until'] and c['owner']!=owner:return {'ok':True,'claimed':False,'reason':'busy'}
   self.claims[jid]={'owner':owner,'until':now+ttl}
   for k in [k for k,v in self.claims.items() if now>v['until']+60]:self.claims.pop(k,None)
   return {'ok':True,'claimed':True}
 def release(self,jid,owner,retry=15):
  with self.lock:
   c=self.claims.get(jid)
   if c and c['owner']==owner:self.claims[jid]={'owner':'-backoff','until':time.time()+max(0.0,min(600.0,retry))}
   return {'ok':True,'released':True}
 def submit(self,fn,q):
  jid=uuid.uuid4().hex[:16]
  with self.lock:self.jobs[jid]={'id':jid,'status':'running','created':time.time()}
  def run():
   try:r=self.dispatch(fn,q);patch={'status':'done','result':r}
   except Exception as e:patch={'status':'error','error':str(e)}
   with self.lock:self.jobs[jid].update(patch)
  self.pool.submit(run);return {'ok':True,'id':jid,'status':'running'}
 def start(self,port=17861):
  router=self
  class H(BaseHTTPRequestHandler):
   def log_message(self,*a):pass # no file paths / prompts / key in access log
   def do_GET(self):
    u=urllib.parse.urlparse(self.path);q={k:v[-1] for k,v in urllib.parse.parse_qs(u.query).items()};p=u.path
    try:
     if p=='/export/choose-folder':
      if self.headers.get('Origin') or self.headers.get('Sec-Fetch-Site') or self.headers.get('X-Affinity-Export')!='1':raise ValueError('Yêu cầu chọn thư mục không hợp lệ.')
      if not router.choose_export_folder:raise RuntimeError('Manager chưa sẵn sàng mở hộp chọn thư mục.')
      if not router.folder_dialog_lock.acquire(blocking=False):raise RuntimeError('Đang có hộp chọn thư mục mở.')
      try:
       folder=router.choose_export_folder()
       r={'ok':True,'folder':str(folder) if folder else None}
      finally:router.folder_dialog_lock.release()
     elif p=='/inbox/capture':
      manifest=Path(q.get('manifest',''))
      if manifest.suffix.lower()!='.json' or not manifest.name.startswith('_aimgr_capture_'):raise ValueError('Tệp gửi ảnh không hợp lệ.')
      capture=json.loads(manifest.read_text(encoding='utf-8-sig'))
      if not Path(capture.get('input','')).is_file():raise ValueError('Không thấy ảnh nguồn.')
      capture['manifest']=str(manifest)
      if router.on_capture:router.on_capture(capture)
      r={'ok':True,'captured':True}
     elif p=='/inbox/jobs':r={'ok':True,'jobs':[j for j in router.get_results() if not router.is_claimed(j.get('id'))]}
     elif p=='/inbox/claim':r=router.claim(q.get('id',''),q.get('owner',''))
     elif p=='/inbox/release':r=router.release(q.get('id',''),q.get('owner',''),float(q.get('retry') or 15))
     elif p=='/inbox/ack':
      ids=(q.get('ids') or '').split('|');r={'ok':True,'acked':router.ack_results(ids)}
      with router.lock:
       for i in ids:router.claims.pop(i,None)
     elif p=='/job/options':r=router.options()
     elif p.startswith('/job/status/'):
      jid=p.rsplit('/',1)[-1]
      with router.lock:r={'ok':True,**router.jobs.get(jid,{'status':'not_found'})}
     elif p.startswith('/job/'):
      fn=p.rsplit('/',1)[-1];async_=q.pop('async','0')=='1'
      r=router.submit(fn,q) if async_ else router.dispatch(fn,q)
     elif p.startswith('/compat/'):
      # Non-job status/control compatibility. Query is forwarded locally only.
      allowed={'health':'/health','load':'/load','unload':'/unload','status':'/cloud/status','todstatus':'/todbot/status','jobs':'/todbot/jobs','ack':'/todbot/ack'}
      dst=allowed.get(p.rsplit('/',1)[-1]);
      if not dst:raise ValueError('Chức năng không hợp lệ.')
      r=router.request(dst,q,30)
     else:raise ValueError('Địa chỉ không hợp lệ.')
    except Exception as e:r={'ok':False,'error':str(e)}
    b=json.dumps(r,ensure_ascii=False).encode();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
  self.server=ThreadingHTTPServer(('127.0.0.1',port),H)
  threading.Thread(target=self.server.serve_forever,daemon=True).start()
 def stop(self):
  if self.server:self.server.shutdown();self.server.server_close()
  self.pool.shutdown(wait=False)
