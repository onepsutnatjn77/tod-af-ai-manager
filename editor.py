"""Own-window editing panel. No editing UI remains in Affinity scripts."""
import copy, io, json, math, os, re, struct, subprocess, sys, time, uuid, zlib
from pathlib import Path
from core import http_json
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from routing import FUNCTIONS,SUPPORTED,ENGINE_NAMES,FAL_PRESETS

class Editor(tk.Toplevel):
 def __init__(self,app,capture=None):
  super().__init__(app);self.app=app;self.capture=copy.deepcopy(capture);self.title('Sửa ảnh · AI Manager');self.geometry('940x700');self.minsize(860,650);self.configure(bg='#f3f5f9');self.refs=[];self.strokes=[];self.photo=None;self.preview_key=None;self.preview_source=None;self.zoom=1;self.origin=(0,0);self.extent=[0,0,0,0];self.current_job=None
  header=tk.Frame(self,bg='#f3f5f9');header.pack(fill='x',padx=18,pady=12)
  tk.Label(header,text='Bạn muốn làm gì với ảnh này?',bg='#f3f5f9',fg='#192638',font=('Segoe UI',17,'bold')).pack(side='left')
  info=tk.Label(header,text='ⓘ',bg='#f3f5f9',fg='#637084');info.pack(side='right')
  from ai_manager import Tooltip
  self.tip=Tooltip(info,'Không xóa ảnh gốc. Riêng Xóa nền: layer gốc được ẩn (vẫn giữ lại) để thấy nền trong suốt. Ảnh kết quả được đặt thành layer mới ngay trên layer nguồn. Vùng chọn được làm mềm; các việc tạo ảnh chạy song song ở nền.',app)
  self.info=tk.Label(self,text=('Ảnh từ Affinity · '+str((capture or {}).get('meta',{}).get('node_name','')) if capture else 'Chưa nhận ảnh. Chạy “Gửi sang AI Manager” trong Affinity.'),bg='#f3f5f9',fg='#637084');self.info.pack(anchor='w',padx=19)
  content=tk.Frame(self,bg='#f3f5f9');content.pack(fill='both',expand=True,padx=18,pady=10);content.columnconfigure(0,weight=3);content.columnconfigure(1,weight=2);content.rowconfigure(0,weight=1)
  left=tk.Frame(content,bg='white',padx=8,pady=8);left.grid(row=0,column=0,sticky='nsew',padx=(0,12))
  self.canvas=tk.Canvas(left,bg='#e6ebf3',highlightthickness=0,width=490,height=400);self.canvas.pack(fill='both',expand=True)
  self.canvas.bind('<Configure>',lambda e:self.preview());self.canvas.bind('<ButtonPress-1>',self.press);self.canvas.bind('<B1-Motion>',self.drag)
  tk.Label(left,text='Mở rộng: kéo khung ra ngoài ảnh. Xóa vật thể: tô lên vùng cần xóa.\nCó vùng chọn: sửa vùng chọn; không chọn: dùng cả ảnh.\nXóa nền giữ và ẩn layer gốc để thấy nền trong suốt.',bg='white',fg='#637084',justify='left',wraplength=470,font=('Segoe UI',9)).pack(anchor='w',pady=8)
  ttk.Button(left,text='Xóa nét tô / đặt lại khung',command=self.reset).pack(anchor='w')
  right=tk.Frame(content,bg='#f3f5f9');right.grid(row=0,column=1,sticky='nsew')
  self.fn=tk.StringVar(value=next((v for k,v in FUNCTIONS.items() if k==(capture or {}).get('function')),FUNCTIONS['edit']))
  self.engine=tk.StringVar();self.model=tk.StringVar();self.param=tk.StringVar(value='{}')
  ttk.Label(right,text='Chức năng').pack(anchor='w');fb=ttk.Combobox(right,textvariable=self.fn,values=list(FUNCTIONS.values()),state='readonly');fb.pack(fill='x',pady=(4,10));fb.bind('<<ComboboxSelected>>',self.route_changed)
  ttk.Label(right,text='Cách xử lý').pack(anchor='w');self.eng=ttk.Combobox(right,textvariable=self.engine,state='readonly');self.eng.pack(fill='x',pady=(4,10));self.eng.bind('<<ComboboxSelected>>',self.engine_changed)
  ttk.Label(right,text='Model / nhà cung cấp').pack(anchor='w');self.mod=ttk.Combobox(right,textvariable=self.model);self.mod.pack(fill='x',pady=(4,10));self.mod.bind('<<ComboboxSelected>>',self.version_changed)
  self.version_frame=tk.Frame(right,bg='#f3f5f9');self.browser_model=tk.StringVar(value=(app.cfg.get('mai_models') or ['MAI-Image-2.6'])[0]);ttk.Label(self.version_frame,text='Phiên bản MAI').pack(anchor='w');ttk.Combobox(self.version_frame,textvariable=self.browser_model,values=app.cfg.get('mai_models',[])).pack(fill='x',pady=3)
  self.custom_model_frame=tk.Frame(right,bg='#f3f5f9');self.generic_model=tk.StringVar();ttk.Label(self.custom_model_frame,text='Model API').pack(anchor='w');self.generic_combo=ttk.Combobox(self.custom_model_frame,textvariable=self.generic_model);self.generic_combo.pack(fill='x',pady=3)
  ttk.Label(right,text='Mô tả muốn sửa').pack(anchor='w');self.prompt=tk.Text(right,height=8,width=28,wrap='word',font=('Segoe UI',11),bd=1,relief='solid');self.prompt.pack(fill='both',expand=True,pady=(4,10))
  self.refs_label=ttk.Label(right,text='Chưa chọn ảnh tham khảo',wraplength=290);self.refs_label.pack(anchor='w')
  ttk.Button(right,text='Thêm ảnh tham khảo…',command=self.add_refs).pack(anchor='w',pady=6)
  self.factor=tk.DoubleVar(value=2);self.factor_frame=tk.Frame(right,bg='#f3f5f9');ttk.Label(self.factor_frame,text='Phóng lớn (lần)').pack(side='left');ttk.Scale(self.factor_frame,from_=1,to=4,variable=self.factor).pack(side='left',fill='x',expand=True)
  self.advanced=tk.Frame(right,bg='#f3f5f9');self.params_entry=ttk.Entry(self.advanced,textvariable=self.param);self.params_entry.pack(fill='x',pady=4)
  ttk.Button(right,text='Tùy chọn nâng cao ▸',command=lambda:self.advanced.pack_forget() if self.advanced.winfo_manager() else self.advanced.pack(fill='x')).pack(anchor='w')
  self.more_tips=[]
  for widget,text in [(self.eng,'Chọn nơi xử lý. GPU không mất phí API; dịch vụ trực tuyến có thể tính phí. Chrome chỉ dùng tài khoản trên máy này.'),(self.mod,'Chỉ chọn nhà cung cấp đã có adapter thật trong extension. Model mặc định được lấy từ tab API & Nhà cung cấp.'),(self.prompt,'Mô tả rõ điều muốn sửa và phần cần giữ nguyên. Prompt và ảnh tham khảo chỉ được gửi khi bấm Gửi.'),(self.params_entry,'Tùy chọn chuyên sâu, định dạng JSON. Để nguyên nếu không chắc; giá trị mặc định được quản lý ở tab API & Nhà cung cấp.')]:self.more_tips.append(Tooltip(widget,text,app))
  self.selection_on=tk.BooleanVar(value=bool((capture or {}).get('mask')));ttk.Checkbutton(right,text='Dùng vùng chọn mềm từ Affinity',variable=self.selection_on).pack(anchor='w',pady=7)
  self.pbar=ttk.Progressbar(self,maximum=100);self.pbar.pack(fill='x',padx=18)
  bottom=tk.Frame(self,bg='#f3f5f9');bottom.pack(fill='x',padx=18,pady=12)
  self.status=tk.Label(bottom,text='Sẵn sàng chỉnh thông số' if capture else 'Đang chờ ảnh từ Affinity',bg='#f3f5f9',fg='#637084',wraplength=650,justify='left');self.status.pack(side='left')
  self.send=ttk.Button(bottom,text='Gửi',style='Accent.TButton',command=self.submit);self.send.pack(side='right');self.send.configure(state='normal' if capture else 'disabled')
  ttk.Button(bottom,text='Thu gọn tiến độ',command=self.circle).pack(side='right',padx=8)
  content.pack_forget();self.pbar.pack_forget();bottom.pack_forget();bottom.pack(side='bottom',fill='x',padx=18,pady=10);self.pbar.pack(side='bottom',fill='x',padx=18);content.pack(fill='both',expand=True,padx=18,pady=10)
  self.route_changed();self.after(100,self.preview);self.after(100,self.front)
 def front(self):
  # Only raise this app's own window (requested capture workflow); no input injection.
  self.deiconify();self.lift();self.attributes('-topmost',True);self.after(350,lambda:self.attributes('-topmost',False))
 def fn_id(self):return next((k for k,v in FUNCTIONS.items() if v==self.fn.get()),'edit')
 def route_changed(self,event=None):
  fn=self.fn_id();r=self.app.cfg['routes'][fn];self.eng.configure(values=[ENGINE_NAMES[x] for x in SUPPORTED[fn]]);self.engine.set(ENGINE_NAMES[r['engine']]);self.model.set(r.get('provider','') if r['engine']=='generic' else r.get('model',''));self.generic_model.set(r.get('model',''));self.param.set(json.dumps(r.get('params',{}),ensure_ascii=False));self.engine_changed();self.factor_frame.pack_forget();self.factor.set(float(r.get('params',{}).get('factor',2)));self.factor_frame.pack(fill='x',pady=4) if fn=='upscale' else None;self.preview()
 def engine_code(self):return next((k for k,v in ENGINE_NAMES.items() if v==self.engine.get()),self.engine.get())
 def engine_changed(self,event=None):
  e=self.engine_code();fn=self.fn_id()
  if e=='local':models=['hr','matting'] if fn=='bg' else ['qwen_edit','flux3_klein'] if fn=='edit' else ['unlimited_svg'] if fn=='svg' else ['lama']
  elif e=='extension':models=self.app.cfg.get('extension_providers',['chatgpt','mai'])
  elif e=='generic':models=list(self.app.cfg.get('providers',{}))
  else:models=[FAL_PRESETS.get(fn,'Mặc định fal.ai (đã cấu hình)')]
  self.mod.configure(values=models)
  if self.model.get() not in models:self.model.set(models[0] if models else '')
  self.version_changed()
 def version_changed(self,event=None):
  self.version_frame.pack_forget()
  self.custom_model_frame.pack_forget()
  if self.engine_code()=='extension' and self.model.get()=='mai':self.version_frame.pack(fill='x',before=self.prompt,pady=3)
  if self.engine_code()=='generic':
   models=self.app.cfg.get('providers',{}).get(self.model.get(),{}).get('models',[]);self.generic_combo.configure(values=models)
   if self.generic_model.get() not in models:self.generic_model.set(models[0] if models else '')
   self.custom_model_frame.pack(fill='x',before=self.prompt,pady=3)
 def add_refs(self):
  files=filedialog.askopenfilenames(parent=self,title='Ảnh tham khảo (tối đa 5)',filetypes=[('Ảnh','*.png *.jpg *.jpeg *.webp')]);self.refs=(self.refs+list(files))[:5];self.refs_label.configure(text=f'{len(self.refs)} ảnh tham khảo: '+', '.join(Path(x).name for x in self.refs))
 def preview(self):
  self.canvas.delete('preview')
  if not self.capture:
   self.canvas.create_text(245,170,text='Chọn layer / group trong Affinity\nrồi chạy Gửi sang AI Manager',fill='#637084',justify='center',font=('Segoe UI',13),tags='preview');return
  path=self.capture.get('input')
  if not path or not Path(path).is_file():return
  try:
   cw=self.canvas.winfo_width();ch=self.canvas.winfo_height()
   if cw<100 or ch<100:return
   from PIL import Image,ImageTk
   if self.preview_source is None:self.preview_source=Image.open(path).convert('RGBA');self.iw,self.ih=self.preview_source.size
   key=(cw,ch)
   if self.photo is None or self.preview_key!=key:
    self.zoom=min((cw-90)/self.iw,(ch-90)/self.ih,1);self.zoom=max(.005,self.zoom)
    self.photo=ImageTk.PhotoImage(self.preview_source.resize((max(1,round(self.iw*self.zoom)),max(1,round(self.ih*self.zoom))),Image.Resampling.LANCZOS));self.preview_key=key
   x=(cw-self.photo.width())/2;y=(ch-self.photo.height())/2;self.origin=(x,y)
   self.canvas.create_image(x,y,image=self.photo,anchor='nw',tags='preview')
   l,r,t,b=self.extent
   self.canvas.create_rectangle(x-l*self.zoom,y-t*self.zoom,x+self.photo.width()+r*self.zoom,y+self.photo.height()+b*self.zoom,outline='#315fe8',width=3,dash=(5,3),tags='preview')
   self.canvas.create_text(x+5,y+8,text='ẢNH GỐC',anchor='nw',fill='#315fe8',tags='preview')
   for px,py,radius in self.strokes:self.canvas.create_oval(x+(px-radius)*self.zoom,y+(py-radius)*self.zoom,x+(px+radius)*self.zoom,y+(py+radius)*self.zoom,fill='#ff6f6f',outline='',stipple='gray50',tags='preview')
  except Exception:self.canvas.create_text(240,170,text='Không đọc được ảnh xem trước.',fill='#b33',tags='preview')
 def press(self,e):
  self.drag_start=(e.x,e.y);self.drag_base=list(self.extent);x,y=self.origin;self.drag_edges=(0 if e.x<x+self.photo.width()/2 else 1,2 if e.y<y+self.photo.height()/2 else 3) if self.photo else (0,2);self.drag(e)
 def drag(self,e):
  if not self.capture or not self.photo:return
  x,y=self.origin
  if self.fn_id()=='expand':
   vals=[max(0,round((x-e.x)/self.zoom)),max(0,round((e.x-x-self.photo.width())/self.zoom)),max(0,round((y-e.y)/self.zoom)),max(0,round((e.y-y-self.photo.height())/self.zoom))]
   for side in self.drag_edges:self.extent[side]=vals[side]
  elif self.fn_id()=='erase':
   self.strokes.append((int((e.x-x)/self.zoom),int((e.y-y)/self.zoom),max(2,int(12/self.zoom))))
  self.preview()
 def reset(self):self.extent=[0,0,0,0];self.strokes=[];self.preview()
 def submit(self,mock=False):
  if not self.capture:return
  try:params=json.loads(self.param.get());assert isinstance(params,dict)
  except Exception:messagebox.showerror('Chưa gửi','Tham số cần là JSON hợp lệ.',parent=self);return
  fn=self.fn_id();route={'engine':self.engine_code(),'model':self.model.get(),'params':params}
  if route['engine']=='generic':
   route['provider']=route['model'];p=self.app.cfg['providers'].get(route['provider'],{});route['model']=self.generic_model.get().strip() or (p.get('models') or [''])[0]
  if route['engine']=='extension' and route['model']=='mai':params['model']=self.browser_model.get().strip()
  if fn=='upscale':params['factor']=round(self.factor.get(),1)
  if fn=='expand':params.update(dict(zip(('left','right','top','bottom'),self.extent)))
  capture=copy.deepcopy(self.capture);capture['function']=fn;capture['prompt']=self.prompt.get('1.0','end').strip();capture['refs']=list(self.refs);capture['use_selection']=self.selection_on.get();capture['strokes']=list(self.strokes);capture['route']=route
  jid=uuid.uuid4().hex[:12];self.current_job=jid;self.start_time=time.monotonic();self.send.configure(state='disabled');self.status.configure(text='Đang xử lý… Bạn có thể quay lại làm việc trong Affinity.');self.app.job_results[jid]={'id':jid,'status':'running','capture':capture};self.app.persist_results();self.tick_progress()
  def run():
   try:return process(self.app,capture,jid,mock)
   except Exception as e:return {'id':jid,'status':'error','error':str(e)}
  def finish(result):
   self.app.job_results[jid]=result;self.app.persist_results()
   if not self.winfo_exists():return
   self.send.configure(state='normal');self.pbar['value']=100 if result['status']=='done' else 0
   text='Xong ✓ — ảnh tự về Affinity; nếu chưa thấy, bấm “Nhận ảnh từ Manager”.' if result['status']=='done' else 'Chưa xong: '+result.get('error','Thử lại.')
   self.status.configure(text=text);self.app.log(text)
   # non-modal notification within app, no browser/tab or paid call
   self.app.summary.configure(text=text)
  self.app.worker(run,finish)
 def tick_progress(self):
  if not self.winfo_exists() or not self.current_job:return
  job=self.app.job_results.get(self.current_job,{})
  if job.get('status')=='running':
   self.pbar['value']=min(92,(time.monotonic()-self.start_time)/90*90);self.after(300,self.tick_progress)
 def circle(self):
  c=tk.Toplevel(self.app);c.title('Tiến độ AI');c.geometry('110x130');c.resizable(False,False)
  canvas=tk.Canvas(c,width=100,height=100,bg='#f3f5f9',highlightthickness=0);canvas.pack();canvas.create_oval(10,10,90,90,outline='#315fe8',width=5);num=canvas.create_text(50,50,text='0%',font=('Segoe UI',16,'bold'),fill='#192638')
  def update():
   if not c.winfo_exists():return
   canvas.itemconfigure(num,text=str(round(float(self.pbar['value'])))+'%');c.after(350,update)
  ttk.Button(c,text='Mở lại',command=lambda:(self.deiconify(),self.lift(),c.destroy())).pack();update();self.withdraw()

# ---- colour management (v6.2, 2026-11-10) ---------------------------------------------------
# Affinity's PNG export embeds an ICC profile (sRGB IEC61966-2.1). PIL drops it on save, so the
# returned PNG used to be UNTAGGED and Affinity had to guess its colour space -> dull/shifted
# colours in non-sRGB documents. Every PNG we hand back is now tagged with a profile.
_SRGB_CACHE=[]
def _srgb_icc():
 if _SRGB_CACHE:return _SRGB_CACHE[0]
 data=None
 try:
  f=Path(os.environ.get('WINDIR','C:\\Windows'))/'System32'/'spool'/'drivers'/'color'/'sRGB Color Space Profile.icm'
  if f.is_file():data=f.read_bytes()
 except Exception:data=None
 if not data:
  try:
   from PIL import ImageCms
   data=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
  except Exception:data=None
 _SRGB_CACHE.append(data);return data
def _icc_of(path):
 try:
  from PIL import Image
  with Image.open(path) as i:return i.info.get('icc_profile')
 except Exception:return None
def _icc_name(data):
 if not data:return None
 try:
  from PIL import ImageCms
  return str(ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(data)))).strip()
 except Exception:return 'ICC('+str(len(data))+' bytes)'
def _is_non_rgb(fmt):
 # Script reports docFormatName(): 'RGB 8-bit', 'CMYK 8-bit', 'X\u00e1m 8-bit', 'LAB 16-bit'... Unknown/empty -> treated as RGB (old behaviour).
 s=str(fmt or '').strip().upper()
 return s.startswith(('CMYK','LAB','X','GR'))
def _save_tagged(img,path,icc):
 kw={'compress_level':3}
 if icc:kw['icc_profile']=icc
 img.save(path,'PNG',**kw)

def process(app,c,jid,mock=False):
 """Execute using existing backend, then store output + safe Affinity metadata."""
 from PIL import Image,ImageFilter,ImageChops
 src=c['input'];out=c['output'];fn=c['function'];meta=copy.deepcopy(c['meta']);route=c['route'];p=dict(route.get('params',{}));p.update({'in':src,'out':out})
 pf=Path(out).with_suffix('.prompt.txt');pf.write_text(c.get('prompt',''),encoding='utf-8');p['prompt_file']=str(pf);p['prompt']=c.get('prompt','');p['refs']='|'.join(c.get('refs',[]));p['meta']=json.dumps(meta)
 src_icc=_icc_of(src);im=Image.open(src).convert('RGBA');w,h=im.size;maskpath=c.get('mask') if c.get('use_selection') else None
 # Affinity's saved mask may cover a subrectangle: reconstruct in full source coordinates.
 mask=None
 if maskpath and Path(maskpath).is_file():
  mm=Image.open(maskpath).convert('RGBA').getchannel('A');sel=meta.get('sel') or {};mb=sel.get('mask_box');B=meta['box']
  if mb:
   if isinstance(mb,list):mb=dict(zip(('x','y','width','height'),mb))
   ww=max(1,round(mb['width']/B['width']*w));hh=max(1,round(mb['height']/B['height']*h));mask=Image.new('L',(w,h),0);mask.paste(mm.resize((ww,hh)),(round((mb['x']-B['x'])/B['width']*w),round((mb['y']-B['y'])/B['height']*h)))
  else:mask=mm.resize((w,h))
 if c.get('strokes'):
  from PIL import ImageDraw
  if mask is None:mask=Image.new('L',(w,h),0)
  draw=ImageDraw.Draw(mask)
  for x,y,r in c['strokes']:draw.ellipse((x-r,y-r,x+r,y+r),fill=255)
 if fn=='erase':
  if mask is None:raise ValueError('Hãy chọn vùng trong Affinity hoặc tô vùng cần xóa trên ảnh xem trước.')
  mk=Path(out).with_suffix('.mask.png');mask.save(mk);p['mask']=str(mk)
 svg_path=''
 if fn=='svg':
  try:
   svg_dir=Path(r'D:\affinity-dev\svg-outputs');svg_dir.mkdir(parents=True,exist_ok=True)
  except Exception:svg_dir=Path(out).parent
  stem=re.sub(r'[^a-zA-Z0-9_-]+','_',str(meta.get('node_name') or 'image')).strip('_') or 'image'
  svg_path=str(svg_dir/f'{stem}_{jid}.svg')
 if mock:
  _save_tagged(im,out,src_icc);res={'ok':True,'width':w,'height':h}
  if fn=='svg' and svg_path:
   Path(svg_path).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#6954df"/></svg>',encoding='utf-8')
   res['svg_path']=svg_path
 else:
  # per-job route; never change global defaults for another concurrent job
  import urllib.parse,urllib.request
  base='http://127.0.0.1:7860'
  engine=route['engine']
  if engine=='local':
   p['input']=p.pop('in');p['output']=p.pop('out');p['model']=route.get('model','hr');p['out']='alpha' if fn=='bg' else ''
   if fn=='bg':path='/mask_file'
   elif fn=='edit':path='/flux3_klein' if p['model'] in ('flux3_klein','flux_klein','flux3') else '/qwen_edit'
   elif fn=='svg':path='/unlimited_svg';p['svg_output']=svg_path
   elif fn=='upscale':path='/seedvr2_upscale'
   else:path='/inpaint_file'
  elif engine=='fal':path='/cloud';p['task']=fn
  elif engine=='extension':
   p['provider']=route['model'];p['timeout']=600
   # validated existing backend supports only known providers unless independently upgraded
   path='/todbot/submit'
  elif engine=='generic':
   res=app.router.generic(fn,p,route);path=None
  else:raise ValueError('Cách xử lý chưa hợp lệ.')
  if path:
   code,res=http_json(base+path+'?'+urllib.parse.urlencode(p),timeout=1800 if fn=='upscale' else (900 if fn=='svg' else 600))
   if code!=200 or not res.get('ok'):raise ValueError((res.get('error') if isinstance(res,dict) else None) or 'Dịch vụ AI chưa xử lý được. Kiểm tra model, quyền truy cập hoặc khóa API; xem Tổng quan.')
  if engine=='extension':
   bid=res['id'];deadline=time.monotonic()+650
   while time.monotonic()<deadline:
    time.sleep(2);code,j=http_json(base+'/todbot/jobs',timeout=10);job=next((v for v in j.get('jobs',[]) if v.get('id')==bid),None)
    if job and job.get('status')=='error':raise ValueError('Trang tạo ảnh báo lỗi. Kiểm tra tài khoản trong Chrome; Manager không tự gửi lại để tránh mất hạn mức.')
    if job and job.get('status')=='done':res=job.get('result') or {};http_json(base+'/todbot/ack?ids='+bid,timeout=10);break
   else:raise ValueError('Hết thời gian chờ. Kiểm tra Chrome trước khi gửi lại.')
 out_icc=_icc_of(out);result=Image.open(out).convert('RGBA')
 if fn=='bg' and route['engine'] in ('local','fal'):
  alpha=result.getchannel('A');result=im.copy();result.putalpha(ImageChops.multiply(im.getchannel('A'),alpha.resize(im.size)))
 if fn=='erase' and res.get('x') is not None:
  patch=result;full=im.copy();full.putalpha(Image.new('L',im.size,0));full.paste(patch,(int(res['x']),int(res['y'])));result=full  # keep original RGB under alpha=0 (no dark fringes)
 elif fn!='expand' and mask is not None:
  mask=mask.resize(result.size).filter(ImageFilter.GaussianBlur(max(2,max(result.size)*.003)))
  if fn=='bg':result.putalpha(Image.composite(result.getchannel('A'),im.getchannel('A').resize(result.size),mask))
  else:result.putalpha(ImageChops.multiply(result.getchannel('A'),mask))
 # v6.2: single final save, always ICC-tagged. bg/erase pixels come from the source export -> its profile; AI outputs keep their own profile when they have one.
 icc=(src_icc or out_icc or _srgb_icc()) if fn in ('bg','erase') else (out_icc or src_icc or _srgb_icc())
 mask_mode=bool(fn=='bg' and route['engine'] in ('local','fal') and _is_non_rgb(meta.get('doc_format')))
 color_out=''
 if mask_mode:
  # CMYK/Grey/LAB documents: do NOT recolour the layer. Return only an alpha mask (white + alpha) that the script adds as a mask to the
  # ORIGINAL layer -> original CMYK pixels stay bit-identical. A colour copy (_color.png) is kept as fallback.
  color_out=str(Path(out).with_name(Path(out).stem+'_color.png'));_save_tagged(result,color_out,icc)
  mk=Image.new('RGBA',result.size,(255,255,255,255));mk.putalpha(result.getchannel('A'));_save_tagged(mk,out,icc)
 else:_save_tagged(result,out,icc)
 meta['color']={'doc_profile':meta.get('doc_profile'),'doc_format':meta.get('doc_format'),'src_icc':_icc_name(src_icc),'out_icc':_icc_name(icc),'tagged':bool(icc)}
 if fn=='expand':
  B=meta['box'];l=int(p.get('left',0));r=int(p.get('right',0));t=int(p.get('top',0));b=int(p.get('bottom',0));meta['box']={'x':B['x']-l*B['width']/w,'y':B['y']-t*B['height']/h,'width':B['width']*(w+l+r)/w,'height':B['height']*(h+t+b)/h}
 # Full source box, RGBA soft selection. Keep original; hide ONLY background-removal source so transparency is visible.
 meta['sel']=None;meta['hide']=(fn=='bg' and not mask_mode);meta['as_mask']=bool(mask_mode);meta['place']='fit' if fn=='svg' else 'stretch';meta['prompt_short']=FUNCTIONS[fn]
 if fn=='svg':
  meta['svg_path']=res.get('svg_path') or svg_path
 return {'id':jid,'status':'done','meta':meta,'out':out,'out_exists':True,'out_color':color_out,'svg_path':meta.get('svg_path',''),'provider':'Manager','seq':len(app.job_results),'created':time.time()}
