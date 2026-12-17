"""Local-only prompt library. No API keys, request headers or image bytes are stored."""
import json, threading, uuid, os
from pathlib import Path
from datetime import datetime

class PromptStore:
 def __init__(self,path):
  self.path=Path(path);self.lock=threading.RLock();self.data={'version':1,'history':[],'favorites':[]}
  if self.path.exists():
   try:
    d=json.loads(self.path.read_text(encoding='utf-8-sig'))
    self.data.update({k:d.get(k,[]) for k in ('history','favorites')})
   except Exception:pass
 def _row(self,v):
  if isinstance(v,str):v={'prompt':v}
  prompt=str(v.get('prompt',v.get('text',''))).strip()[:16000]
  if not prompt:return None
  return {'id':uuid.uuid4().hex,'prompt':prompt,'function':str(v.get('function','edit'))[:40],'provider':str(v.get('provider',''))[:120],'model':str(v.get('model',''))[:160],'engine':str(v.get('engine',''))[:40],'date':str(v.get('date') or datetime.now().astimezone().isoformat(timespec='seconds'))[:60],'name':str(v.get('name',''))[:100],'source_id':str(v.get('source_id',''))[:40]}
 def _save(self):
  self.data['history']=self.data['history'][-500:]
  self.path.parent.mkdir(parents=True,exist_ok=True)
  tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(self.data,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,self.path)
 def list(self):
  with self.lock:return json.loads(json.dumps(self.data))
 def add(self,prompt,function,route):
  row=self._row({'prompt':prompt,'function':function,**{k:route.get(k,'') for k in ('provider','engine','model')}})
  if row:
   with self.lock:self.data['history'].append(row);self._save()
  return row
 def favorite(self,v):
  with self.lock:
   existing=next((x for x in self.data['favorites'] if x['id']==v.get('id')),None)
   row=self._row(v)
   if not row:raise ValueError('Nhập nội dung prompt trước khi lưu.')
   row['name']=row['name'] or row['prompt'][:45]
   if existing:row['id']=existing['id'];self.data['favorites'][self.data['favorites'].index(existing)]=row
   else:self.data['favorites'].append(row)
   self._save();return row
 def delete(self,kind,ident):
  if kind not in ('history','favorites'):raise ValueError('Mục không hợp lệ.')
  with self.lock:self.data[kind]=[r for r in self.data[kind] if r['id']!=ident];self._save()
 def import_text(self,text,plain=False):
  if len(text)>10*1024*1024:raise ValueError('File quá lớn. Chọn file dưới 10 MB.')
  data={'favorites':[{'prompt':p,'name':p[:45]} for p in text.splitlines() if p.strip()]} if plain else json.loads(text)
  if isinstance(data,list):data={'favorites':data}
  if not isinstance(data,dict):raise ValueError('File JSON cần có danh sách prompt.')
  count=0
  with self.lock:
   for kind in ('history','favorites'):
    rows=data.get(kind,[])
    if not isinstance(rows,list):raise ValueError('Danh sách prompt chưa đúng định dạng.')
    for value in rows[:5000]:
     if not isinstance(value,(str,dict)):continue
     row=self._row(value)
     if row:
      row['source_id']='';row['name']=row['name'] or row['prompt'][:45];self.data[kind].append(row);count+=1
   self._save()
  return count
 def export_text(self):return json.dumps(self.list(),ensure_ascii=False,indent=2)
