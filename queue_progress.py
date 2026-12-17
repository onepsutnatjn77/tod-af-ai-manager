"""One local progress owner for Manager, legacy async and legacy synchronous ImageGen.
Never consumes/ACKs results, never sends generation requests, never forwards prompts/secrets.
"""
import copy,json,re,threading,time,tempfile
from pathlib import Path
import core,progress_owner
ACTIVE=('received','loading','processing','paused','cancelling')
TERMINAL=('done','waiting','error','cancelled')
STAGES={'prepare':'Đang chuẩn bị ảnh','connect':'Đang kết nối Chrome','submit':'Đang gửi yêu cầu','queued':'Đang xếp hàng','waiting_worker':'Đợi extension Chrome','uploading':'Đang tải ảnh lên','generating':'Đang tạo ảnh','download':'Đang nhận ảnh kết quả','recovering':'Đang chờ kết nối lại'}
class ProgressMonitor:
 def __init__(self,rt):self.rt=rt;self.lock=threading.RLock();self.rows={};self.links={};self.stop_event=threading.Event()
 def start(self):
  self.stop_event.clear();self.thread=threading.Thread(target=self.loop,name='unified-progress-owner',daemon=True);self.thread.start()
 def stop(self):
  self.stop_event.set()
  thread=getattr(self,'thread',None)
  if thread and thread is not threading.current_thread():thread.join(timeout=4)
  progress_owner.release()
 def loop(self):
  while not self.stop_event.is_set():
   try:
    code,data=core.http_json('http://127.0.0.1:7860/todbot/progress',timeout=3)
    if code==404:code,data=core.http_json('http://127.0.0.1:7860/todbot/jobs',timeout=3)
    if code==200 and data.get('ok'):
     self.ingest(data.get('jobs',[]))
     if self.rt.desktop and self.rt.desktop.ready.is_set():progress_owner.heartbeat()
    self.scan_sync()
   except Exception:pass
   self.stop_event.wait(.8)
 def ingest(self,jobs):
  now=time.time();seen=set()
  with self.lock:
   for j in jobs:
    bid=str(j.get('id') or '')
    if not bid:continue
    match=re.search(r'_([a-f0-9]{12})\.png$',str(j.get('out','')),re.I)
    manager=j.get('manager_job_id') or (match.group(1) if match else None)
    if manager:self.links[manager]=bid
    ident='helper:'+bid;seen.add(ident)
    status=j.get('status');stage=('cancelling' if j.get('cancel_requested') else 'processing') if status=='active' else ('waiting' if status=='done' else 'error')
    if j.get('code')=='cancelled':stage='cancelled'
    note='Đang dừng nhận · trang Chrome có thể vẫn chạy.' if stage=='cancelling' else STAGES.get(j.get('stage'),'Đang xử lý trong Chrome')
    if stage=='waiting':note='Xong · chờ script nhận ảnh.'
    if stage=='error':note='Kiểm tra Chrome/kết nối. Không tự gửi lại để tránh mất hạn mức.'
    if stage=='cancelled':note='Đã hủy nhận ảnh · không đổi layer nguồn.'
    old=self.rows.get(ident,{})
    row={'id':ident,'helper_id':bid,'manager_id':manager,'stage':stage,'provider':str(j.get('prov_name') or j.get('provider') or 'ImageGen'),'name':str((j.get('meta') or {}).get('node_name') or 'Ảnh từ script cũ'),'seq':j.get('seq'),'started':j.get('created') or now,'percent':j.get('pct') if stage!='processing' or j.get('stage')!='generating' else None,'note':note,'can_cancel':status=='active' and not j.get('cancel_requested'),'legacy':not bool(manager),'updated':old.get('updated',now)}
    if any(old.get(k)!=v for k,v in row.items() if k!='updated'):row['updated']=now
    self.rows[ident]=row
   for ident,row in list(self.rows.items()):
    if ident.startswith('helper:') and ident not in seen:
     # ACKed jobs disappear from helper API. Never ACK jobs merely to hide their UI.
     if row['stage'] not in TERMINAL:row.update(stage='done',percent=100,can_cancel=False,note='Đã rời hàng đợi ImageGen.',updated=now)
     if now-row['updated']>22:self.rows.pop(ident,None)
 def scan_sync(self):
  now=time.time()
  for p in Path(tempfile.gettempdir()).glob('todbot_progress_*.json'):
   try:
    j=json.loads(p.read_text(encoding='utf-8'))
    if now-float(j.get('hb',0))>8:continue
    ident='sync:'+p.stem;stage={'done':'done','error':'error'}.get(j.get('final'),'processing')
    with self.lock:
     old=self.rows.get(ident,{})
     self.rows[ident]={'id':ident,'stage':stage,'provider':str(j.get('provider','ImageGen')),'name':'Ảnh từ script đồng bộ cũ','started':j.get('t0',now),'updated':now if old.get('stage')!=stage else old.get('updated',now),'note':STAGES.get(j.get('stage'),'Tác vụ đồng bộ · không thể hủy an toàn.'),'percent':j.get('pct'),'can_cancel':False,'last_seen':now}
   except Exception:pass
  with self.lock:
   for ident,row in list(self.rows.items()):
    if ident.startswith('sync:') and now-row.get('last_seen',0)>8:self.rows.pop(ident,None)
 def merge(self,manager_rows):
  with self.lock:helpers=copy.deepcopy(self.rows)
  rows=copy.deepcopy(manager_rows);known={x['id']:x for x in rows};now=time.time()
  # Live submit updates have richer helper stage labels. Keep one stable Manager ID.
  for ident,j in helpers.items():
   mid=j.get('manager_id')
   if mid and mid in known:
    row=known[mid];row['helper_id']=j.get('helper_id');row['provider']=j['provider'];row['name']=j['name'];row['can_cancel']=j['can_cancel']
    if row['stage'] in ACTIVE and j['stage'] in ACTIVE:row.update(stage=j['stage'],note=j['note'],percent=j['percent'])
   elif j['stage'] in ACTIVE or now-j['updated']<22:rows.append(j)
  for row in rows:
   row.setdefault('name','Ảnh');row.setdefault('provider','Manager')
   row.setdefault('can_cancel',row['stage'] in ACTIVE and bool(row.get('job_id')) and row['id'] not in self.rt.cancelled)
   if row['id'] in self.rt.cancelled and row['stage'] in ACTIVE:row.update(stage='cancelling',note='Đã hủy nhận · đợi tác vụ đang xử lý dừng xong.',can_cancel=False)
  rows.sort(key=lambda x:(x.get('started',0),x['id']))
  return rows
 def cancel(self,ident):
  # UI action only; never silently cancels unrelated jobs or modifies Affinity documents.
  with self.lock:
   bid=ident[7:] if ident.startswith('helper:') else self.links.get(ident)
   found=self.rows.get('helper:'+bid,{}) if bid else {}
  with self.rt.progress_lock:row=self.rt.progress.get(ident)
  if row:
   if row['stage'] not in ACTIVE:return {'ok':False,'message':'Tác vụ đã kết thúc.'}
   self.rt.cancelled.add(ident)
   self.rt.set_progress(ident,'cancelling',percent=None,can_cancel=False,note='Đã hủy nhận ảnh. Tác vụ GPU/Chrome đang xử lý có thể vẫn chạy.')
  elif not found or found['stage'] not in ACTIVE:return {'ok':False,'message':'Không thể hủy tác vụ này.'}
  if bid:
   code,data=core.http_json('http://127.0.0.1:7860/todbot/cancel?id='+bid,timeout=5)
   if code!=200 or not data.get('ok'):return {'ok':False,'message':'Chưa hủy được ở helper. Tác vụ Chrome có thể vẫn chạy.'}
  return {'ok':True,'message':'Đã hủy nhận ảnh; không hứa dừng trang Chrome hoặc tính toán GPU đang chạy.'}
