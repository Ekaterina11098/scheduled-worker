"""Two exact owner-approved deposits with refreshed state and no other WB writes."""
import os,time,json,copy,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_morning_readiness import current_prices,published_stock
from china_moysklad_read import read_stock
ROOT='china_agent:owner_budget:2026-12-10:approved4:v1'
class IO:
 def __init__(self,c):self.c=c;self.token=os.environ['WB_TOKEN_3']
 def get(self,k):return self.c.get(k)
 def wb(self,path):
  r=requests.get('https://discounts-prices-api.wildberries.ru'+path,headers={'Authorization':self.token},timeout=55);assert r.ok;raw=r.json();assert not raw.get('error');return raw.get('data',raw)
def main():
 c=Cache();a=c.get(ROOT+':approval');PLAN={int(k):v for k,v in a['amounts'].items()};assert a['owner_id']==5122667182 and a['execution_authorized']and a['amounts']=={str(k):v for k,v in PLAN.items()}and a['telegram_send']is False and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 if c.get(ROOT+':execution_v2'):print('Existing recovery execution; no replay');return
 validate_identity(c,WB());e=dict(status='preflight',created_at=stamp(),wb_writes=0,telegram_calls=0,deposits={});assert c.create(ROOT+':execution_v2',e)
 original=requests.sessions.Session.request;permit=None;leased=False
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();p=u.path
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(p.endswith('/telegram_api_cache')and m in('GET','POST','PATCH'))
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='advert-api.wildberries.ru'and(m=='GET'and p in('/adv/v1/promotion/count','/api/advert/v2/adverts','/adv/v1/balance')or m=='POST'and p=='/api/advert/v2/budget')or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and p=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and p in('/api/v3/stocks/2126188','/api/v3/stocks/2373413')
  write=permit is not None and (u.hostname,m,p,u.query,kw.get('json'))==permit
  assert private or read or write,'Transport outside approved scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(path,method='GET',body=None):
  time.sleep(.8);r=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55);assert r.ok,path.split('?')[0]+' HTTP '+str(r.status_code);return r.json()if r.content else None
 def save():c.put(ROOT+':execution_v2',e)
 def states(ids):return {str(x['id']):x for x in api('/api/advert/v2/adverts?ids='+','.join(map(str,ids)))['adverts']}
 def cash(cid):
  rows=api('/api/advert/v2/budget','POST',{'advertIds':[cid]})['adverts'];assert len(rows)==1 and rows[0]['currency']=='CNY';return rows[0]['total']
 def same(x,y):return {k:projection(v)for k,v in x.items()}=={k:projection(v)for k,v in y.items()}
 try:
  for _ in range(12):
   if c.lease(ROOT):leased=True;break
   time.sleep(5)
  assert leased,'Other transaction running'
  baseline=c.get('china_agent:urgent_budgets:2026-12-10:read1')
  ids=sorted(int(k)for k in baseline['campaigns'])
  before=states(ids);assert set(before)==set(map(str,ids))
  balances={}
  for cid in PLAN:
   cp=before[str(cid)];old=baseline['campaigns'][str(cid)]
   assert projection(cp)==projection(old)and cp['status']==9 and cp['currency']=='CNY','Campaign changed since approval'
   balances[str(cid)]=cash(cid)
   oldcash=next(r['total']for r in baseline['budgets']['adverts']if r['advertId']==cid)
   assert balances[str(cid)]<=oldcash+1,'Budget already increased since proposal; stop without duplicate'
  e.update(before=before,budgets_before=balances,preflight_completed_at=stamp());save()
  assert same(states(ids),before),'Concurrent settings change'
  wallet=api('/adv/v1/balance');assert wallet['currency']=='CNY'
  assert wallet.get('balance',0)+wallet.get('net',0)>=sum(PLAN.values()),'Insufficient advertising funds'
  for cid,amount in PLAN.items():
   key=ROOT+':deposit:'+str(cid)
   prior=c.get(key)
   if prior:
    assert prior['status']=='verified','Existing uncertain deposit; no retry';e['deposits'][str(cid)]=key;continue
   assert c.get(ROOT+':approval')==a
   balance=cash(cid);wallet=api('/adv/v1/balance');source=0 if wallet.get('balance',0)>=amount else 1 if wallet.get('net',0)>=amount else None;assert source is not None
   j=dict(status='submitting',created_at=stamp(),campaign_id=cid,amount_cny=amount,before_budget=balance,approval_key=ROOT+':approval',wb_writes=1,telegram_calls=0);assert c.create(key,j)
   e['deposits'][str(cid)]=key;save();permit=('advert-api.wildberries.ru','POST','/adv/v1/budget/deposit','id='+str(cid),{'sum':amount,'type':source})
   try:
    e['wb_writes']+=1;save();response=api('/adv/v1/budget/deposit?id='+str(cid),'POST',{'sum':amount,'type':source});permit=None;j.update(status='accepted',response=response);c.put(key,j)
    for delay in(1,3,5,8):
     time.sleep(delay);after=cash(cid)
     if balance+amount-10<=after<=balance+amount:break
    else:raise ValueError('Uncertain readback; never repeat deposit')
    j.update(status='verified',after_budget=after,verified_at=stamp());c.put(key,j)
   except Exception as ex:
    permit=None;j.update(status='uncertain',reason=str(ex)[:180]);c.put(key,j);raise
  after=states(ids);assert same(after,before),'Settings changed concurrently'
  e.update(status='verified',after=after,other_campaign_settings_unchanged=True,verified_at=stamp());save();print(json.dumps(dict(status='verified',wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:e.update(status='needs_readback'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:240]);save();raise
 finally:
  if leased:c.release(ROOT)
  requests.sessions.Session.request=original
_put=Cache.put
def normalized_put(self,key,p):return _put(self,key,json.loads(json.dumps(p)))
Cache.put=normalized_put
if __name__=='__main__':main()
