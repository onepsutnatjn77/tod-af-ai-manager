"""Windows-only tray, restore signal and non-activating job progress. No socket listener."""
import ctypes,os,threading,time,sys
from pathlib import Path

def progress_position(area,bounds,visible,size):
 left,top,right,bottom=area;bx,by,br,bb=bounds;w,h=size
 x=right-w-20;y=bottom-h-20
 if visible and x<br and x+w>bx and y<bb and y+h>by:y=max(top+20,min(y,bb-h-96))
 return x,y

class SingleInstance:
 def __init__(self):
  self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
  from ctypes import wintypes as w
  k=self.kernel
  k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
  k.CreateEventW.argtypes=[ctypes.c_void_p,w.BOOL,w.BOOL,w.LPCWSTR];k.CreateEventW.restype=w.HANDLE
  k.SetEvent.argtypes=[w.HANDLE];k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.CloseHandle.argtypes=[w.HANDLE]
  self.mutex=None;self.events=[];self.callback=None;self.pending=None;self.stopped=False
 def acquire(self,quit_only=False,tray_only=False):
  k=self.kernel;self.mutex=k.CreateMutexW(None,False,'Local\\AffinityAIManager.Main.v31')
  exists=ctypes.get_last_error()==183
  self.events=[k.CreateEventW(None,False,False,'Local\\AffinityAIManager.Show.v31'),k.CreateEventW(None,False,False,'Local\\AffinityAIManager.Quit.v31')]
  if exists or quit_only:
   if exists and quit_only:k.SetEvent(self.events[1])
   elif exists and not tray_only:k.SetEvent(self.events[0])
   self.release();return False
  def wait():
   while not self.stopped:
    for i,e in enumerate(self.events[:]):
     if k.WaitForSingleObject(e,200)==0:
      if self.callback:self.callback(i)
      else:self.pending=i
  threading.Thread(target=wait,daemon=True,name='local-restore-event').start();return True
 def release(self):
  self.stopped=True
  # Wait loop is daemon. Leave handles until process exit to avoid closing a handle in Wait.

class DesktopIntegration:
 def __init__(self,rt,instance,icon,start_hidden=False):
  self.rt=rt;self.instance=instance;self.icon_path=str(icon);self.ready=threading.Event();self.hidden=bool(start_hidden);self.quitting=False;self.collapsed=False;self.form=None;self.tray=None;self.last=None
 def later(self,fn):
  try:
   from System import Action
   target=self.rt.window.native
   if not target.IsDisposed:target.BeginInvoke(Action(lambda:self.guarded(fn)))
  except Exception:pass
 def guarded(self,fn):
  try:fn()
  except Exception as e:
   self.error=type(e).__name__
   import traceback
   (Path(__import__('core').HERE)/'ui31_native_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
 def setup(self):
  def build():
   from System.Drawing import Icon,Color,Size,Point,Font,FontStyle,Region
   from System.Windows.Forms import NotifyIcon,ContextMenuStrip,ToolStripMenuItem,ToolTipIcon,Form,FormBorderStyle,Label,Button,Timer,Screen,ProgressBar,ProgressBarStyle,FormStartPosition,FlatStyle,Panel,ToolTip
   import clr
   native_dir=(Path(getattr(sys,'_MEIPASS',__import__('core').HERE))/'native')
   clr.AddReference(str(native_dir/'PassiveProgressForm.dll'))
   from AffinityAIManager.Native import PassiveProgressForm
   self.Color=Color;self.Size=Size;self.Point=Point;self.Font=Font;self.FontStyle=FontStyle;self.Region=Region;self.Screen=Screen;self.BarStyle=ProgressBarStyle;self.TipIcon=ToolTipIcon
   self.tray=NotifyIcon();self.tray.Icon=Icon(self.icon_path);self.tray.Text='Affinity AI Manager';menu=ContextMenuStrip()
   item=ToolStripMenuItem('Mở Manager');item.Click+=lambda s,e:self.restore();menu.Items.Add(item)
   self.pause_item=ToolStripMenuItem('Tạm dừng / gỡ model');self.pause_item.Click+=lambda s,e:self.rt.toggle_pause();menu.Items.Add(self.pause_item)
   self.clip_guard=None
   if not self.rt.testing and not any(x.endswith('-test') for x in sys.argv):
    try:
     from clipboard_guard import ClipboardGuard
     self.clip_guard=ClipboardGuard(bool(self.rt.app.cfg.get('clipboard_guard',True)),self.clip_report)
     self.clip_item=ToolStripMenuItem('Tự copy lại khi thiếu Affinity Nodes')
     self.clip_item.Checked=self.clip_guard.enabled
     self.clip_item.Click+=self.toggle_clipboard
     menu.Items.Add(self.clip_item)
     self.clip_guard.start()
     self.clip_report('Đã bật kiểm tra clipboard.' if self.clip_guard.enabled else 'Đã tắt kiểm tra clipboard.')
    except Exception as exc:self.rt.log('Clipboard · '+type(exc).__name__)
   item=ToolStripMenuItem('Thoát hẳn');item.Click+=lambda s,e:self.quit();menu.Items.Add(item)
   from System.Windows.Forms import MouseButtons
   self.tray.ContextMenuStrip=menu;self.tray.MouseDoubleClick+=lambda s,e:self.restore();self.tray.MouseClick+=lambda s,e:(self.restore() if e.Button==MouseButtons.Left else None);self.tray.Visible=True
   f=PassiveProgressForm();f.Text='Tiến độ · Affinity AI Manager';f.FormBorderStyle=getattr(FormBorderStyle,"None");f.ShowInTaskbar=False;f.TopMost=True;f.BackColor=Color.White;f.Size=Size(392,138);f.StartPosition=FormStartPosition.Manual
   self.form=f;self.hwnd=f.Handle.ToInt64();u=ctypes.windll.user32
   # Explicitly prevent activation, even on first Show; do not use pywebview.on_top.
   u.GetWindowLongW.restype=ctypes.c_long;u.SetWindowLongW(self.hwnd,-20,u.GetWindowLongW(self.hwnd,-20)|0x08000000|0x80)
   def label(text,x,y,w,h,size=10,color='#30283f',bold=False):
    n=Label();n.Text=text;n.Location=Point(x,y);n.Size=Size(w,h);n.Font=Font('Segoe UI',size,FontStyle.Bold if bold else FontStyle.Regular);n.ForeColor=ColorTranslator(color);f.Controls.Add(n);return n
   def ColorTranslator(s):return Color.FromArgb(int(s[1:3],16),int(s[3:5],16),int(s[5:7],16))
   self.Label=Label;self.Button=Button;self.Panel=Panel;self.ProgressBar=ProgressBar;self.FlatStyle=FlatStyle;self.colors=ColorTranslator
   self.rows={};self.tips=ToolTip();self.tips.AutoPopDelay=12000
   self.heading=label('Hàng đợi AI',16,12,360,25,10,bold=True)
   self.stat=label('Affinity vẫn dùng được · không tự gửi lại tác vụ.',16,245,410,23,8,'#766b87')
   self.list_panel=Panel();self.list_panel.Location=Point(12,43);self.list_panel.Size=Size(428,190);self.list_panel.AutoScroll=True;f.Controls.Add(self.list_panel)
   self.circle=label('…',0,0,56,56,13,'#6954df',True);from System.Drawing import ContentAlignment
   self.circle.TextAlign=ContentAlignment.MiddleCenter;self.circle.Visible=False;self.circle.Click+=lambda s,e:self.set_collapsed(False)
   self.collapse=Button();self.collapse.Text='−';self.collapse.Size=Size(30,24);self.collapse.Location=Point(412,10);self.collapse.FlatStyle=FlatStyle.Flat;self.collapse.TabStop=False;self.collapse.Click+=lambda s,e:self.set_collapsed(True);f.Controls.Add(self.collapse)
   self.tips.SetToolTip(self.collapse,'Thu gọn tất cả tác vụ thành một vòng tròn. Không hủy xử lý ảnh.')
   f.MouseDoubleClick+=lambda s,e:self.restore();self.heading.DoubleClick+=lambda s,e:self.restore()
   self.timer=Timer();self.timer.Interval=250;self.timer.Tick+=lambda s,e:self.guarded(self.update);self.timer.Start();self.ready.set()
   if self.instance.pending is not None:self.command(self.instance.pending)
  self.later(build)
 def toggle_clipboard(self,s,e):
  enabled=not self.clip_guard.enabled
  self.clip_guard.enabled=enabled
  self.clip_item.Checked=enabled
  def save(_):
   self.rt.app.cfg['clipboard_guard']=enabled
   self.rt.app.save()
  self.rt.app.q.put(('callback',save,None))
  self.clip_report('Đã bật kiểm tra clipboard.' if enabled else 'Đã tắt kiểm tra clipboard.')
 def clip_report(self,message,warn=False):
  self.rt.log('Clipboard · '+message)
  try:
   path=Path(__import__('core').HERE)/'clipboard.log'
   if path.exists() and path.stat().st_size>256000:path.replace(path.with_suffix('.log.1'))
   with path.open('a',encoding='utf8') as f:f.write(time.strftime('%Y-%m-%d %H:%M:%S ')+message+'\n')
  except OSError:pass
  if warn:self.later(lambda:self.tray.ShowBalloonTip(3500,'Affinity AI Manager',message,self.TipIcon.Warning))
 def command(self,number):self.later(self.quit if number else self.restore)
 def on_closing(self):
  if not self.ready.is_set():self.quitting=True;return True
  if self.quitting:return True
  if self.rt.app.cfg.get('close_behavior','tray')=='exit':self.quitting=True;return True
  self.later(self.hide);return False
 def hide(self):
  if self.quitting:return
  self.release_editor();self.rt.window.native.Hide();self.hidden=True
  if not self.rt.app.cfg.get('tray_notified'):
   self.tray.ShowBalloonTip(2500,'Affinity AI Manager','Manager vẫn chạy nền',self.TipIcon.Info)
   self.rt.app.q.put(('callback',lambda _:(self.rt.app.cfg.__setitem__('tray_notified',True),self.rt.app.save()),None))
 def restore(self,editor=False):
  if not self.ready.is_set():self.instance.pending=0;return
  def run():
   from System.Windows.Forms import FormWindowState
   n=self.rt.window.native;n.Show();n.WindowState=FormWindowState.Normal;n.Activate();self.hidden=False
   if editor:self.focus_editor()
  self.later(run)
 def release_editor(self):
  self.editor_pin_until=0
  try:
   hwnd=self.rt.window.native.Handle.ToInt64();ctypes.windll.user32.SetWindowPos(hwnd,-2,0,0,0,0,0x1|0x2|0x10)
  except Exception:pass
 def focus_editor(self):
  # Only editor intake raises the main window. Never join foreign input queues or
  # synthesize keys. If Windows refuses keyboard ownership, still SHOW the editor,
  # explain that one click is needed, and auto-release temporary topmost attention.
  hwnd=self.rt.window.native.Handle.ToInt64();u=ctypes.windll.user32
  from ctypes import wintypes as w
  u.GetForegroundWindow.restype=w.HWND;u.SetForegroundWindow.argtypes=[w.HWND];u.BringWindowToTop.argtypes=[w.HWND];u.ShowWindow.argtypes=[w.HWND,ctypes.c_int];u.IsIconic.argtypes=[w.HWND]
  u.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
  u.ShowWindow(hwnd,9 if u.IsIconic(hwnd) else 5)
  u.SetWindowPos(hwnd,-1,0,0,0,0,0x1|0x2|0x40|0x10)
  u.BringWindowToTop(hwnd);u.SetForegroundWindow(hwnd)
  self.last_editor_foreground=(u.GetForegroundWindow()==hwnd)
  self.editor_pin_until=time.monotonic()+10 if not self.last_editor_foreground else 0
  if self.last_editor_foreground:self.release_editor()
  self.editor_visible_raised=bool(u.IsWindowVisible(hwnd));done=threading.Event();self.activation_done=done
  def finish():
   try:
    script="setTimeout(()=>document.querySelector('#ed-prompt')?.focus({preventScroll:true}),120);"
    if not self.last_editor_foreground:script+="toast('Windows đang giữ bàn phím ở Affinity — bấm vào ô mô tả một lần để nhập.',true);"
    self.rt.window.run_js(script+'void(0)')
   except Exception:pass
   finally:done.set()
  threading.Thread(target=finish,daemon=True,name='editor-prompt-focus').start()
 def quit(self):
  self.quitting=True;self.dispose();self.rt.window.destroy()
 def dispose(self):
  if getattr(self,'clip_guard',None):self.clip_guard.stop.set()
  try:
   if self.timer:self.timer.Stop()
   if self.tray:self.tray.Visible=False;self.tray.Dispose()
   if self.form:self.form.Hide();self.form.Dispose()
  except Exception:pass
 def set_collapsed(self,value):
  self.collapsed=bool(value)
  for n in (self.heading,self.stat,self.list_panel,self.collapse):n.Visible=not value
  self.circle.Visible=value;self.update();self.position()
 def make_row(self,ident):
  panel=self.Panel();panel.Size=self.Size(405,94);panel.BackColor=self.Color.White;self.list_panel.Controls.Add(panel)
  def text(x,y,w,h,size,bold=False):
   v=self.Label();v.Location=self.Point(x,y);v.Size=self.Size(w,h);v.Font=self.Font('Segoe UI',size,self.FontStyle.Bold if bold else self.FontStyle.Regular);v.ForeColor=self.colors('#30283f');v.AutoEllipsis=True;panel.Controls.Add(v);return v
  title=text(4,3,327,23,9,True);stage=text(4,27,330,21,8.5);note=text(4,67,390,21,8)
  stage.ForeColor=self.colors('#766b87');note.ForeColor=self.colors('#766b87')
  bar=self.ProgressBar();bar.Location=self.Point(5,54);bar.Size=self.Size(389,6);panel.Controls.Add(bar)
  cancel=self.Button();cancel.Text='Hủy nhận';cancel.Location=self.Point(333,4);cancel.Size=self.Size(65,25);cancel.FlatStyle=self.FlatStyle.Flat;cancel.TabStop=False;cancel.Font=self.Font('Segoe UI',8);cancel.BackColor=self.colors('#faf8ff');cancel.ForeColor=self.colors('#6954df');cancel.FlatAppearance.BorderColor=self.colors('#e7e2ef');panel.Controls.Add(cancel)
  self.tips.SetToolTip(cancel,'Không đặt kết quả vào Affinity. Trang Chrome hoặc tính toán GPU đã bắt đầu có thể vẫn chạy và vẫn tính hạn mức. Không tự gửi lại.')
  def click(s,e):
   cancel.Enabled=False
   def work():
    result=self.rt.cancel_progress(ident)
    if not result.get('ok'):self.rt.log(result.get('message','Chưa hủy được.'))
   threading.Thread(target=work,daemon=True).start()
  cancel.Click+=click
  self.rows[ident]={'panel':panel,'title':title,'stage':stage,'note':note,'bar':bar,'cancel':cancel};return self.rows[ident]
 def position(self):
  # Use the Manager monitor's working area, never cover the taskbar.
  a=self.Screen.FromHandle(self.rt.window.native.Handle).WorkingArea
  b=self.rt.window.native.Bounds
  layout=(a.Left,a.Top,a.Right,a.Bottom,b.Left,b.Top,b.Right,b.Bottom,self.rt.window.native.Visible,self.form.Width,self.form.Height)
  if layout==getattr(self,'layout',None):return
  self.layout=layout;x,y=progress_position(layout[:4],layout[4:8],layout[8],layout[9:]);self.form.Location=self.Point(x,y)
  from System.Drawing.Drawing2D import GraphicsPath
  path=GraphicsPath();w=self.form.Width;h=self.form.Height
  if self.collapsed:path.AddEllipse(0,0,w,h)
  else:
   r=18
   for x,y,angle in [(0,0,180),(w-r,0,270),(w-r,h-r,0),(0,h-r,90)]:path.AddArc(x,y,r,r,float(angle),90.0)
   path.CloseFigure()
  old=self.form.Region;self.form.Region=self.Region(path);path.Dispose()
  if old:old.Dispose()
 def update(self):
  if self.quitting or not self.form:return
  pause='Tiếp tục xử lý' if self.rt.paused else 'Tạm dừng / gỡ model'
  if self.pause_item.Text!=pause:self.pause_item.Text=pause
  if getattr(self,'editor_pin_until',0):
   if ctypes.windll.user32.GetForegroundWindow()==self.rt.window.native.Handle.ToInt64() or time.monotonic()>self.editor_pin_until:self.release_editor()
  p=self.rt.progress_snapshot()
  if not p:
   if self.form.Visible:self.form.Hide()
   return
  self.last=p[-1];ids={j['id'] for j in p}
  for ident in list(self.rows):
   if ident not in ids:self.rows.pop(ident)['panel'].Dispose()
  active=sum(j['stage'] in ('received','loading','processing','paused','cancelling') for j in p)
  title=f'Hàng đợi AI · {active} đang chạy · {len(p)} việc'
  if self.heading.Text!=title:self.heading.Text=title
  if self.circle.Text!=str(active or len(p)):self.circle.Text=str(active or len(p))
  titles={'received':'Đã nhận ảnh từ Affinity','loading':'Đang nạp model','processing':'Đang xử lý','paused':'Đang tạm dừng','cancelling':'Đang hủy nhận','cancelled':'Đã hủy nhận ảnh','waiting':'Xong · chờ nhận ảnh','done':'Đã gửi trả về / đã nhận','error':'Chưa xử lý được'}
  panelh=min(4,len(p))*96
  size=self.Size(56,56) if self.collapsed else self.Size(456,panelh+83)
  if self.form.Size!=size:self.form.Size=size
  if self.list_panel.Height!=panelh:self.list_panel.Height=panelh
  if self.stat.Top!=panelh+49:self.stat.Top=panelh+49
  for i,j in enumerate(p):
   row=self.rows.get(j['id']) or self.make_row(j['id']);y=i*96+self.list_panel.AutoScrollPosition.Y
   if row['panel'].Top!=y:row['panel'].Top=y
   seconds=max(0,int(time.time()-j['started']));pct=j.get('percent')
   heading=f"{j.get('provider','Manager')} · {j.get('name','Ảnh')}"
   if j.get('seq'):heading=f"#{j['seq']} "+heading
   stage=titles.get(j['stage'],'Đang xử lý')+(f' · {pct}% ước tính' if j['stage']=='loading' and pct is not None else '')
   note=f"{seconds//60}:{seconds%60:02d} · {j.get('note') or j.get('size','')}"
   for key,value in [('title',heading),('stage',stage),('note',note)]:
    if row[key].Text!=value:row[key].Text=value
   can=bool(j.get('can_cancel'))
   if row['cancel'].Enabled!=can:row['cancel'].Enabled=can
   # No fake determinate percentage while the provider has not reported one.
   style=self.BarStyle.Marquee if pct is None and j['stage'] in ('processing','cancelling') else self.BarStyle.Continuous
   if row['bar'].Style!=style:row['bar'].Style=style
   if pct is not None:
    value=max(0,min(100,int(pct)))
    if row['bar'].Value!=value:row['bar'].Value=value
   self.tips.SetToolTip(row['note'],j.get('note','')) if getattr(row['note'],'Tag',None)!=j.get('note','') else None
   row['note'].Tag=j.get('note','')
   color=self.colors('#bb3d59' if j['stage']=='error' else '#30283f')
   if row['title'].ForeColor!=color:row['title'].ForeColor=color
  self.position()
  if not self.form.Visible:
   ctypes.windll.user32.ShowWindow(self.hwnd,4)
   self.form.Show();ctypes.windll.user32.SetWindowPos(self.hwnd,-1,self.form.Left,self.form.Top,self.form.Width,self.form.Height,0x10|0x40)
