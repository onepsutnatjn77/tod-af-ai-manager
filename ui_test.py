"""Programmatic test of this app only: no mouse/keyboard, no real provider jobs."""
import ctypes, json, struct, time, zlib
from pathlib import Path
from ctypes import wintypes as W

SHOT=Path(r'C:\Users\Admin\affinity-dev\ui2_shots')

def screenshot(widget,path):
 widget.update_idletasks()
 u=ctypes.windll.user32;g=ctypes.windll.gdi32
 u.GetAncestor.argtypes=[W.HWND,W.UINT];u.GetAncestor.restype=W.HWND
 u.GetWindowRect.argtypes=[W.HWND,ctypes.POINTER(W.RECT)]
 u.GetWindowDC.argtypes=[W.HWND];u.GetWindowDC.restype=W.HDC
 u.PrintWindow.argtypes=[W.HWND,W.HDC,W.UINT]
 g.CreateCompatibleDC.argtypes=[W.HDC];g.CreateCompatibleDC.restype=W.HDC
 g.CreateCompatibleBitmap.argtypes=[W.HDC,ctypes.c_int,ctypes.c_int];g.CreateCompatibleBitmap.restype=W.HBITMAP
 g.SelectObject.argtypes=[W.HDC,W.HGDIOBJ];g.SelectObject.restype=W.HGDIOBJ
 g.DeleteObject.argtypes=[W.HGDIOBJ];g.DeleteDC.argtypes=[W.HDC];u.ReleaseDC.argtypes=[W.HWND,W.HDC]
 hwnd=u.GetAncestor(widget.winfo_id(),2);rect=W.RECT();u.GetWindowRect(hwnd,ctypes.byref(rect));w=rect.right-rect.left;h=rect.bottom-rect.top
 if w<1 or h<1:raise RuntimeError('Window has no dimensions')
 dc=u.GetWindowDC(hwnd);mem=g.CreateCompatibleDC(dc);bitmap=g.CreateCompatibleBitmap(dc,w,h);old=g.SelectObject(mem,bitmap)
 class BI(ctypes.Structure):_fields_=[('size',W.DWORD),('w',W.LONG),('h',W.LONG),('planes',W.WORD),('bits',W.WORD),('compression',W.DWORD),('image_size',W.DWORD),('x',W.LONG),('y',W.LONG),('colors',W.DWORD),('important',W.DWORD)]
 bi=BI();bi.size=ctypes.sizeof(BI);bi.w=w;bi.h=-h;bi.planes=1;bi.bits=32;buf=ctypes.create_string_buffer(w*h*4)
 g.GetDIBits.argtypes=[W.HDC,W.HBITMAP,W.UINT,W.UINT,ctypes.c_void_p,ctypes.c_void_p,W.UINT]
 try:
  ok=u.PrintWindow(hwnd,mem,2)
  if not ok:ok=u.PrintWindow(hwnd,mem,0)
  n=g.GetDIBits(mem,bitmap,0,h,buf,ctypes.byref(bi),0)
  if not n:raise RuntimeError('PrintWindow/GetDIBits failed')
  # captured only Manager window; never full desktop
  b=buf.raw;rows=[]
  for y in range(h):
   row=b[y*w*4:(y+1)*w*4];rgb=bytearray(w*3);rgb[0::3]=row[2::4];rgb[1::3]=row[1::4];rgb[2::3]=row[0::4];rows.append(b'\0'+rgb)
  def chunk(tag,payload):return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload)&0xffffffff)
  png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows),4))+chunk(b'IEND',b'')
  Path(path).write_bytes(png);return {'width':w,'height':h,'printwindow':bool(ok),'bytes':len(png)}
 finally:g.SelectObject(mem,old);g.DeleteObject(bitmap);g.DeleteDC(mem);u.ReleaseDC(hwnd,dc)

def run_test(app):
 SHOT.mkdir(parents=True,exist_ok=True);results={'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Bangkok'),'screenshots':{},'heartbeats_start':app.ui_heartbeats,'paid_calls':0}
 def shot(name,widget=None):
  try:results['screenshots'][name]=screenshot(widget or app,SHOT/name)
  except Exception as e:results['screenshots'][name]={'error':str(e)}
 def dump():
  results['heartbeats_end']=app.ui_heartbeats;(SHOT/'test_report.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
 def test_model():
  app.nb.select(app.tabs['Model']);app.toggle_model('hr');app.after(180,lambda:shot('07_model_loading.png'));app.after(1000,wait_model)
 deadline=time.monotonic()+240
 def wait_model():
  if 'hr' in app.ops and time.monotonic()<deadline:app.after(500,wait_model);return
  if 'hr' not in (app.health.get('models_loaded') or []) and time.monotonic()<deadline:app.poll();app.after(700,wait_model);return
  results['model_loaded']='hr' in (app.health.get('models_loaded') or []);results['measured_load_seconds']=app.cfg['load_timings'].get('hr');shot('08_model_ready.png');idle_probe()
 def idle_probe():
  results['idle_saved_minutes']=app.cfg.get('idle_unload_min',10);app.cfg['idle_unload_min']=0;app.maybe_idle();results['idle_disabled_does_not_unload']='idle' not in app.ops
  app.cfg['idle_unload_min']=.05;results['idle_test_threshold_seconds']=3;app.after(500,idle_wait)
 idle_deadline=time.monotonic()+270
 def idle_wait():
  if 'hr' in (app.health.get('models_loaded') or []) and time.monotonic()<idle_deadline:app.after(500,idle_wait);return
  results['idle_auto_unloaded']='hr' not in (app.health.get('models_loaded') or []);app.cfg['idle_unload_min']=results['idle_saved_minutes'];app.save();unload_check()
 def unload_check():
  if 'hr' in app.ops:app.after(500,unload_check);return
  app.poll();app.after(1200,finish_model)
 def finish_model():
  results['model_unloaded']='hr' not in (app.health.get('models_loaded') or []);tabs=list(app.tabs)
  def next_tab(i):
   if i>=len(tabs):return tooltip()
   app.nb.select(app.tabs[tabs[i]]);app.after(350,lambda:(shot(f'{i+1:02d}_tab.png'),next_tab(i+1)))
  next_tab(0)
 def tooltip():
  app.nb.select(app.tabs['Tổng quan']);app.tips[1].show();app.after(300,tooltip_shot)
 def tooltip_shot():
  results['tooltip_mapped']=bool(app.tips[1].label and app.tips[1].label.winfo_ismapped());shot('09_tooltip.png');app.tips[1].hide();edit()
 def edit():
  from PIL import Image,ImageDraw
  from editor import Editor
  p=SHOT/'preview_sample.png';im=Image.new('RGBA',(600,420),'#e7eef7');d=ImageDraw.Draw(im);d.rounded_rectangle((210,60,390,360),radius=24,fill='#f5be82',outline='#d3955d',width=4);d.rectangle((245,25,355,70),fill='#263d59');d.rounded_rectangle((230,145,370,275),radius=8,fill='white');d.text((255,190),'AI / DESIGN',fill='#263d59');im.save(p)
  e=Editor(app,{'input':str(p),'output':str(SHOT/'preview_result.png'),'meta':{'box':{'x':0,'y':0,'width':600,'height':420},'node_name':'Ảnh minh họa · không phải tài liệu đang mở'},'function':'edit'});e.prompt.insert('1.0','Giữ nguyên hình dáng sản phẩm. Thay nền bằng màu xanh nhạt, ánh sáng mềm.');
  def editor_ready():
   shot('10_editor.png',e);e.tip.show();results['editor_tooltip_owner_correct']=e.tip.label.master is e;app.after(250,lambda:editor_tip(e))
  app.after(500,editor_ready)
 def editor_tip(e):
  shot('13_editor_tooltip.png',e);e.tip.hide();e.fn.set('Mở rộng ảnh');e.route_changed();e.extent=[60,60,35,35];e.preview();app.after(300,lambda:editor_expand(e))
 def editor_expand(e):
  shot('11_editor_expand.png',e);e.fn.set('Xóa vật thể');e.route_changed();e.strokes=[(100,200,30),(120,220,30),(140,240,30)];e.preview();app.after(300,lambda:editor_brush(e))
 def editor_brush(e):
  shot('12_editor_brush.png',e);e.destroy()
  from core import http_json
  def mocks():
   return {fn:http_json('http://127.0.0.1:17861/job/'+fn+'?mock=1',timeout=3)[1] for fn in ('bg','expand','erase','upscale','edit')}
  app.worker(mocks,done)
 def done(r):
  results['mock_routes']={fn:bool(j.get('ok') and j.get('mock')) for fn,j in r.items()};dump();app.log('Kiểm thử UI2 đã hoàn tất. Ảnh chụp trong ui2_shots.');(SHOT/'DONE').write_text('done')
 # Only model infer resources are exercised; never submits a real image generation job.
 if 'hr' in (app.health.get('models_loaded') or []):results['model_initially_loaded']=True;app.toggle_model('hr');app.after(1800,test_model)
 else:results['model_initially_loaded']=False;test_model()
