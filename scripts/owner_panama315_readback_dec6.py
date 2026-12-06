"""Read-only final reconciliation; cannot repeat addition or any marketplace mutation."""
import os,copy,json,time,requests
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,stamp,projection
ROOT='china_agent:owner_panama315_add:2026-12-06:v1'
def main():
 c=Cache();e=c.get(ROOT+':execution');a=c.get(ROOT+':approval');step=c.get(ROOT+':step:add')
 assert a['execution_authorized']and a['owner_id']==5122667182 and a['telegram_forbidden']
 if e['status']=='verified':print('Already reconciled');return
 assert e['wb_writes']==1 and step['status']=='verified'and set(e['steps'])=={'add'}
 assert e['minima_after_add']=={'1535337771':11,'1535337778':11}
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  read=u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p=='/api/advert/v2/adverts'or m=='POST'and p=='/api/advert/v2/budget')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'
  assert private or read,'Recovery forbids all marketplace mutations and Telegram'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(host,path,method='GET',body=None,params=None):
  time.sleep(1);r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55));assert r.ok,path+' HTTP '+str(r.status_code);return r.json()
 try:
  ids=sorted(map(int,e['before']))
  actual={}
  for i in range(0,len(ids),50):actual.update({str(x['id']):x for x in api('advert-api.wildberries.ru','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[i:i+50]))})['adverts']})
  assert set(actual)==set(e['before'])
  cp=actual['41325622'];added={1535337771,1535337778}
  for nm in added:
   n=next(n for n in cp['nm_settings']if n['nm_id']==nm);assert n['bids_kopecks']==dict(search=11,recommendations=0)
  restored=copy.deepcopy(actual);restored['41325622']['nm_settings']=[n for n in restored['41325622']['nm_settings']if n['nm_id']not in added]
  assert {k:projection(v)for k,v in restored.items()}=={k:projection(v)for k,v in e['before'].items()}
  pr={}
  for off in range(0,5000,1000):
   j=api('discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter',params={'limit':1000,'offset':off});assert not j.get('error');rows=j['data']['listGoods'];pr.update({str(x['nmID']):x for x in rows})
   if len(rows)<1000:break
  assert pr==e['prices_before']
  budget=api('advert-api.wildberries.ru','/api/advert/v2/budget','POST',{'advertIds':[41325622]})
  rkey=ROOT+':readback_recovery';receipt=dict(status='verified',after=cp,prices_unchanged=True,other_campaigns_and_bids_unchanged=True,wb_writes=0,telegram_calls=0,verified_at=stamp())
  assert c.create(rkey,receipt)
  e.update(status='verified',after=cp,added=sorted(added),blocked=[],prices_unchanged=True,other_campaigns_and_bids_unchanged=True,budgets_after=budget,recovery_receipt=rkey,recovered_error=e.pop('reason',None),verified_at=stamp());c.put(ROOT+':execution',e)
  key=ROOT+':campaign:41325622';c.put(key,dict(status='verified',before=e['before']['41325622'],after=cp,execution_key=ROOT+':execution',verified_at=stamp()))
  reg=c.get('china_agent:verified_campaign_state:v1')or{};reg['41325622']=key;c.put('china_agent:verified_campaign_state:v1',reg)
  print(json.dumps(dict(status='verified',added=sorted(added),recovery_wb_writes=0)))
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
