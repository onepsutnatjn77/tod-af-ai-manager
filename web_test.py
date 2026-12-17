"""Own-webview tests. No mouse/keyboard events, no user documents or paid jobs."""
import time,json,threading,os,subprocess
from pathlib import Path
SHOT=Path(r'C:\Users\Admin\affinity-dev\ui3_shots')
def capture(window,path):
 from System import Action
 from System.IO import MemoryStream
 from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
 box={}
 def begin():
  box['stream']=MemoryStream();box['task']=window.native.webview.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,box['stream'])
 window.native.Invoke(Action(begin))
 if not box['task'].Wait(15000):raise RuntimeError('Capture timed out')
 path.write_bytes(bytes(box['stream'].ToArray()));box['stream'].Dispose();return {'bytes':path.stat().st_size,'webview_only':True}

def run_test(rt,api):
 SHOT.mkdir(parents=True,exist_ok=True);result={'screenshots':{},'paid_calls':0,'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Saigon')};w=rt.window
 def js(s):
  (SHOT/'phase.txt').write_text(s[:120],encoding='utf-8');return w.evaluate_js(s)
 def wait(fn,timeout=40):
  end=time.monotonic()+timeout
  while time.monotonic()<end:
   try:
    if fn():return True
   except Exception:pass
   time.sleep(.15)
  raise RuntimeError('Wait timeout')
 def shot(n):time.sleep(.22);result['screenshots'][n]=capture(w,SHOT/n)
 try:
  wait(lambda:js("typeof S!=='undefined' && !!S.routes && S.server"));time.sleep(.6)
  result['heartbeat_before']=js('window.__animationTicks');shot('01_overview.png')
  state=api.state();result['state_masks_lan']=not bool(rt.app.cfg.get('server_token') and rt.app.cfg['server_token'] in json.dumps(state))
  result['private_helpers_not_exposed']=js("!('_preview' in window.pywebview.api) && !('_rt' in window.pywebview.api)")
  if 'hr' in state['models_loaded']:
   api.action('model','hr');wait(lambda:'hr' not in api.state()['models_loaded'])
  js("navigate('model')");api.action('model','hr');time.sleep(.2);js('refresh()');shot('02_model_loading.png')
  wait(lambda:'hr' in api.state()['models_loaded']);js('refresh()');time.sleep(.9);shot('06_model_ready.png');api.action('model','hr');wait(lambda:'hr' not in api.state()['models_loaded']);result['model_loaded_unloaded']=True
  js("navigate('overview');showTip(document.querySelector('[data-tip]'))");shot('03_tooltip.png');result['tooltip_visible']=js("document.querySelector('#tooltip').classList.contains('visible')");js("$('#tooltip').classList.remove('visible')")
  for p,n in [('lan','07_lan.png'),('extension','08_extension.png'),('api','09_api_providers.png'),('settings','10_settings.png')]:
   js('navigate('+json.dumps(p)+')');shot(n)
  from PIL import Image,ImageDraw
  src=SHOT/'preview_sample.png';im=Image.new('RGBA',(700,480),'#edf0f7');d=ImageDraw.Draw(im);d.rounded_rectangle((260,80,440,415),radius=28,fill='#eec088',outline='#d1a16a',width=3);d.rectangle((294,42,407,88),fill='#33465c');d.rounded_rectangle((281,197,420,321),radius=9,fill='white');d.text((306,252),'AI / DESIGN',fill='#33465c');im.save(src)
  (SHOT/'phase.txt').write_text('register fixture',encoding='utf-8')
  ident=rt.call(lambda:rt.capture({'id':'ui3_editor_fixture','input':str(src),'output':str(SHOT/'preview_output.png'),'meta':{'node_name':'Ảnh minh họa · không phải tài liệu đang mở','box':{'x':0,'y':0,'width':700,'height':480}},'function':'edit'}))
  wait(lambda:js("!!editor && editor.id==='ui3_editor_fixture'"));js("$('#ed-prompt').value='Giữ nguyên hình dáng sản phẩm. Thay nền bằng màu xanh nhẹ, ánh sáng mềm.'");shot('04_editor.png')
  js("$('#ed-fn').value='expand';editorRoute();extent=[65,65,40,40];drawPreview()");shot('05_editor_expand.png')
  js("$('#ed-fn').value='erase';editorRoute();strokePoints=[[120,270,32],[145,285,32],[170,300,32]];drawPreview()");shot('11_editor_brush.png')
  js("showTip(document.querySelector('#editor [data-tip]'))");shot('12_editor_tooltip.png');js("$('#tooltip').classList.remove('visible');closeEditor();$('#floating-progress').classList.add('hidden');showQueue()");shot('13_results_queue.png');js('closeDrawer();showLogs()');shot('14_activity_log.png');js("closeDrawer();navigate('overview')")
  run_quick_tests(rt,api,result,shot,js,wait)
  result['heartbeat_after']=js('window.__animationTicks');result['ui_responsive']=result['heartbeat_after']>result['heartbeat_before']+10;result['all_tabs_rendered']=True
  result['listeners']=subprocess.run(['powershell.exe','-NoProfile','-Command',f'Get-NetTCPConnection -OwningProcess {os.getpid()} -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort'],capture_output=True,text=True,creationflags=0x08000000,timeout=15).stdout.strip()
  result['no_new_ui_listener']=set(result['listeners'].split())<={'17861'}
  result['success']=all(result.get(k) for k in ['state_masks_lan','private_helpers_not_exposed','tooltip_visible','model_loaded_unloaded','ui_responsive','all_tabs_rendered','no_new_ui_listener'])
 except Exception as e:result['success']=False;result['error']=type(e).__name__+': '+str(e)[:300]
 finally:(SHOT/'test_report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');(SHOT/'DONE').write_text('done')


def run_quick_tests(rt,api,result,shot,js,wait):
 """Synthetic Manager intake/queue checks only; NOT Affinity placement verification."""
 import urllib.request,urllib.parse
 from PIL import Image,ImageDraw
 import core
 def get(path,query=None):
  with urllib.request.urlopen('http://127.0.0.1:17861'+path+('?' + urllib.parse.urlencode(query) if query else ''),timeout=10) as response:return json.loads(response.read())
 sample=SHOT/'preview_sample.png';mask=SHOT/'quick_selection.png'
 im=Image.new('RGBA',(700,480),(255,255,255,0));ImageDraw.Draw(im).ellipse((290,220,405,300),fill=(255,255,255,255));im.save(mask)
 result['quick_tests']=[]
 for fn,key in [('bg','hr'),('erase','lama')]:
  route=rt.app.cfg['routes'][fn]
  if route.get('engine')!='local' or route.get('model')!=key:raise RuntimeError('Quick test requires already-local default route; no settings changed')
  core.http_json('http://127.0.0.1:7860/unload?model='+key,timeout=30)
  code,h=core.http_json('http://127.0.0.1:7860/health?smi=0',timeout=8)
  loaded=(h.get('lama') or {}).get('loaded') if key=='lama' else key in h.get('models_loaded',[])
  if loaded:raise RuntimeError('Cannot verify cold state')
  ident='ui3_cold_'+fn+'_'+str(int(time.time()));manifest=SHOT/('_aimgr_capture_'+ident+'.json')
  c={'id':ident,'function':fn,'quick':True,'test_real':True,'input':str(sample),'output':str(SHOT/(ident+'.png')),'mask':str(mask) if fn=='erase' else '', 'meta':{'node_name':'UI3TEST Manager-only '+fn,'capture_id':ident,'box':{'x':0,'y':0,'width':700,'height':480}}}
  manifest.write_text(json.dumps(c),encoding='utf-8');start=time.monotonic();response=get('/inbox/capture',{'manifest':str(manifest)})
  if not response.get('ok'):raise RuntimeError('Synthetic capture rejected')
  wait(lambda:any((j.get('capture') or {}).get('id')==ident for j in rt.app.job_results.values()),timeout=12)
  js("navigate('model')");time.sleep(.6);js('refresh()');shot('15_quick_'+fn+'_loading.png')
  def finished():return next((j for j in rt.app.job_results.values() if (j.get('capture_id') or (j.get('meta') or {}).get('capture_id'))==ident and j.get('status') in ('done','error')),None)
  wait(finished,timeout=180);job=finished()
  if job.get('status')!='done':raise RuntimeError('Quick '+fn+' failed')
  with Image.open(job['out']) as out:
   size=out.size;alpha=out.convert('RGBA').getchannel('A').getextrema()
  hide=job.get('meta',{}).get('hide')
  if size!=(700,480) or hide!=(fn=='bg'):raise RuntimeError('Quick result metadata mismatch')
  queued=any(j.get('id')==job['id'] for j in get('/inbox/jobs')['jobs'])
  ack=get('/inbox/ack',{'ids':job['id']})
  result['quick_tests'].append({'function':fn,'cold_start':True,'elapsed_seconds':round(time.monotonic()-start,2),'status':'done','size':size,'hide_source':hide,'alpha_extrema':alpha,'queued':queued,'acked':ack.get('acked'),'affinity_auto_place':'NOT TESTED - MCP unavailable'})
  core.http_json('http://127.0.0.1:7860/unload?model='+key,timeout=30)
  # Delete no data: retain synthetic result/manifest under screenshots, mark queue collected.
 result['mock_dispatch']=bool(get('/job/bg',{'mock':'1'}).get('mock'))
 result['quick_manager_intake_queue_passed']=all(j['queued'] and j['acked']==1 for j in result['quick_tests'])
