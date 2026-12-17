# -*- coding: utf-8 -*-
"""Affinity AI Manager 2 — all I/O in workers; Tk only in main thread."""
import concurrent.futures, copy, ctypes, json, math, os, queue, subprocess, sys, threading, time, traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import core
from core import ServerController,BridgeController,http_json,port_listening,local_ips
from routing import Router,FUNCTIONS,SUPPORTED,DEFAULT_ROUTES,ENGINE_NAMES,FAL_PRESETS

BG='#f3f5f9';WHITE='#ffffff';INK='#192638';MUTED='#637084';BLUE='#315fe8'
COLORS={'ready':'#16855b','busy':'#ae720c','off':'#7b8695','error':'#c43d49'}

class Tooltip:
 def __init__(self,widget,text,app):
  self.widget=widget;self.text=text;self.app=widget.winfo_toplevel();self.label=None;self.timer=None
  widget.bind('<Enter>',self.enter);widget.bind('<Leave>',self.hide);widget.bind('<Button-1>',self.enter)
 def enter(self,event=None):
  self.hide();self.timer=self.widget.after(350,self.show)
 def show(self):
  self.timer=None
  if self.label:return
  self.label=tk.Label(self.app,text=self.text,wraplength=310,justify='left',bg='#192638',fg='white',font=('Segoe UI',10),padx=12,pady=10,bd=0)
  x=self.widget.winfo_rootx()-self.app.winfo_rootx();y=self.widget.winfo_rooty()-self.app.winfo_rooty()+25
  x=min(max(8,x-160),self.app.winfo_width()-335);y=min(y,self.app.winfo_height()-130)
  self.label.place(x=x,y=max(8,y));self.label.lift()
 def hide(self,event=None):
  if self.timer:self.widget.after_cancel(self.timer);self.timer=None
  if self.label:self.label.destroy();self.label=None

class Card(tk.Frame):
 def __init__(self,parent,app,title,desc,info,action=None):
  super().__init__(parent,bg=WHITE,highlightbackground='#e1e6ef',highlightthickness=1,padx=14,pady=11)
  self.app=app;self.key='';self.action=action
  row=tk.Frame(self,bg=WHITE);row.pack(fill='x')
  tk.Label(row,text=title,bg=WHITE,fg=INK,font=('Segoe UI',11,'bold')).pack(side='left')
  icon=tk.Label(row,text='ⓘ',bg=WHITE,fg=MUTED,font=('Segoe UI',12),cursor='question_arrow');icon.pack(side='right')
  self.tip=Tooltip(icon,info,app);app.tips.append(self.tip)
  self.status=tk.Label(self,text='● Đang kiểm tra…',bg=WHITE,fg=MUTED,font=('Segoe UI',10,'bold'),anchor='w');self.status.pack(fill='x',pady=(7,2))
  self.detail=tk.Label(self,text=desc,bg=WHITE,fg=MUTED,font=('Segoe UI',9),wraplength=335,justify='left',anchor='nw');self.detail.pack(fill='x')
  self.bar=ttk.Progressbar(self,mode='determinate',maximum=100);self.bar.pack(fill='x',pady=(8,3));self.bar['value']=0
  self.progress=tk.Label(self,text='',bg=WHITE,fg=MUTED,font=('Segoe UI',9),anchor='w');self.progress.pack(fill='x')
  self.button=ttk.Button(self,text='Bật',command=lambda:self.action() if self.action else None);self.button.pack(anchor='e',pady=(5,0))
 def render(self,state,label,detail='',button=None,value=None,busy=False):
  self.status.configure(text='● '+label,fg=COLORS[state]);self.detail.configure(text=detail)
  if button is not None:self.button.configure(text=button)
  self.button.configure(state='disabled' if busy or not self.action else 'normal')
  self.bar['value']=value if value is not None else (100 if state=='ready' else 0)
  if not busy:self.progress.configure(text='')

class App(tk.Tk):
 def __init__(self):
  super().__init__();self.title('Affinity AI Manager · bản 2');self.geometry('880x700');self.minsize(790,650);self.configure(bg=BG)
  self.cfg=core.load_config();self.cfg.setdefault('load_timings',{});self.cfg.setdefault('routes',copy.deepcopy(DEFAULT_ROUTES))
  for k,v in DEFAULT_ROUTES.items():self.cfg['routes'].setdefault(k,copy.deepcopy(v))
  self.mode=core.detect_mode(self.cfg);self.q=queue.Queue();self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=9)
  self.tips=[];self.cards={};self.ops={};self.errors={};self.health={};self.bridge_h={};self.lan_h={};self.net={};self.ext={};self.closed=False;self.polling=False
  self.server=ServerController(self.cfg,self.log);self.bridge=BridgeController(self.cfg,self.log)
  self.router=Router(self.cfg,self.save,self.log);self.proxy=None;self.pending={};self.job_results={};self.active_capture=None
  self.ui_heartbeats=0;self.poll_started=0;self.ready_loaded_at={};self.idle_epoch=time.monotonic()
  self.results_path=core.HERE/'return_queue.json'
  try:self.job_results=json.loads(self.results_path.read_text(encoding='utf-8-sig'))
  except Exception:pass
  for j in self.job_results.values():
   if j.get('status')=='running':j.update(status='error',error='Manager đã đóng khi đang xử lý. Kiểm tra Chrome trước khi gửi lại.')
  self.router.on_capture=lambda c:self.q.put(('capture',c))
  self.router.get_results=lambda:[v for v in list(self.job_results.values()) if not v.get('collected')]
  self.router.ack_results=self.ack_results
  self.style=ttk.Style(self);self.style.theme_use('clam')
  self.style.configure('.',font=('Segoe UI',10));self.style.configure('TFrame',background=BG)
  self.style.configure('TNotebook',background=BG,borderwidth=0);self.style.configure('TNotebook.Tab',padding=(13,9),background='#e8edf5');self.style.map('TNotebook.Tab',background=[('selected',WHITE)],foreground=[('selected',BLUE)])
  self.style.configure('TLabel',background=BG,foreground=INK);self.style.configure('TCheckbutton',background=BG,foreground=INK);self.style.configure('TEntry',fieldbackground=WHITE,padding=4);self.style.configure('TCombobox',fieldbackground=WHITE,padding=4)
  self.style.configure('TButton',padding=(10,5),background='#eef2fc',foreground=BLUE,borderwidth=0)
  self.style.map('TButton',background=[('active','#dfe7ff'),('disabled','#eceff4')]);self.style.configure('Accent.TButton',background=BLUE,foreground='white')
  self.style.configure('TProgressbar',troughcolor='#e9edf5',background=BLUE,thickness=5)
  self._build();self.after(70,self.drain);self.after(150,self.animate);self.after(250,self.bootstrap)
  self.protocol('WM_DELETE_WINDOW',self.close)
 def save(self):core.save_config(self.cfg)
 def log(self,s):self.q.put(('log',str(s)))
 def worker(self,fn,cb=None):
  def run():
   try:r=fn();self.q.put(('callback',cb,r)) if cb else None
   except Exception as e:self.q.put(('log','Không hoàn tất thao tác. Mở Tổng quan để kiểm tra.'))
  self.pool.submit(run)
 def drain(self):
  if self.closed:return
  for _ in range(80):
   try:item=self.q.get_nowait()
   except queue.Empty:break
   try:
    if item[0]=='log':
     # redact secrets from all UI/file logs
     s=item[1]
     for val in [self.cfg.get('server_token',''),*self.router.keys().values()]:
      if val:s=s.replace(val,'[đã ẩn]')
     self.log_text.insert('end',time.strftime('%H:%M:%S ')+s+'\n');self.log_text.see('end')
    elif item[0]=='callback' and item[1]:item[1](item[2])
    elif item[0]=='capture':self.open_capture(item[1])
   except Exception:pass
  self.after(70,self.drain)
 def info(self,parent,text):
  w=tk.Label(parent,text='ⓘ',bg=BG,fg=MUTED,cursor='question_arrow');tip=Tooltip(w,text,self);self.tips.append(tip);return w
 def _build(self):
  header=tk.Frame(self,bg=BG,padx=20,pady=14);header.pack(fill='x')
  tk.Label(header,text='Affinity AI',bg=BG,fg=INK,font=('Segoe UI',20,'bold')).pack(side='left')
  tk.Label(header,text='MANAGER  /  02',bg=BG,fg=MUTED,font=('Segoe UI',9)).pack(side='left',padx=12,pady=(7,0))
  self.mode_var=tk.StringVar(value='Máy chủ' if self.mode=='maychu' else 'Máy khách')
  box=ttk.Combobox(header,textvariable=self.mode_var,values=['Máy chủ','Máy khách'],state='readonly',width=12);box.pack(side='right');box.bind('<<ComboboxSelected>>',self.change_mode)
  self.info(header,'Máy chủ: dùng card đồ họa của máy này và có thể chia sẻ cho máy khác. Máy khách: dùng card của máy chủ; Chrome tạo ảnh vẫn là Chrome trên máy bạn.').pack(side='right',padx=8)
  self.banner=tk.Frame(self,bg='#e8f3ed',padx=14,pady=10);self.banner.pack(fill='x',padx=20,pady=(0,10))
  self.summary=tk.Label(self.banner,text='Đang kiểm tra các thành phần…',bg='#e8f3ed',fg=INK,font=('Segoe UI',11,'bold'));self.summary.pack(side='left')
  self.queue_button=ttk.Button(self.banner,text='Ảnh đã xong',command=self.show_queue);self.queue_button.pack(side='right',padx=5)
  self.fix_button=ttk.Button(self.banner,text='Kiểm tra',command=self.fix_next);self.fix_button.pack(side='right')
  self.nb=ttk.Notebook(self,height=380);self.nb.pack(fill='both',expand=True,padx=20,pady=(0,8));self.tabs={}
  for name in ['Tổng quan','Model','Mạng LAN','Extension','API & Nhà cung cấp','Cài đặt']:
   tab=ttk.Frame(self.nb,padding=(3,12));self.nb.add(tab,text=name);self.tabs[name]=tab
  self.overview();self.models();self.lan();self.extensions();self.providers();self.settings()
  self.log_toggle=ttk.Button(self,text='▸ Nhật ký hoạt động',command=self.toggle_log);self.log_toggle.pack(anchor='w',padx=20,pady=(0,5))
  self.log_panel=ttk.Frame(self);self.log_text=tk.Text(self.log_panel,height=5,font=('Consolas',9),bg='#182438',fg='#dde5f4',bd=0,padx=8,pady=8);self.log_text.pack(fill='both',expand=True)
  tk.Label(self,text='Ảnh gốc luôn được giữ lại  ·  Không chạy tạo ảnh mất phí khi kiểm tra kết nối',bg=BG,fg=MUTED,font=('Segoe UI',9)).pack(anchor='w',padx=20,pady=(0,9))
 def card(self,tab,key,title,desc,info,action,row,col):
  w=Card(tab,self,title,desc,info,action);w.grid(row=row,column=col,sticky='nsew',padx=4,pady=4);tab.columnconfigure(col,weight=1);self.cards[key]=w;w.key=key;return w
 def overview(self):
  t=self.tabs['Tổng quan']
  self.card(t,'server','Máy chủ AI','Xử lý ảnh bằng card đồ họa.','Tắt thành phần này thì Xóa nền và Xóa vật thể bằng GPU không chạy được. Chỉ bật model khi cần; bật server không đồng nghĩa giữ model trong VRAM.',lambda:self.toggle_component('server'),0,0)
  self.card(t,'bridge','Cầu nối tạo ảnh','Kết nối Manager với Chrome.','Bridge ImageGen (cổng 5683) chuyển việc tới extension Chrome trên chính máy này. Tắt thì ChatGPT/MAI và các trang tạo ảnh không nhận việc.',lambda:self.toggle_component('bridge'),0,1)
  self.card(t,'extension','Extension Chrome','Đợi Chrome phản hồi.','Extension TodBotAgent phải được cài và Chrome phải đang mở. Nếu chưa kết nối: mở Chrome và bật/tải lại extension. Manager không tự đăng nhập tài khoản.',self.go_extension,1,0)
  self.card(t,'fal','Dịch vụ ảnh trực tuyến','fal.ai xử lý ảnh qua mạng.','Chỉ cần khi bạn chọn fal.ai. Có thể mất phí khi gửi ảnh; nút Kiểm tra chỉ kiểm tra cấu hình, không tạo ảnh.',lambda:self.nb.select(self.tabs['API & Nhà cung cấp']),1,1)
 def models(self):
  t=self.tabs['Model']
  for i,(key,title,desc) in enumerate([('hr','BiRefNet HR','Xóa nền thông thường · nét viền rõ'),('matting','BiRefNet Matting','Tóc, lông và chi tiết trong suốt'),('lama','LaMa','Xóa vật thể và lấp phần còn thiếu')]):
   c=self.card(t,key,title,desc,'Bật để sẵn sàng xử lý ảnh; model chiếm bộ nhớ card đồ họa. Khi tắt, lần xử lý tiếp theo tự nạp lại. Thanh tiến trình là ước tính theo lần nạp gần nhất; chỉ báo Sẵn sàng khi server xác nhận.',lambda k=key:self.toggle_model(k),0,i)
   c.detail.configure(wraplength=220);c.progress.configure(wraplength=220)
  self.vram_label=tk.Label(t,text='Bộ nhớ card: đang kiểm tra…',bg=BG,fg=MUTED,anchor='w');self.vram_label.grid(row=1,column=0,columnspan=3,sticky='ew',padx=7,pady=8)
 def lan(self):
  t=self.tabs['Mạng LAN'];self.card(t,'lan','Chia sẻ trong mạng nhà','Địa chỉ và quyền kết nối.','Máy khách cần cùng mạng và mã kết nối. Mạng Riêng tư (Private) phù hợp mạng nhà tin cậy. Manager không đổi loại mạng hoặc mở tường lửa âm thầm.',self.test_lan,0,0).grid_configure(columnspan=2)
  form=tk.Frame(t,bg=BG);form.grid(row=1,column=0,columnspan=2,sticky='ew',padx=10,pady=10)
  self.host=tk.StringVar(value=self.cfg.get('server_host',''));self.token=tk.StringVar(value=self.cfg.get('server_token',''));self.reveal=tk.BooleanVar(value=False)
  for i,(title,var) in enumerate([('Máy chủ / địa chỉ IP',self.host),('Mã kết nối',self.token)]):
   tk.Label(form,text=title,bg=BG,fg=INK).grid(row=i,column=0,sticky='w',pady=7);e=ttk.Entry(form,textvariable=var,width=43,show='•' if i else '');e.grid(row=i,column=1,sticky='ew',padx=12)
   if i:self.token_entry=e
  ttk.Checkbutton(form,text='Hiện mã',variable=self.reveal,command=lambda:self.token_entry.configure(show='' if self.reveal.get() else '•')).grid(row=1,column=2)
  ttk.Button(form,text='Lưu kết nối',command=self.save_lan).grid(row=2,column=1,sticky='w',padx=12,pady=10)
  self.share=tk.BooleanVar(value=self.cfg.get('lan_share',True));ttk.Checkbutton(form,text='Cho phép máy khác dùng GPU',variable=self.share,command=self.save_share).grid(row=3,column=1,sticky='w',padx=12)
  self.network_text=tk.Label(t,text='Mạng Windows: đang kiểm tra…',bg=BG,fg=MUTED,justify='left',anchor='w');self.network_text.grid(row=2,column=0,columnspan=2,sticky='ew',padx=10,pady=10)
 def extensions(self):
  t=self.tabs['Extension'];self.card(t,'bridge2','Bridge ImageGen','Tất cả tác vụ Chrome chạy trên máy này.','Cầu nối chỉ lắng nghe trên máy này. Nếu đã bật mà extension chưa kết nối: mở Chrome, vào trang quản lý extension và bật TodBotAgent.',lambda:self.toggle_component('bridge'),0,0).grid_configure(columnspan=2)
  self.ext_list=tk.Listbox(t,height=7,bg=WHITE,fg=INK,bd=0,highlightthickness=1,highlightbackground='#e1e6ef',font=('Segoe UI',10));self.ext_list.grid(row=1,column=0,columnspan=2,sticky='nsew',padx=4,pady=10)
  buttons=ttk.Frame(t);buttons.grid(row=2,column=0,columnspan=2,sticky='w',padx=4)
  ttk.Button(buttons,text='Đọc lại danh sách',command=self.refresh_ext).pack(side='left',padx=3)
  ttk.Button(buttons,text='Thêm phiên bản MAI…',command=self.add_mai).pack(side='left',padx=3)
  ttk.Button(buttons,text='Thêm model / adapter…',command=self.add_adapter).pack(side='left',padx=3)
  tk.Label(t,text='Nếu extension chưa kết nối: mở Chrome → Tiện ích mở rộng → bật / tải lại TodBotAgent.\nKhông tự mở tab tạo ảnh hoặc dùng hạn mức khi kiểm tra.',bg=BG,fg=MUTED,justify='left').grid(row=3,column=0,columnspan=2,sticky='w',padx=7,pady=12)
 def add_mai(self):
  from tkinter import simpledialog
  label=simpledialog.askstring('Thêm phiên bản MAI','Nhập đúng tên model đang có trong trang MAI.\nVí dụ: MAI-Image-2.6-Flash',parent=self)
  if label and 0<len(label.strip())<=120:
   self.cfg['mai_models']=list(dict.fromkeys(self.cfg.get('mai_models',[])+[label.strip()]));self.save();self.refresh_ext();self.log('Đã thêm tên phiên bản MAI. Không gửi yêu cầu tạo ảnh.')
 def providers(self):
  t=self.tabs['API & Nhà cung cấp']
  tk.Label(t,text='Mỗi việc dùng cách xử lý nào?',bg=BG,fg=INK,font=('Segoe UI',12,'bold')).pack(anchor='w',padx=8)
  self.info(t,'Mặc định do Manager giữ. Đổi model hoặc nhà cung cấp tại đây; script Affinity không cần sửa. Chỉ hiển thị những kết hợp hiện đã hỗ trợ.').pack(anchor='e')
  routes=tk.Frame(t,bg=WHITE,padx=10,pady=6);routes.pack(fill='x',padx=6,pady=5);self.route_vars={}
  for i,(fn,title) in enumerate(FUNCTIONS.items()):
   route=self.cfg['routes'].get(fn,DEFAULT_ROUTES[fn]);tk.Label(routes,text=title,bg=WHITE,fg=INK,width=15,anchor='w').grid(row=i,column=0,pady=6)
   ev=tk.StringVar(value=ENGINE_NAMES.get(route['engine'],route['engine']));mv=tk.StringVar(value=route.get('provider','') if route['engine']=='generic' else route.get('model',''));pv=tk.StringVar(value=json.dumps(route.get('params',{}),ensure_ascii=False))
   engine_combo=ttk.Combobox(routes,textvariable=ev,values=[ENGINE_NAMES[x] for x in SUPPORTED[fn]],state='readonly',width=17);engine_combo.grid(row=i,column=1,padx=5)
   model_combo=ttk.Combobox(routes,textvariable=mv,width=23);model_combo.grid(row=i,column=2,padx=5)
   def options(event=None,k=fn,e=ev,m=mv,c=model_combo,initial=False):
    code=next((a for a,b in ENGINE_NAMES.items() if b==e.get()),e.get());values=(['hr','matting'] if k=='bg' else ['qwen_edit','flux3_klein'] if k=='edit' else ['unlimited_svg'] if k=='svg' else ['seedvr2'] if k=='upscale' else ['lama']) if code=='local' else (self.cfg.get('extension_providers',['chatgpt','mai']) if code=='extension' else (list(self.cfg.get('providers',{})) if code=='generic' else [FAL_PRESETS.get(k,'')]))
    c.configure(values=values)
    if not initial and m.get() not in values:m.set(values[0] if values else '')
   engine_combo.bind('<<ComboboxSelected>>',options);options(initial=True)
   b=ttk.Button(routes,text='Tham số ⓘ',command=lambda k=fn:self.param_dialog(k));b.grid(row=i,column=3,padx=4)
   self.route_vars[fn]=(ev,mv,pv)
  ttk.Button(t,text='Lưu cách xử lý mặc định',style='Accent.TButton',command=self.save_routes).pack(anchor='w',padx=8,pady=6)
  line=ttk.Frame(t);line.pack(fill='x',padx=7,pady=6)
  tk.Label(line,text='Nhà cung cấp',bg=BG,fg=INK,font=('Segoe UI',11,'bold')).pack(side='left')
  ttk.Button(line,text='Thêm…',command=lambda:self.provider_dialog()).pack(side='right',padx=3)
  ttk.Button(line,text='Sửa…',command=self.edit_provider).pack(side='right',padx=3)
  self.provider_list=tk.Listbox(t,height=3,bg=WHITE,bd=0,highlightthickness=1,highlightbackground='#dce2ee');self.provider_list.pack(fill='x',padx=8)
  self.refresh_providers()
  tk.Label(t,text='local = GPU máy chủ  ·  fal = fal.ai  ·  extension = Chrome máy này\nNhà cung cấp khác: mẫu JSON đồng bộ, ảnh PNG base64; không có preset 302.ai chưa kiểm chứng.',bg=BG,fg=MUTED,justify='left').pack(anchor='w',padx=8,pady=6)
 def settings(self):
  t=self.tabs['Cài đặt'];box=tk.Frame(t,bg=WHITE,padx=16,pady=16);box.pack(fill='x',padx=5)
  row=tk.Frame(box,bg=WHITE);row.pack(fill='x');tk.Label(row,text='Tự nhả bộ nhớ khi rảnh',bg=WHITE,fg=INK,font=('Segoe UI',12,'bold')).pack(side='left')
  info=tk.Label(row,text='ⓘ',bg=WHITE,fg=MUTED);info.pack(side='right');self.tips.append(Tooltip(info,'Sau thời gian không xử lý ảnh, Manager gỡ model khỏi VRAM để dành card cho việc khác. Server vẫn bật và tự nạp lại khi có yêu cầu. Tắt tùy chọn nếu muốn model luôn sẵn.',self))
  self.idle_on=tk.BooleanVar(value=float(self.cfg.get('idle_unload_min',10))>0);ttk.Checkbutton(box,text='Bật tự nhả bộ nhớ',variable=self.idle_on,command=self.save_idle).pack(anchor='w',pady=8)
  self.idle=tk.DoubleVar(value=float(self.cfg.get('idle_unload_min') or 10));self.idle_label=tk.Label(box,bg=WHITE,fg=BLUE);self.idle_label.pack(anchor='w')
  self.slider=ttk.Scale(box,from_=1,to=60,variable=self.idle,command=self.update_idle_label);self.slider.pack(fill='x',pady=10);self.slider.bind('<ButtonRelease-1>',lambda e:self.save_idle());self.update_idle_label()
  ttk.Button(box,text='Lưu thời gian',command=self.save_idle).pack(anchor='e')
  self.paths=tk.Label(t,text='Thiết lập nâng cao được giữ trong config.json cạnh ứng dụng.\nBản 1 đã được giữ riêng; xem ROLLBACK.txt nếu muốn quay lại.',bg=BG,fg=MUTED,justify='left',anchor='w');self.paths.pack(fill='x',padx=8,pady=18)
  ttk.Button(t,text='Mở bảng sửa ảnh',command=lambda:self.open_capture(None)).pack(anchor='w',padx=8,pady=5)
 def refresh_providers(self):
  if not hasattr(self,'provider_list'):return
  self.provider_list.delete(0,'end');self.provider_ids=['fal']+list(self.cfg.get('providers',{}))
  for pid in self.provider_ids:self.provider_list.insert('end',('fal.ai · có sẵn (khóa giữ trên D:)' if pid=='fal' else self.cfg['providers'][pid].get('name',pid)))
 def edit_provider(self):
  sel=self.provider_list.curselection()
  if sel:self.provider_dialog(self.provider_ids[sel[0]])
 def provider_dialog(self,pid=None):
  w=tk.Toplevel(self);w.title('Nhà cung cấp ảnh');w.geometry('640x650');w.configure(bg=BG)
  p=copy.deepcopy(self.cfg.get('providers',{}).get(pid,{}));fields={};fal=pid=='fal'
  specs=[('name','Tên hiển thị',p.get('name',pid or '')),('id','Mã nhà cung cấp',pid or ''),('base_url','Địa chỉ gốc HTTPS',p.get('base_url','')),('endpoint','Đường dẫn gửi ảnh',p.get('endpoint','')),('auth_header','Tên header xác thực',p.get('auth_header','Authorization')),('auth_prefix','Tiền tố khóa (vd: Bearer )',p.get('auth_prefix','Bearer ')),('models','Model (cách nhau bằng dấu phẩy)',','.join(p.get('models',[]))),('response_field','Đường dẫn ảnh trả về',p.get('response_field','data.0.b64_json'))]
  form=tk.Frame(w,bg=BG);form.pack(fill='x',padx=15,pady=12)
  for i,(key,title,val) in enumerate(specs):
   tk.Label(form,text=title,bg=BG,fg=INK).grid(row=i,column=0,sticky='w',pady=5);v=tk.StringVar(value=val);e=ttk.Entry(form,textvariable=v,width=38);e.grid(row=i,column=1,padx=10);fields[key]=v
   if fal:e.configure(state='disabled')
  tk.Label(form,text='Khóa API (để trống = giữ nguyên)',bg=BG,fg=INK).grid(row=8,column=0,sticky='w',pady=5);keyvar=tk.StringVar();ke=ttk.Entry(form,textvariable=keyvar,show='•',width=38);ke.grid(row=8,column=1,padx=10)
  show=tk.BooleanVar();ttk.Checkbutton(form,text='Hiện khóa',variable=show,command=lambda:ke.configure(show='' if show.get() else '•')).grid(row=9,column=1,sticky='w',padx=10)
  tk.Label(w,text='Mẫu gửi JSON: {model}, {image}, {mask}, {prompt}, {function}\nChỉ hỗ trợ trả PNG base64 đồng bộ. Không hỗ trợ URL ảnh / hàng đợi tùy hãng.',bg=BG,fg=MUTED,justify='left').pack(anchor='w',padx=15)
  req=tk.Text(w,height=5,font=('Consolas',10));req.pack(fill='x',padx=15,pady=7);req.insert('1.0',json.dumps(p.get('request',{'model':'{model}','image':'{image}','prompt':'{prompt}'}),ensure_ascii=False,indent=2))
  status=tk.Label(w,text='',bg=BG,fg=MUTED,wraplength=590);status.pack(anchor='w',padx=15)
  def save():
   try:
    if fal:
     if keyvar.get() and self.mode!='maychu':raise ValueError('Khóa fal được giữ ở máy chủ GPU. Hãy mở Manager trên máy chủ để đổi khóa.')
     if keyvar.get():
      path=Path(r'D:\affinity-dev\ai-tools\config.json');d=json.loads(path.read_text(encoding='utf-8-sig'));d['fal_key']=keyvar.get();path.write_text(json.dumps(d,indent=2),encoding='utf-8')
    else:
     id_=fields['id'].get().strip()
     if not re_valid_id(id_):raise ValueError('Mã dùng chữ thường, số, dấu gạch ngang; không để trống.')
     pp={k:v.get() for k,v in fields.items() if k not in ('id','models')};pp['models']=[x.strip() for x in fields['models'].get().split(',') if x.strip()];pp['request']=json.loads(req.get('1.0','end'))
     if not pp['base_url'].startswith('https://'):raise ValueError('Địa chỉ cần bắt đầu bằng https://')
     self.cfg.setdefault('providers',{})[id_]=pp
     if keyvar.get():self.router.set_key(id_,keyvar.get())
    self.save();keyvar.set('');self.refresh_providers();status.configure(text='Đã lưu. Khóa không được ghi vào nhật ký.',fg=COLORS['ready'])
   except Exception as e:status.configure(text='Chưa lưu: '+str(e),fg=COLORS['error'])
  def check():
   # Deliberately no provider network request (could charge or leak a key to arbitrary endpoint).
   if fal:self.worker(lambda:http_json('http://127.0.0.1:7860/cloud/status',timeout=5),lambda r:status.configure(text='Cấu hình fal: '+('đã có khóa; chưa gọi tạo ảnh' if r[1].get('has_key') else 'chưa có khóa / server chưa bật')))
   else:status.configure(text='Chỉ kiểm tra mẫu: '+('JSON hợp lệ; chưa gọi API để tránh mất phí.' if valid_json(req.get('1.0','end')) else 'JSON chưa hợp lệ.'))
  row=ttk.Frame(w);row.pack(fill='x',padx=15,pady=10);ttk.Button(row,text='Lưu',command=save).pack(side='right');ttk.Button(row,text='Kiểm tra cấu hình (miễn phí)',command=check).pack(side='left')
  if pid and not fal:
   def remove():
    if messagebox.askyesno('Xóa nhà cung cấp','Chỉ xóa cấu hình nhà cung cấp này?',parent=w):
     self.cfg['providers'].pop(pid,None);self.save();self.refresh_providers();w.destroy()
   ttk.Button(row,text='Xóa',command=remove).pack(side='left',padx=5)
 def param_dialog(self,fn):
  w=tk.Toplevel(self);w.title(FUNCTIONS[fn]+' · tham số');w.geometry('450x300')
  ttk.Label(w,text='Tham số mặc định (JSON)\nVí dụ: {"factor": 2}, {"grow": 8, "feather": 4}',wraplength=420).pack(padx=15,pady=12)
  e=tk.Text(w,height=7);e.pack(fill='both',expand=True,padx=15);e.insert('1.0',self.route_vars[fn][2].get())
  def save():
   try:v=json.loads(e.get('1.0','end'));assert isinstance(v,dict);self.route_vars[fn][2].set(json.dumps(v));w.destroy()
   except Exception:messagebox.showerror('Chưa đúng','Cần một đối tượng JSON hợp lệ.',parent=w)
  ttk.Button(w,text='Dùng tham số',command=save).pack(pady=10)
 def save_routes(self):
  try:
   for fn,(ev,mv,pv) in self.route_vars.items():
    engine=next((k for k,v in ENGINE_NAMES.items() if v==ev.get()),ev.get())
    if engine not in SUPPORTED[fn]:raise ValueError('Cách xử lý chưa hỗ trợ chức năng này.')
    old=self.cfg['routes'].get(fn,{});self.cfg['routes'][fn]={**old,'engine':engine,'model':mv.get(),'params':json.loads(pv.get())}
    if engine=='generic':
     pid=mv.get() if mv.get() in self.cfg.get('providers',{}) else (self.cfg['routes'][fn]['params'].get('provider') or old.get('provider',''))
     if pid not in self.cfg.get('providers',{}):raise ValueError('Chọn nhà cung cấp API đã thêm.')
     self.cfg['routes'][fn]['provider']=pid;self.cfg['routes'][fn]['model']=(self.cfg['providers'][pid].get('models') or [''])[0]
   falpath=Path(r'D:\affinity-dev\ai-tools\config.json')
   if falpath.is_file():
    fc=json.loads(falpath.read_text(encoding='utf-8-sig'));changed=False
    for fn,r in self.cfg['routes'].items():
     if r['engine']=='fal' and r.get('model','').startswith('fal-ai/'):
      fc.setdefault('fal_endpoints',{})[fn]=r['model'];changed=True
    if changed:
     bak=Path(str(falpath)+'.bak_pre_ui2_20261108')
     if not bak.exists():__import__('shutil').copy2(falpath,bak)
     falpath.write_text(json.dumps(fc,indent=2),encoding='utf-8')
   self.save();self.log('Đã lưu cách xử lý mặc định. Script sẽ tự dùng cấu hình mới.')
  except Exception:messagebox.showerror('Chưa lưu','Kiểm tra model và tham số mặc định.')
 def update_idle_label(self,*a):self.idle_label.configure(text=('Tắt tự nhả bộ nhớ' if not self.idle_on.get() else str(round(self.idle.get()))+' phút không dùng'))
 def save_idle(self):
  self.cfg['idle_unload_min']=round(self.idle.get()) if self.idle_on.get() else 0;self.save();self.update_idle_label();self.log('Đã lưu thời gian nhả bộ nhớ.')
 def save_lan(self):
  self.cfg['server_host']=self.host.get().strip();self.cfg['server_token']=self.token.get().strip();self.save();self.test_lan()
 def save_share(self):
  self.cfg['lan_share']=self.share.get();self.save();share=self.share.get();self.worker(lambda:self.server.set_lan_enabled(share))
  self.log('Đã lưu chia sẻ LAN. Khởi động lại server để áp dụng thay đổi.');self.errors['lan']='Cần khởi động lại server để áp dụng chia sẻ LAN.'
 def test_lan(self):
  host=self.host.get().strip();tok=self.token.get().strip()
  def check():
   t=time.monotonic();code,j=http_json((host if host.startswith('http') else 'http://'+host+':7860')+'/lan/info',headers={'X-Token':tok},timeout=5)
   return {'code':code,'ms':round((time.monotonic()-t)*1000),'ok':code==200 and j.get('ok')}
  self.worker(check,lambda x:(setattr(self,'lan_h',x),self.render()))
 def change_mode(self,event=None):
  new='maychu' if self.mode_var.get()=='Máy chủ' else 'maykhach'
  if new==self.mode:return
  if messagebox.askyesno('Đổi chế độ','Lưu chế độ mới và khởi động lại Manager? Không đóng tài liệu Affinity.'):
   self.cfg['mode']=new;self.save();self.log('Đã lưu chế độ. Đóng cửa sổ và mở lại Manager để áp dụng an toàn.')
  else:self.mode_var.set('Máy chủ' if self.mode=='maychu' else 'Máy khách')
 def toggle_log(self):
  if self.log_panel.winfo_ismapped():self.log_panel.pack_forget();self.log_toggle.configure(text='▸ Nhật ký hoạt động')
  else:self.log_panel.pack(fill='x',padx=20,before=self.log_toggle);self.log_toggle.configure(text='▾ Thu gọn nhật ký')
 def go_extension(self):self.nb.select(self.tabs['Extension'])
 def fix_next(self):
  if not self.health.get('ok'):self.toggle_component('server')
  elif self.bridge_h.get('status')!='online':self.toggle_component('bridge')
  else:self.go_extension()
 def begin(self,key,fn,expected=12,record_timing=True):
  if key in self.ops:return
  self.errors.pop(key,None);self.ops[key]={'start':time.monotonic(),'expected':self.cfg['load_timings'].get(key,expected),'label':'Đang bật…'}
  def work():
   try:r=fn();return {'ok':r is not False}
   except Exception:return {'ok':False}
  def done(r):
   op=self.ops.pop(key,None)
   if r['ok'] and op and record_timing:self.cfg['load_timings'][key]=round(time.monotonic()-op['start'],2);self.save()
   elif not r['ok']:self.errors[key]='Chưa bật được. Thử lại; nếu vẫn lỗi hãy xem nhật ký dịch vụ.'
   self.poll();self.render()
  self.worker(work,done);self.render()
 def toggle_model(self,key):
  if key in self.ops:return
  loaded=(self.health.get('seedvr2') or {}).get('loaded') if key=='seedvr2' else (self.health.get('unlimited_svg') or {}).get('loaded') if key=='unlimited_svg' else (self.health.get('flux3_klein') or {}).get('loaded') if key=='flux3_klein' else (self.health.get('qwen_edit') or {}).get('loaded') if key=='qwen_edit' else (self.health.get('bonsai') or {}).get('loaded') if key=='bonsai' else (self.health.get('lama') or {}).get('loaded') if key=='lama' else key in (self.health.get('models_loaded') or [])
  path='/unload' if loaded else '/load'
  def run():
   code,j=http_json('http://127.0.0.1:7860'+path+'?model='+key,timeout=300)
   if code!=200 or not j.get('ok'):return False
   self.ready_loaded_at[key]=time.monotonic() # no premature idle unload immediately after explicit load
   return True
  self.begin(key,run,40 if key in ('hr','matting') else 18 if key=='unlimited_svg' else 12,record_timing=not loaded)
  self.ops[key]['label']='Đang tắt…' if loaded else 'Đang nạp model…'
 def toggle_component(self,key):
  if key in self.ops:return
  if key=='server':
   if self.mode=='maykhach':self.test_lan();return
   if self.health.get('ok'):
    if not messagebox.askyesno('Tắt máy chủ AI','Các máy khác sẽ không xử lý được ảnh bằng GPU cho tới khi bật lại. Tiếp tục?'):return
    self.begin('server',lambda:(self.server.stop(),True)[1],8,record_timing=False);self.ops['server']['label']='Đang tắt…'
   else:self.begin('server',self.server.start,12)
  else:
   # Don't kill pre-existing bridge/Chrome jobs. Restart is explicit, idle-safe only.
   self.begin('bridge',self.bridge.start,8)
 def bootstrap(self):
  try:self.router.start()
  except OSError:self.log('Một Manager khác đã mở cổng nhận ảnh. Đóng bản cũ trước khi gửi từ Affinity.')
  # UI2 owns a new loopback facade; never modifies Affinity Desktop configs on launch.
  self.refresh_ext();self.poll();self.read_network();self.after(2500,self.poll_loop)
  if self.mode=='maykhach':self.worker(self.start_client)
  elif not port_listening(7860):self.begin('server',self.server.start,15)
  if '--ui-test' in sys.argv:self.after(6000,self.test_begin)
 def read_network(self):
  def read():
   try:
    ps="Get-NetConnectionProfile | Select Name,NetworkCategory | ConvertTo-Json -Compress; Get-NetFirewallProfile | Select Name,Enabled | ConvertTo-Json -Compress"
    p=subprocess.run(['powershell.exe','-NoProfile','-Command',ps],capture_output=True,text=True,creationflags=0x08000000,timeout=12)
    return p.stdout.strip()
   except Exception:return 'Không đọc được trạng thái mạng; kiểm tra trong Cài đặt Windows.'
  self.worker(read,lambda r:(setattr(self,'net',{'text':r}),self.render()))
 def poll_loop(self):
  if not self.closed:self.poll();self.after(2500,self.poll_loop)
 def poll(self):
  if self.polling:return
  self.polling=True
  def read():
   with concurrent.futures.ThreadPoolExecutor(max_workers=3) as e:
    h=e.submit(http_json,'http://127.0.0.1:7860/health?smi=1',10)
    b=e.submit(http_json,'http://127.0.0.1:5683/health',3)
    return h.result(),b.result()
  def apply(r):
   self.polling=False;self.health=r[0][1] if r[0][0]==200 else {};self.bridge_h=r[1][1] if r[1][0]==200 else {};self.render()
   if self.mode=='maychu':self.maybe_idle()
  self.worker(read,apply)
 def idle_age(self):
  age=self.health.get('idle_s')
  return float(age) if age is not None else time.monotonic()-max([self.idle_epoch,*self.ready_loaded_at.values()])
 def maybe_idle(self):
  mins=float(self.cfg.get('idle_unload_min') or 0);idle=self.idle_age();loaded=self.health.get('models_loaded') or []
  if not mins or idle is None or self.ops or self.health.get('loading') or (self.health.get('lama') or {}).get('loading') or (self.health.get('unlimited_svg') or {}).get('loading') or (self.health.get('seedvr2') or {}).get('loading'):return
  active=any(j.get('status')=='running' for j in self.job_results.values())
  grace=min([time.monotonic()-v for v in self.ready_loaded_at.values()] or [mins*60+1])
  if not active and idle>=mins*60 and grace>=mins*60 and (loaded or (self.health.get('lama') or {}).get('loaded') or (self.health.get('bonsai') or {}).get('loaded') or (self.health.get('qwen_edit') or {}).get('loaded') or (self.health.get('flux3_klein') or {}).get('loaded') or (self.health.get('unlimited_svg') or {}).get('loaded') or (self.health.get('seedvr2') or {}).get('loaded')):self.begin('idle',lambda:(self.server.unload('all'),True)[1],8,record_timing=False)
 def render(self):
  ok=self.health.get('ok');bridge=self.bridge_h.get('status')=='online';ext=self.bridge_h.get('worker_connected');cloud=self.health.get('cloud') or {}
  for key,state,label,detail,btn in [('server','ready' if ok else 'error','Sẵn sàng ✓' if ok else 'Chưa kết nối','Máy này · GPU · cổng 7860' if self.mode=='maychu' else 'Máy chủ: '+self.cfg.get('server_host','chưa chọn'),'Tắt' if ok and self.mode=='maychu' else ('Bật' if self.mode=='maychu' else 'Kiểm tra kết nối')),('bridge','ready' if bridge else 'off','Sẵn sàng ✓' if bridge else 'Chưa bật','Cầu nối ImageGen · cổng 5683','Kiểm tra' if bridge else 'Bật'),('bridge2','ready' if bridge else 'off','Sẵn sàng ✓' if bridge else 'Chưa bật','Kết nối Chrome trên chính máy này','Kiểm tra' if bridge else 'Bật'),('extension','ready' if ext else 'busy','Đã kết nối ✓' if ext else 'Cần mở Chrome','TodBotAgent đang nhận việc' if ext else 'Mở Chrome và bật extension TodBotAgent.','Xem hướng dẫn'),('fal','ready' if cloud.get('has_key') else 'off','Đã có khóa ✓' if cloud.get('has_key') else 'Chưa thiết lập','Chỉ dùng khi chọn fal.ai · có thể mất phí','Thiết lập')]:
   c=self.cards[key]
   if key.replace('bridge2','bridge') not in self.ops:c.render(state,label,detail,btn)
  idle=self.idle_age();mins=float(self.cfg.get('idle_unload_min') or 0)
  countdown='Tự nhả bộ nhớ: tắt' if not mins else ('Nhả bộ nhớ sau '+str(max(0,round(mins*60-(idle or 0))))+' giây rảnh')
  for key in ('hr','matting','lama','bonsai'):
   loaded=(self.health.get('seedvr2') or {}).get('loaded') if key=='seedvr2' else (self.health.get('flux3_klein') or {}).get('loaded') if key=='flux3_klein' else (self.health.get('qwen_edit') or {}).get('loaded') if key=='qwen_edit' else (self.health.get('bonsai') or {}).get('loaded') if key=='bonsai' else (self.health.get('lama') or {}).get('loaded') if key=='lama' else key in (self.health.get('models_loaded') or [])
   loading=(self.health.get('lama') or {}).get('loading') if key=='lama' else key in (self.health.get('loading') or [])
   if key in self.ops or key not in self.cards:continue
   if loading:
    self.cards[key].render('busy','Server đang nạp…','Đợi server xác nhận sẵn sàng.','Đang nạp',busy=True,value=55)
   elif key in self.errors:self.cards[key].render('error','Chưa bật được',self.errors[key],'Thử lại')
   else:self.cards[key].render('ready' if loaded else 'off','Sẵn sàng ✓' if loaded else 'Chưa nạp · tự bật khi cần',countdown if loaded else 'Không chiếm thêm bộ nhớ card khi chưa nạp.','Tắt' if loaded else 'Bật')
  used=self.health.get('vram_allocated_mb',0);reserved=self.health.get('vram_reserved_mb',0)
  self.queue_button.configure(text='Ảnh đã xong ('+str(sum(1 for j in self.job_results.values() if j.get('status')=='done' and not j.get('collected')))+')')
  self.vram_label.configure(text=f'Bộ nhớ model trên card: {used} MB   ·   Đã giữ: {reserved} MB\n{countdown}')
  own=', '.join(local_ips())
  prof='Mạng Windows: '+self.net.get('text','đang kiểm tra…');self.network_text.configure(text=prof,wraplength=740)
  lan_ok=self.lan_h.get('ok')
  label='Đã kết nối · '+str(self.lan_h.get('ms'))+' ms' if lan_ok else ('Đang chia sẻ' if self.mode=='maychu' and self.share.get() else 'Chưa kiểm tra')
  self.cards['lan'].render('ready' if lan_ok or self.mode=='maychu' and self.share.get() else 'off',label,'Máy chủ · '+own if self.mode=='maychu' else 'Máy chủ đã nhớ: '+self.cfg.get('server_host','chưa chọn'),'Kiểm tra kết nối')
  issues=int(not ok)+int(not bridge)+int(not ext)
  self.summary.configure(text='Mọi thứ sẵn sàng ✓' if not issues else f'Cần xử lý {issues} việc'+(' · đang thực hiện…' if self.ops else ''))
  self.fix_button.configure(text='Xem extension' if ok and bridge else 'Khắc phục',state='disabled' if self.ops else 'normal')
 def animate(self):
  self.ui_heartbeats+=1
  for key,op in list(self.ops.items()):
   aliases=[key,'bridge2'] if key=='bridge' else [key]
   elapsed=time.monotonic()-op['start'];pct=min(92,elapsed/max(1,op['expected'])*90)
   for k in aliases:
    if k in self.cards:
     c=self.cards[k];spinner='◐◓◑◒'[int(elapsed*4)%4];c.render('busy',spinner+' '+op['label'],'Có thể làm việc khác; cửa sổ vẫn phản hồi.',op['label'],value=pct,busy=True)
     c.progress.configure(text=f'Ước tính {int(pct)}% · {round(elapsed)} giây / lần trước ~{round(op["expected"])} giây')
  self.after(120,self.animate)
 def refresh_ext(self):
  def read():
   ext=core.discover_extension_dir(self.cfg)
   return {'path':str(ext),'providers':core.read_ig_providers(ext)} if ext else {'path':'','providers':{}}
  def done(d):
   self.ext=d
   provs=d.get('providers',{})
   self.cfg['extension_providers']=list(provs.keys())
   ext_models=dict(self.cfg.get('extension_models',{}))
   for k,meta in provs.items():
    if isinstance(meta,dict) and meta.get('models'):
     ext_models[k]=meta['models']
   if 'mai' in ext_models:
    self.cfg['mai_models']=ext_models['mai']
   self.cfg['extension_models']=ext_models
   self.save()
   self.ext_list.delete(0,'end')
   for key,meta in provs.items():
    models_str=' / '.join(ext_models.get(key,[]))
    self.ext_list.insert('end',key+'  ·  '+(models_str if models_str else meta.get('start','')))
   if not provs:self.ext_list.insert('end','Chưa tìm thấy extension; xem đường dẫn trong config.json.')
  self.worker(read,done)
 def add_adapter(self):
  messagebox.showinfo('Thêm model / adapter','Model MAI: nhập đúng tên dropdown vào tham số mặc định của AI Sửa ảnh.\nProvider mới cần adapter JavaScript đã kiểm thử, IG_PROVIDERS + manifest đúng URL. Manager không tự bịa adapter.\nCó thể chọn file để lưu vào thư mục chờ, chưa kích hoạt.')
  p=filedialog.askopenfilename(title='Chọn adapter đã có',filetypes=[('JavaScript','*.js')])
  if p:
   dst=core.HERE/'adapters_pending';dst.mkdir(exist_ok=True);(dst/Path(p).name).write_bytes(Path(p).read_bytes());self.log('Đã lưu adapter vào adapters_pending; chưa bật trong Chrome.')
 def close(self):
  if self.closed:return
  self.closed=True
  if self.proxy:self.proxy.stop()
  threading.Thread(target=self.router.stop,daemon=True).start();self.pool.shutdown(wait=False);self.destroy()
 def start_client(self):
  # Reuse existing client proxy and local helper; no backend endpoints changed.
  from proxy import ClientProxy,_ensure_pil
  hdir=Path(self.cfg.get('helper_dir') or r'E:\affinity-dev\todbot-helper')
  if not hdir.is_dir():self.log('Chưa thấy helper trên máy khách. Chép thư mục todbot-helper trước.');return
  hj=hdir/'helper.json';conf={}
  if hj.exists():
   try:conf=json.loads(hj.read_text(encoding='utf-8-sig'))
   except Exception:pass
  conf.update(port=17860,autostart_bridge=True,bridge_dir=self.cfg.get('bridge_dir',str(hdir)))
  if hj.exists() and not Path(str(hj)+'.bak_pre_ui2_20261108').exists():__import__('shutil').copy2(hj,str(hj)+'.bak_pre_ui2_20261108')
  hj.write_text(json.dumps(conf),encoding='utf-8')
  code,j=http_json('http://127.0.0.1:7860/health',timeout=2)
  if j.get('helper')=='todbot-helper':http_json('http://127.0.0.1:7860/shutdown',timeout=2);time.sleep(1)
  if not port_listening(17860):subprocess.Popen(['wscript.exe',str(hdir/'start_helper_silent.vbs')],cwd=str(hdir),creationflags=0x08000000)
  self.cfg['helper_port']=17860
  _ensure_pil(str(hdir))
  if not port_listening(7860):self.proxy=ClientProxy(self.cfg,self.log);self.proxy.start(7860)
 def show_queue(self):
  w=tk.Toplevel(self);w.title('Ảnh từ Manager');w.geometry('650x360')
  ttk.Label(w,text='Ảnh xong sẽ tự đặt khi script còn chạy và tài liệu đúng đang mở.\nNếu chưa thấy: chạy “Nhận ảnh từ Manager” trong Affinity.',wraplength=600).pack(padx=15,pady=12)
  tree=ttk.Treeview(w,columns=('name','status'),show='headings');tree.heading('name',text='Layer / công việc');tree.heading('status',text='Trạng thái');tree.pack(fill='both',expand=True,padx=15,pady=8)
  for j in self.job_results.values():
   if not j.get('collected'):tree.insert('', 'end',values=((j.get('meta') or j.get('capture',{}).get('meta',{})).get('node_name','Ảnh'),{'running':'Đang xử lý','done':'Xong — chờ nhận','error':'Lỗi — xem nhật ký'}.get(j.get('status'),j.get('status'))))
 def persist_results(self):
  temp=self.results_path.with_suffix('.tmp');temp.write_text(json.dumps(self.job_results,ensure_ascii=False),encoding='utf-8');os.replace(temp,self.results_path)
 def ack_results(self,ids):
  n=0
  for id_ in ids:
   if id_ in self.job_results and self.job_results[id_].get('status')=='done':self.job_results[id_]['collected']=True;n+=1
  self.persist_results();return n
 def open_capture(self,capture):
  # supplied below by editor.py
  from editor import Editor
  e=Editor(self,capture)
  if '--ui-test' in sys.argv and capture and capture.get('meta',{}).get('node_name','').startswith('UI2TEST'):
   e.after(300,lambda:e.submit(mock=True))
 def test_begin(self):
  from ui_test import run_test
  run_test(self)

def valid_json(s):
 try:json.loads(s);return True
 except Exception:return False

def re_valid_id(s):return bool(__import__('re').fullmatch('[a-z0-9][a-z0-9_-]{0,48}',s or ''))

if __name__=='__main__':App().mainloop()
