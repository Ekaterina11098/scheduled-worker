"""Finish existing read-only WB report tasks; never repeat sales or create tasks."""
import json,os,re,time
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,stamp
def norm(v):return str(v or '').strip().casefold()
def main():
 c=Cache();root=os.environ['OWNER_READ_ROOT'];scope=c.get(root+':request');assert scope and scope['read_only']and scope['owner_id']==5122667182
 out=c.get(root+':result');assert out and len(out['cabinets'])==3;out['recovery_started_at']=stamp();original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  read=u.hostname=='seller-analytics-api.wildberries.ru'and m=='GET'and re.fullmatch(r'/api/v1/warehouse_remains/tasks/[0-9a-f-]+/(status|download)',u.path)
  assert private or read;return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():
  for attempt in range(3):
   try:c.put(root+':result',out);return
   except requests.RequestException:
    if attempt==2:raise
    time.sleep(2)
 arts={norm(a):a for a in scope['articles']}
 for s in scope['cabinets']:
  cabinet=s['cabinet'];entry=out['cabinets'][cabinet]
  if not entry.get('fbo_complete'):
   try:
    task=entry['fbo_task']['id'];token=os.environ[s['token_env']];base='https://seller-analytics-api.wildberries.ru/api/v1/warehouse_remains/tasks/'+task
    def get(suffix):
     r=requests.get(base+suffix,headers={'Authorization':token},timeout=(10,60));assert r.ok,'Report HTTP '+str(r.status_code);return r.json()if r.content else None
    status=get('/status');assert status['data']['status']=='done','Existing report still pending'
    raw=get('/download');raw=[]if raw is None else raw;assert isinstance(raw,list);matched=[];seen=set()
    for r in raw:
     a=arts.get(norm(r.get('vendorCode')))
     if not a:continue
     nm=r['nmId'];assert nm not in seen;seen.add(nm);wh={}
     for w in r['warehouses']:
      assert w['warehouseName']not in wh and type(w['quantity'])in(int,float)and w['quantity']>=0 and int(w['quantity'])==w['quantity'];wh[w['warehouseName']]=int(w['quantity'])
     physical=wh.get('Всего находится на складах',sum(q for n,q in wh.items()if not n.startswith('В пути')and not n.startswith('Всего')and n!='Маркетплейс'))
     matched.append(dict(article=a,nm_id=nm,warehouses=wh,physical=physical))
    entry.update(fbo_matched=matched,fbo_report_rows=len(raw),fbo_complete=True,fbo_observed_at=stamp());out['errors'].pop(cabinet+':fbo_download',None)
   except Exception as ex:out['errors'][cabinet+':fbo_recovery']=type(ex).__name__+': '+str(ex)[:180]
  if entry.get('fbo_complete'):
   for v in entry['rows'].values():v.update(fbo_stock=0,to_client=0,from_client=0)
   for r in entry['fbo_matched']:
    v=entry['rows'][r['article']];v['fbo_stock']+=r['physical'];v['to_client']+=sum(q for n,q in r['warehouses'].items()if n.startswith('В пути до получател')or n.startswith('В пути к клиент'))
    v['from_client']+=sum(q for n,q in r['warehouses'].items()if n.startswith('В пути возврат')or n.startswith('В пути от клиент'))
    if r['nm_id']not in v['nm_ids']:v['nm_ids'].append(r['nm_id'])
  save()
 out['prior_run_failure']=out.pop('reason',None);out.update(status='complete'if not out['errors']else'partial',recovery_completed_at=stamp(),completed_at=stamp());save();print(json.dumps(dict(status=out['status'],fbo_complete=sum(bool(v.get('fbo_complete'))for v in out['cabinets'].values()),business_writes=0)))
if __name__=='__main__':main()