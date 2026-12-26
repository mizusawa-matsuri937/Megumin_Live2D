"""Tripo Studio official MCP client. No credentials or transfer URLs in logs or artifacts."""
from pathlib import Path
import subprocess as sp,sys,json,hashlib,re,time,os
P=Path(__file__).resolve().parents[1]
class Studio:
 def __init__(self):
  self.i=0
  self.p=sp.Popen(['codex','app-server','--listen','stdio://'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
 def __enter__(self):
  self.rpc('initialize',dict(clientInfo=dict(name='e03_mesh_review',version='1.0.0'),capabilities=dict(experimentalApi=True)))
  self.rpc('initialized',{},True)
  rows=self.rpc('mcpServerStatus/list',{'limit':100})['data']
  spec=next((m for m in rows if m['name']=='tripo'),None)
  if not spec:raise RuntimeError('Tripo not visible')
  self.tools=spec['tools']
  self.tid=None
  return self
 def __exit__(self,*args):
  self.p.stdin.close()
  try:self.p.wait(timeout=3)
  except sp.TimeoutExpired:self.p.terminate();self.p.wait(timeout=5)
 def rpc(self,method,params,notify=False):
  self.i+=1
  d={'jsonrpc':'2.0','method':method,'params':params}
  if not notify:d['id']=self.i
  self.p.stdin.write(json.dumps(d)+'\n');self.p.stdin.flush()
  if notify:return
  for line in self.p.stdout:
   r=json.loads(line)
   if r.get('id')!=self.i:continue
   if 'error'in r:raise RuntimeError(method+' RPC '+str(r['error']['code']))
   return r['result']
  raise RuntimeError('closed '+method)
 def call(self,tool,**args):
  assert tool in self.tools and tool.startswith('tripo_')
  if not self.tid:self.tid=self.rpc('thread/start',dict(ephemeral=True))['thread']['id']
  r=self.rpc('mcpServer/tool/call',dict(threadId=self.tid,server='tripo',tool=tool,arguments=args))
  x=r.get('structuredContent')
  if not x:
   x=r['content'][0]['text']
   try:x=json.loads(x)
   except ValueError:pass
  if r.get('isError'):raise RuntimeError(tool+' '+safe(x))
  return x
def safe(x):
 return re.sub(r'[A-Za-z0-9+/=_-]{48,}','[hidden]',re.sub(r'https?://[^\s\x27"<>]+','[redacted]',str(x)))[:440]
if __name__=='__main__':
 with Studio()as s:
  print(sorted(k for k in s.tools if any(a in k for a in ['poly','mesh','topo','model_upload','rig_model','credit','import_model'])))
  for n,d in s.tools.items():
   if any(a in n for a in (sys.argv[1:] or ['poly','mesh','topo','model_upload','import_model'])):
    print(n,d.get('description','')[:680],json.dumps(d['inputSchema'],ensure_ascii=False)[:2000])
