"""Own-window renderer audit, no input, doc edits, model/API jobs or network settings."""
import time,json,sys,hashlib
from pathlib import Path
from web_test import capture
SHOT=Path(r'C:\Users\Admin\affinity-dev\flickerfix_shots')

def run_test(rt,api):
 label='baseline' if '--baseline' in sys.argv else 'fixed'
 SHOT.mkdir(parents=True,exist_ok=True)
 report={'label':label,'started':time.strftime('%Y-%m-%d %H:%M:%S Asia/Bangkok'),'paid_calls':0,'screenshots':[]}
 w=rt.window
 def js(s):return w.evaluate_js(s)
 def wait(fn,seconds=30):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    if fn():return
   except Exception:pass
   time.sleep(.2)
  raise RuntimeError('UI state timeout')
 def shot(name):
  path=SHOT/(label+'_'+name+'.png');capture(w,path);report['screenshots'].append(path.name)
  return path
 def measure(name,seconds=30):
  js("""window.__audit={mutations:0,childList:0,attributes:0,characterData:0,mainReplaced:0,animations:0,refreshes:0};
window.__auditMain=document.querySelector('#main').firstElementChild;
window.__auditEditor=document.querySelector('#preview-canvas');window.__auditScroll=document.querySelector('#main').scrollTop;
window.__auditObserver=new MutationObserver(records=>{for(const r of records){__audit.mutations++;__audit[r.type]++;}if(document.querySelector('#main').firstElementChild!==__auditMain){__audit.mainReplaced++;__auditMain=document.querySelector('#main').firstElementChild;}});
__auditObserver.observe(document.body,{childList:true,attributes:true,characterData:true,subtree:true});
window.__auditAnimation=()=>__audit.animations++;document.addEventListener('animationstart',__auditAnimation,true);
window.__auditOldApi=api;api=async function(name,...args){if(name==='state')__audit.refreshes++;return __auditOldApi(name,...args)};void(0)""")
  paths=[];start=time.monotonic()
  for i,target in enumerate([0,10,20,30]):
   if target>seconds:break
   while time.monotonic()-start<target:time.sleep(.08)
   paths.append(shot(name+'_'+str(i)))
  metrics=js("""(()=>{__auditObserver.disconnect();document.removeEventListener('animationstart',__auditAnimation,true);const r={...__audit,editorNodeStable:document.querySelector('#preview-canvas')===__auditEditor,scrollStable:document.querySelector('#main').scrollTop===__auditScroll};api=__auditOldApi;return r})()""")
  metrics['seconds']=round(time.monotonic()-start,2)
  from PIL import Image,ImageChops,ImageStat
  diffs=[]
  for p,q in zip(paths,paths[1:]):
   with Image.open(p).convert('RGB') as a,Image.open(q).convert('RGB') as b:
    d=ImageChops.difference(a,b);diffs.append({'from':p.name,'to':q.name,'mean_abs_channel_difference':round(sum(ImageStat.Stat(d).mean)/3,6),'identical':d.getbbox() is None})
  metrics['frame_differences']=diffs;report[name]=metrics
  (SHOT/(label+'_progress.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 try:
  wait(lambda:js("typeof S!=='undefined' && !!S.routes"));time.sleep(2)
  js("closeDrawer();closeEditor();navigate('overview');void(0)");time.sleep(2);measure('overview')
  # Register a synthetic capture only in memory; do not call Runtime.capture/front or submit.
  from PIL import Image,ImageDraw
  sample=SHOT/'sample.png';im=Image.new('RGBA',(700,480),'#eef1f8');d=ImageDraw.Draw(im);d.rounded_rectangle((260,90,440,400),22,fill='#e9c58a');im.save(sample)
  rt.captures['flicker_fixture']={'id':'flicker_fixture','input':str(sample),'output':str(SHOT/'unused_output.png'),'function':'edit','meta':{'node_name':'Ảnh kiểm tra giao diện · không gửi tạo ảnh','box':{'x':0,'y':0,'width':700,'height':480}}}
  js("openEditor('flicker_fixture');void(0)");wait(lambda:js("!!editor && editor.id==='flicker_fixture' && !!document.querySelector('#preview-canvas')"));time.sleep(2);measure('editor')
  if label=='fixed':
   js("closeEditor();$('#floating-progress').classList.add('hidden');void(0)")
   # All sections and drawers stay stable across repeated state refreshes.
   tabs={}
   for page in ['overview','model','lan','extension','api','settings']:
    js('navigate('+json.dumps(page)+');void(0)');time.sleep(.2)
    tabs[page]=js("""(()=>{window.__tabMain=$('#main').firstElementChild;window.__tabFocus=$('#main input,#main select');if(__tabFocus){__tabFocus.focus();window.__tabValue=__tabFocus.value;}return true})()""")
    for _ in range(3):js('refresh();void(0)');time.sleep(.12)
    tabs[page]=js("""(()=>({nodeStable:$('#main').firstElementChild===__tabMain,focusStable:!__tabFocus||document.activeElement===__tabFocus,valueStable:!__tabFocus||__tabFocus.value===__tabValue}))()""")
   report['tabs']=tabs
   js("document.activeElement.blur();navigate('overview');showTip(document.querySelector('[data-tip]'));void(0)");time.sleep(.4);shot('tooltip')
   tooltip=js("window.__savedTip=document.querySelector('#tooltip');window.__savedTipText=__savedTip.textContent;void(0)")
   for _ in range(3):js('refresh();void(0)');time.sleep(.15)
   report['tooltip_stable']=js("$('#tooltip')===__savedTip && __savedTip.classList.contains('visible') && __savedTip.textContent===__savedTipText")
   js("$('#tooltip').classList.remove('visible');navigate('model');void(0)")
   # Synthetic status-only progress exercises renderer, without loading/unloading any user model.
   report['progress_node_stable']=js("""(()=>{const saved=structuredClone(S);S.ops={...(S.ops||{}),hr:{percent:11,elapsed:4,stage:'Đang nạp model…',expected:40}};renderPage();const card=document.querySelector('[data-key="model-hr"]'),bar=card?.querySelector('.progress>i');S.ops.hr.percent=42;renderPage();const result=!!bar && bar===document.querySelector('[data-key="model-hr"] .progress>i') && bar.style.width==='42%';S=saved;renderPage();return result})()""")
   # Guard unsaved route values/default params against background polling.
   js("navigate('api');window.__routeControl=$('#route-model-bg');window.__routeControl.value='matting';window.__draftParam={grow:19};routeDraft.erase.params=__draftParam;void(0)")
   for _ in range(3):js('refresh();void(0)');time.sleep(.15)
   report['unsaved_route_preserved']=js("$('#route-model-bg')===__routeControl && __routeControl.value==='matting' && routeDraft.erase.params.grow===19")
   # Stable drawer list nodes and scroll, no remount on identical data.
   js("navigate('overview');showLogs();window.__drawerHead=$('#drawer').firstElementChild;void(0)")
   for _ in range(3):js('refresh();void(0)');time.sleep(.12)
   report['drawer_stable']=js("$('#drawer').firstElementChild===__drawerHead")
   js("closeDrawer();navigate('model');$('#main').scrollTop=120;window.__savedMainScroll=$('#main').scrollTop;void(0)")
   for _ in range(3):js('refresh();void(0)');time.sleep(.15)
   report['scrolled_position_preserved']=js("$('#main').scrollTop===__savedMainScroll")
   report['keyed_list_test']=js("""(()=>{const root=document.createElement('div');patchHTML(root,'<div data-key="a">A</div><div data-key="b">B</div>');const a=root.children[0],b=root.children[1];patchHTML(root,'<div data-key="b">B2</div><div data-key="a">A</div>');const reordered=root.children[0]===b&&root.children[1]===a&&b.textContent==='B2';patchHTML(root,'<div data-key="x">X1</div><div data-key="x">X2</div>');const duplicates=root.children.length===2&&root.children[0].textContent==='X1'&&root.children[1].textContent==='X2';patchHTML(root,'<div data-key="x">X1</div><div data-key="x">X3</div>');return reordered&&duplicates&&root.children.length===2&&root.children[1].textContent==='X3'})()""")
   js("closeDrawer();navigate('overview');void(0)")
  report['success']=True if label=='baseline' else all(report[x]['mutations']<=5 and report[x]['mainReplaced']==0 and report[x]['animations']==0 and report[x]['refreshes']>=20 for x in ['overview','editor']) and report['tooltip_stable'] and report['progress_node_stable'] and report['unsaved_route_preserved'] and report['drawer_stable'] and report['scrolled_position_preserved'] and report['keyed_list_test'] and all(all(t.values()) for t in report['tabs'].values())
 except Exception as e:report['success']=False;report['error']=type(e).__name__+': '+str(e)[:180]
 finally:
  (SHOT/(label+'_report.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');(SHOT/(label+'_DONE')).write_text('done')
