import os,json,urllib.request,urllib.error,base64,hashlib
from pathlib import Path
token=os.environ['GH_TOKEN']; root='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']
def api(path):
 req=urllib.request.Request(root+path,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'})
 with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
arts=api('/actions/runs/46934461984/artifacts')['artifacts']
print(json.dumps({'artifacts':[{'name':a['name'],'size':a['size_in_bytes'],'expired':a['expired']} for a in arts]}))
# Check write permission with an empty git tree: creates only an unreferenced object, no branch/business changes.
payload=json.dumps({'base_tree':api('/git/trees/main')['sha'],'tree':[]}).encode()
req=urllib.request.Request(root+'/git/trees',data=payload,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','Content-Type':'application/json'},method='POST')
try:
 with urllib.request.urlopen(req,timeout=30) as r:print(json.dumps({'write_probe':r.status}))
except urllib.error.HTTPError as e:
 try:msg=json.loads(e.read()).get('message','')
 except Exception:msg='non-json'
 print(json.dumps({'write_probe':e.code,'message':msg[:250]}))
