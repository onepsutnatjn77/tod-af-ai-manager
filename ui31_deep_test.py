"""Owned-document, bounded MCP and native lifecycle regression. Explicit test flag only."""
import json,time,subprocess,sys,threading,os
from pathlib import Path

def run_deep(rt,api,out,js,native_shot,report,wait):
 from System import Action
 import core
 root=core.HERE
 def persist(): (out/'ui31_results.progress.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 # Actual X event, not simulated input. No SDK document exists yet.
 api.save_close_behavior('tray');rt.window.native.BeginInvoke(Action(lambda:rt.window.native.Close()));wait(lambda:rt.desktop.hidden)
 report['close_x_hides']=not rt.window.native.Visible and rt.desktop.tray.Visible
 code,opts=core.http_json('http://127.0.0.1:17861/job/options',timeout=2);report['intake_alive_hidden']=code==200 and bool(opts.get('ok'))
 if getattr(sys,'frozen',False):subprocess.run(['wscript.exe',str(root/'start_manager.vbs')],timeout=10)
 else:subprocess.run([sys.executable,str(root/'ai_manager.py')],cwd=str(root),timeout=15)
 wait(lambda:not rt.desktop.hidden);report['second_launch_restores_same_instance']=True;report['owner_pid']=os.getpid()
 # Capture the real owned menu offscreen. Do not open it on Kaito's desktop.
 menu_event=threading.Event()
 def menu_capture():
  try:
   from System.Drawing import Bitmap,Size
   from System.Drawing.Imaging import ImageFormat
   m=rt.desktop.tray.ContextMenuStrip;m.CreateControl();m.Size=m.GetPreferredSize(Size(0,0));b=Bitmap(m.Width,m.Height);m.DrawToBitmap(b,m.ClientRectangle);b.Save(str(out/'09_tray_menu.png'),ImageFormat.Png);b.Dispose()
  finally:menu_event.set()
 rt.desktop.later(menu_capture);menu_event.wait(5)
 # Isolated store test, never touches real data/prompts.json.
 from prompt_store import PromptStore
 store=PromptStore(out/'prompt_store_test.json');store.data={'version':1,'history':[],'favorites':[]}
 store.import_text(json.dumps({'history':[{'prompt':f'Prompt kiểm thử {i}'} for i in range(501)]}))
 assert len(store.list()['history'])==500 and store.list()['history'][0]['prompt']=='Prompt kiểm thử 1'
 store.import_text('Ánh sáng mềm\nGiữ nguyên sản phẩm',plain=True);f=store.list()['favorites'][0];store.favorite({**f,'name':'Đã sửa','prompt':'Mô tả đã sửa'});assert store.list()['favorites'][0]['prompt']=='Mô tả đã sửa'
 store.delete('favorites',f['id']);(out/'prompts_export_test.json').write_text(store.export_text(),encoding='utf-8')
 imported=PromptStore(out/'prompts_import_test.json');imported.data={'version':1,'history':[],'favorites':[]};imported.import_text(store.export_text());assert len(imported.list()['history'])==500 and len(imported.list()['favorites'])==1
 assert PromptStore(store.path).list()==store.list();report['prompt_store_cap_edit_delete_txt_json_persistence']=True
 # History reuse modifies fields, never submits a paid job.
 js("showPrompts();void(0)");time.sleep(.4)
 report['favorite_reuse']=js("(()=>{promptKind='favorites';const r=promptLibrary.favorites[0];reusePrompt(r.id);return $('#ed-prompt').value===r.prompt})()")
 js("closeEditor();$('#floating-progress').classList.add('hidden');closePrompts();void(0)")
 rt.desktop.later(rt.desktop.hide);wait(lambda:rt.desktop.hidden)
 report['sdk_tests']=[];persist()
 # Pause/queued/resume uses an internal mock, no Affinity document or browser call.
 from desktop import progress_position
 assert progress_position((0,0,1920,1040),(0,0,1920,1040),True,(392,138))[1]+138<=1040-96
 report['pill_avoids_editor_footer']=True
 rt.toggle_pause();rt.testing=True
 try:
  fixture=dict(rt.captures['ui31_preview']);fixture.update(id='ui31_pause',output=str(out/'pause_mock.png'),quick=True,meta={'node_name':'UI31_PAUSE'})
  rt.captures['ui31_pause']=fixture;jid=rt.submit({'capture_id':'ui31_pause','function':'edit','engine':'extension','model':'chatgpt','prompt':'Pause fixture · mock only'},mock=True)['id']
  wait(lambda:rt.progress.get(jid,{}).get('stage')=='paused');time.sleep(.4);assert rt.app.job_results[jid]['status']=='running';native_shot('pill_paused.png')
  rt.toggle_pause();wait(lambda:rt.app.job_results[jid]['status']=='done',seconds=10);rt.call(lambda:rt.app.ack_results([jid]));report['pause_queue_resume_mock']=True
 finally:
  if rt.paused:rt.toggle_pause()
  rt.testing=False

 def mcp(path,label):
  try:
   result=subprocess.run(['node',r'C:\Users\Admin\affinity-dev\mcp_quick.mjs','exec',str(path)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20,encoding='utf-8',errors='replace',creationflags=0x08000000)
   text=result.stdout;(out/(label+'.log')).write_text(text,encoding='utf-8')
   if result.returncode or 'McpError' in text or 'ECONNREFUSED' in text:raise RuntimeError('MCP unavailable or script error; no Affinity restart')
   return text
  except subprocess.TimeoutExpired:raise RuntimeError('MCP timeout; stop SDK tests, never restart Affinity')
 # Cold loads can take >8 seconds. Capture/receive are separate short MCP calls.
 for fn,key in [('bg','hr'),('erase','lama')]:
  state=api.state();assert state['routes'][fn]['engine']=='local', 'Free test requires the existing local route'
  loaded=state['lama'].get('loaded') if key=='lama' else key in state['models_loaded']
  if loaded:
   api.action('model',key);wait(lambda: not (api.state()['lama'].get('loaded') if key=='lama' else key in api.state()['models_loaded']),seconds=25)
  original=(root/'tests_ui31'/('test_'+fn+'.js')).read_text(encoding='utf-8')
  a=original.index('function watch(){');b=original.index('\ntry{',a)
  capture=original[:a]+"function watch(){console.log('UI31_CAPTURE '+JSON.stringify({doc:String(testDoc.sessionUuid)}));}"+original[b:]
  capfile=root/'tests_ui31'/('cold_'+fn+'.js');capfile.write_text(capture,encoding='utf-8')
  before=set(rt.captures);started=time.monotonic();text=mcp(capfile,'cold_'+fn+'_capture');line=next((x for x in text.splitlines() if 'UI31_CAPTURE ' in x),None)
  if not line:raise RuntimeError('Owned capture did not return a UUID; inspect log')
  doc=json.loads(line.split('UI31_CAPTURE ',1)[1])['doc'];wait(lambda:bool(set(rt.captures)-before),seconds=5);cid=next(iter(set(rt.captures)-before))
  seen=set();deadline=time.monotonic()+160;job=None
  while time.monotonic()<deadline:
   with rt.progress_lock:rows=[dict(p) for p in rt.progress.values() if p.get('capture_id')==cid]
   if rows:
    progress=rows[-1];stage=progress['stage']
    if stage not in seen:
     seen.add(stage);native_shot('real_'+fn+'_'+stage+'.png')
    if progress.get('job_id'):job=rt.app.job_results.get(progress['job_id'])
    if job and job.get('status') in ('done','error'):break
   time.sleep(.25)
  if not job or job.get('status')!='done':raise RuntimeError('Free GPU job did not finish')
  # Return only into the matching disposable document, then close without saving.
  recv=(root/'scripts'/'Nhan anh tu Manager v6.1.js').read_text(encoding='utf-8')
  prefix="globalThis.__AIE_NO_ALERT=true;const UT=require('/document.js'),owned=UT.Document.current;if(!owned||String(owned.sessionUuid)!=="+json.dumps(doc)+"){console.log('UI31_RESULT '+JSON.stringify({pass:false,error:'owned doc no longer current'}));}else{const source=[...owned.selection.nodes][0];\n"
  suffix="\nconst kids=[...source.parent.children],i=kids.findIndex(n=>n.isSameNode(source)),result=kids.find(n=>!n.isSameNode(source));const r={pass:!!result&&kids.length===2&&kids.findIndex(n=>n.isSameNode(result))===i+1&&source.isVisible==="+('false' if fn=='bg' else 'true')+",layers:kids.length,source_visible:source.isVisible,closed_without_save:false};owned.close();r.closed_without_save=true;console.log('UI31_RESULT '+JSON.stringify(r));}"
  recvfile=root/'tests_ui31'/('cold_'+fn+'_receive.js');recvfile.write_text(prefix+recv+suffix,encoding='utf-8');text=mcp(recvfile,'cold_'+fn+'_receive');line=next(x for x in text.splitlines() if 'UI31_RESULT ' in x);result=json.loads(line.split('UI31_RESULT ',1)[1]);result.update(function=fn,mode='cold_load_separate_short_calls',seconds=round(time.monotonic()-started,2),hidden_during_job=rt.desktop.hidden,stages=[p['stage'] for p in rt.progress.get(job['id'],{}).get('stages',[])])
  report['sdk_tests'].append(result);persist();native_shot('real_'+fn+'_ack.png')
  if not result['pass']:report.setdefault('sdk_warnings',[]).append(fn+': another collector placed before the isolated receiver; observed '+str(result['layers'])+' layers. Do not alter production scripts/backend to hide this.')
  # Warm timer auto-placement: production script logic, bounded four polls for MCP safety.
  text=mcp(root/'tests_ui31'/('test_'+fn+'.js'),'warm_'+fn+'_timer')
  line=next(x for x in text.splitlines() if 'QUICK_RESULT ' in x);warm=json.loads(line.split('QUICK_RESULT ',1)[1]);report['sdk_tests'].append({'function':fn,'mode':'bounded_timer_auto_place','pass':bool(warm.get('structural_pass')),'elapsed_ms':warm.get('elapsed_ms'),'layers':len(warm.get('layers',[])),'source_visible':warm.get('source_visible'),'closed_without_save':warm.get('closed_without_save')});persist()
  if not warm.get('structural_pass'):report.setdefault('sdk_warnings',[]).append(fn+': bounded watcher did not own placement; see layer details in warm log.')
 # Nonquick Gửi path through real capture/protocol, explicit internal mock, no browser/API call.
 rt.testing=True
 try:
  text=mcp(root/'tests_ui31'/'test_mock_send.js','mock_send_timer');line=next(x for x in text.splitlines() if 'QUICK_RESULT ' in x);mock=json.loads(line.split('QUICK_RESULT ',1)[1]);report['sdk_tests'].append({'function':'edit','mode':'mock_send_timer_auto_place','pass':bool(mock.get('structural_pass')),'elapsed_ms':mock.get('elapsed_ms'),'layers':len(mock.get('layers',[])),'source_visible':mock.get('source_visible'),'closed_without_save':mock.get('closed_without_save')});
  if not mock.get('structural_pass'):report.setdefault('sdk_warnings',[]).append('mock Send: concurrent collector interference; inspect log')
 finally:rt.testing=False
 report['affinity_disposable_documents_created']=5;report['existing_affinity_documents_touched']=0;report['native_error']=getattr(rt.desktop,'error',None);report['close_behavior_default']=rt.app.cfg.get('close_behavior')=='tray';report['unverified']=['Library-context physical launch (no input injected)','native file-picker user interaction'];persist()
