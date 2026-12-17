"""Refresh client ZIP, carrying LAN settings but never API credential stores."""
import json,zipfile,shutil,re,socket
from pathlib import Path
root=Path(r'D:\affinity-dev\ai-manager')
zip_path=Path(r'C:\Users\Admin\OneDrive\Desktop\Affinity_AI_Manager_Client.zip')
snapshot=Path(r'D:\affinity-dev\ai-manager_pre_queuefix_20261108')
backup=(snapshot if snapshot.is_dir() else root)/'Affinity_AI_Manager_Client.bak_prev.zip'
if zip_path.exists() and not backup.exists():shutil.copy2(zip_path,backup)
with zipfile.ZipFile(zip_path) as old:cfg=json.loads(old.read('ai-manager/config.json').decode('utf-8-sig'))
cfg['mode']='maykhach'
# Existing client helper/bridge paths remain client-local. Never copy server config/keys.
import sys
sys.path.insert(0,str(root));from core import local_ips
ips=local_ips();cfg['server_host']=next((x for x in ips if x.startswith('192.168.1.')),cfg.get('server_host','192.168.1.6'))
for key in list(cfg):
 if re.search(r'(api.?key|fal.?key|password|secret)',key,re.I):del cfg[key]
files=[]
for f in ['ai_manager.py','autostart.py','desktop.py','queue_progress.py','progress_owner.py','queue_test.py','queue_focus_test.py','prompt_store.py','ui31_test.py','ui31_deep_test.py','legacy_ui.py','core.py','proxy.py','publish_update.py','routing.py','editor.py','updater.py','web_test.py','flicker_test.py','config.default.json','version.json','start_manager.vbs','README.txt','AGENT.md','AffinityAIManager.spec']:
 files.append((root/f,'ai-manager/'+f))
for folder in ['native','web','scripts','helper_ui_patch','dist/AffinityAIManager']:
 for p in (root/folder).rglob('*'):
  if p.is_file() and p.name not in ('ActivateWindow.exe','ActivateWindow.cs') and not any(x in str(p.relative_to(root)).lower() for x in ['.bak_','__pycache__','provider_keys','webview_cache']):files.append((p,'ai-manager/'+p.relative_to(root).as_posix()))
# A temporary sibling ensures a failed build cannot damage the old ZIP.
tmp=root/'Affinity_AI_Manager_Client.new.zip'
with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for p,name in files:z.write(p,name)
 z.writestr('ai-manager/config.json',json.dumps(cfg,ensure_ascii=False,indent=2))
with zipfile.ZipFile(tmp) as z:
 assert z.testzip() is None
 names=z.namelist()
 assert not any('provider_keys' in n.lower() or 'ai-tools/config' in n.lower() for n in names)
 inside=json.loads(z.read('ai-manager/config.json'))
 assert inside['mode']=='maykhach' and inside.get('server_token')
 print('CLIENT_ZIP_ENTRIES',len(names));print('API_KEY_FILES_INCLUDED',False);print('LAN_TOKEN_PRESENT',True)
shutil.copy2(tmp,zip_path)
print('CLIENT_ZIP',str(zip_path));print('SIZE_MB',round(zip_path.stat().st_size/1024/1024,2))
print('PREVIOUS_ZIP_BACKUP',str(backup))
