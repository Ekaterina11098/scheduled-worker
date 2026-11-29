import requests,os,json
from datetime import datetime,timezone
from china_advertising_state import AdvertisingIO
io=AdvertisingIO();h={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'Accept':'application/vnd.github+json'}
root='https://api.github.com/repos/Ekaterina11098/scheduled-worker'
out={}
for file in ['china-advertising-daily.yml','china-price-morning.yml','china-price-daily.yml','china-price-intraday.yml']:
 r=requests.get(root+'/actions/workflows/'+file,headers=h,timeout=30);v=r.json();x={'http':r.status_code,'id':v.get('id'),'state':v.get('state'),'path':v.get('path')}
 if r.ok:
  q=requests.get(root+'/actions/workflows/'+str(v['id'])+'/runs',headers=h,params={'per_page':5},timeout=30)
  x['runs']=[{k:a.get(k)for k in['id','status','conclusion','created_at','head_sha','event']}for a in q.json().get('workflow_runs',[])]
  for run in x['runs'][:2]:
   q=requests.get(root+'/actions/runs/'+str(run['id'])+'/jobs',headers=h,timeout=30)
   run['jobs']=[{'id':j['id'],'name':j['name'],'conclusion':j['conclusion'],'steps':[{'name':s['name'],'conclusion':s['conclusion']}for s in j.get('steps',[])]}for j in q.json().get('jobs',[])]
 out[file]=x
key='china_agent:owner_reports29:v1:report_diagnostic'
v={'status':'complete','observed_at':datetime.now(timezone.utc).isoformat(),'workflows':out}
io.put(key,v)if io.get(key)else io.create(key,v)
print(json.dumps(v))
