"""Opt-in own-window smoke audit. No Affinity/doc/API jobs or physical input.
Run --ui31-test only after reviewing this fixture. Does not claim SDK auto-placement.
"""
import json,time,threading,ctypes
from pathlib import Path
from web_test import capture

def run_test(rt,api):
 out=Path(r'C:\Users\Admin\affinity-dev\ui31_shots');out.mkdir(parents=True,exist_ok=True)
 ui_only='--ui31-ui-only' in __import__('sys').argv
 report={'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Bangkok'),'paid_calls':0,'existing_affinity_documents_touched':0,'unverified':['real GPU loading stage','Library auto-place (scripts unchanged)','single-instance VBS launch','full-exit process termination','user file dialogs']}
 js=rt.window.evaluate_js
 def wait(f,seconds=15):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    if f():return
   except Exception:pass
   time.sleep(.15)
  raise RuntimeError('Fixture timeout')
 def shot(name):
  report['step']=name;(out/'ui31_results.progress.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');capture(rt.window,out/name)
 def audit(name):
  js("window.__u31={mutations:0,startPoll:ticks};window.__u31main=$('#main').firstElementChild;window.__u31canvas=$('#preview-canvas');window.__u31ob=new MutationObserver(r=>__u31.mutations+=r.length);__u31ob.observe(document.body,{subtree:true,attributes:true,childList:true,characterData:true});void(0)")
  for sec in (0,10,20,30):
   if sec:time.sleep(10)
   shot(f'{name}_{sec:02}.png')
  report[name]=js("__u31ob.disconnect();({mutations:__u31.mutations,polls:ticks-__u31.startPoll,mainNodeStable:$('#main').firstElementChild===__u31main,canvasNodeStable:$('#preview-canvas')===__u31canvas})")
  from PIL import Image,ImageChops
  with Image.open(out/(name+'_00.png')).convert('RGB') as first,Image.open(out/(name+'_30.png')).convert('RGB') as last:report[name]['first_last_pixels_identical']=ImageChops.difference(first,last).getbbox() is None
 try:
  wait(lambda:rt.desktop.ready.is_set());wait(lambda:js('!!S.routes'))
  report['tray_ready']=bool(rt.desktop.tray.Visible)
  for name in ['overview','model','lan','extension','api','settings']:
   js('navigate('+json.dumps(name)+');void(0)');time.sleep(.3);shot('tab_'+name+'.png')
  from PIL import Image,ImageDraw
  sample=out/'preview_fixture.png';im=Image.new('RGB',(700,480),'#e8edf4');d=ImageDraw.Draw(im);d.rounded_rectangle((260,75,440,420),22,fill='#e7c78d');im.save(sample)
  rt.captures['ui31_preview']={'id':'ui31_preview','input':str(sample),'output':str(out/'unused_result.png'),'function':'expand','meta':{'node_name':'Ảnh kiểm thử UI · không gửi API','box':{'x':0,'y':0,'width':700,'height':480}}}
  js("openEditor('ui31_preview');void(0)");wait(lambda:js('!!editorImage?.naturalWidth'));time.sleep(.5)
  report['zoom_cursor_anchor']=js("(()=>{const p=[170,130],a=imagePoint(p);zoomAt(2,p);const b=imagePoint(p);return Math.hypot(a[0]-b[0],a[1]-b[1])})()")
  report['pan_screen_delta']=js("(()=>{const old=[...origin];panPreview(38,-21);return [origin[0]-old[0],origin[1]-old[1]]})()")
  extent=[35,70,20,50]
  js('extent=[35,70,20,50];drawPreview();void(0)');shot('05_editor_expand_zoom.png')
  report['extent_preserved']=js('JSON.stringify(extent)==="[35,70,20,50]"')
  js("$('#ed-fn').value='erase';editorRoute();appendStrokeAt(320,210);appendStrokeAt(340,225);drawPreview();void(0)");shot('06_editor_brush_zoom.png')
  report['brush_image_coordinates']=js("(()=>{const before=JSON.stringify(strokePoints);zoomAt(.8);panPreview(-13,19);return before===JSON.stringify(strokePoints)})()")
  report['separate_brush_strokes']=js("(()=>{strokePoints=[];painting=true;strokeLast=null;appendStrokeAt(50,50);appendStrokeAt(60,60);canvasUp();painting=true;strokeLast=null;appendStrokeAt(600,400);canvasUp();return !strokePoints.some(p=>p[0]>150&&p[0]<500)})()")
  report['canvas_keyboard_focusable']=js("$('#preview-canvas').tabIndex===0")
  js('actualPreview();void(0)');report['zoom_100']=js('scale');js('fitPreview();void(0)')
  rt.prompts.import_text(json.dumps({'favorites':[{'prompt':'Giữ nguyên sản phẩm, ánh sáng mềm và nền tối giản.','name':'Ảnh sản phẩm · ánh sáng mềm','function':'edit'},{'prompt':'Mở rộng không gian xung quanh, giữ phối cảnh tự nhiên.','name':'Mở rộng phối cảnh','function':'expand'}],'history':[{'prompt':'Giữ màu sắc gốc, chỉ làm sạch nền.','function':'bg'}]}))
  js('showPrompts();void(0)');time.sleep(.5);shot('07_prompt_favorites.png');js("changePromptKind('history');void(0)");shot('08_prompt_history.png');js('closePrompts();void(0)')
  # Native progress fixtures are explicitly synthetic: verify rendering/nonactivation only.
  from System import Action
  from System.Drawing import Bitmap
  from System.Drawing.Imaging import ImageFormat
  def native_shot(name):
   event=threading.Event()
   def save():
    try:
     rt.desktop.update();f=rt.desktop.form;b=Bitmap(f.Width,f.Height);f.DrawToBitmap(b,f.ClientRectangle);b.Save(str(out/name),ImageFormat.Png);b.Dispose()
    finally:event.set()
   rt.window.native.BeginInvoke(Action(save));event.wait(10)
  rt.desktop.restore();time.sleep(.5);ctypes.windll.user32.GetForegroundWindow.restype=ctypes.c_void_p
  report['foreground_before_pill']=ctypes.windll.user32.GetForegroundWindow();report['main_hwnd']=rt.window.native.Handle.ToInt64()
  report['nonactivation_checks']=[]
  for stage,pct,note in [('received',3,'700 × 480 px · 4 KB'),('loading',35,'BiRefNet HR · 14 giây · chưa sẵn sàng'),('processing',None,'Đang xử lý ảnh ở nền'),('waiting',100,'Ảnh đã sẵn sàng'),('done',100,'Affinity đã nhận kết quả')]:
   rt.set_progress('ui31_display_only',stage,percent=pct,note=note);time.sleep(.5)
   report['nonactivation_checks'].append(ctypes.windll.user32.GetForegroundWindow()!=rt.desktop.hwnd)
   native_shot('pill_'+stage+'.png')
  rt.desktop.later(lambda:rt.desktop.set_collapsed(True));time.sleep(.4);native_shot('pill_circle.png');rt.desktop.later(lambda:rt.desktop.set_collapsed(False))
  with rt.progress_lock:rt.progress.clear()
  js("closeEditor();$('#floating-progress').classList.add('hidden');navigate('overview');void(0)");time.sleep(5);audit('idle_overview')
  js("openEditor('ui31_preview');void(0)");time.sleep(5);audit('idle_editor')
  if not ui_only:
   from ui31_deep_test import run_deep
   run_deep(rt,api,out,js,native_shot,report,wait)
  else:report['deep_tests_reference']='ui31_results.json (previous full run, same lifecycle/backend/scripts)'
  js("showTip(document.querySelector('#editor [data-tip]'));void(0)");shot('10_editor_tooltip.png');js("$('#tooltip').classList.remove('visible');void(0)")
 except Exception as e:
  import traceback
  report['error']=type(e).__name__;report['test_error']=str(e);(out/'ui31_test_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
 finally:(out/('ui31_final_ui_results.json' if ui_only else 'ui31_results.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
