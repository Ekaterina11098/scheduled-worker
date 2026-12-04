"""One conditional owner-approved 100CNY deposit after positive fresh review."""
import copy,os,time,requests
from datetime import datetime,timezone
from china_cloud_cost_control import Cache,stamp,WB,validate_identity,projection
ROOT='china_agent:owner_package:2026-12-04:v1'
def main():
 c=Cache();a=c.get(ROOT+':approval');assert a['execution_authorized']and a['owner_id']==5122667182 and datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 key=ROOT+':conditional_deposit:40945478'
 if c.get(key):print('Existing journal; never repeat deposit');return
 v=c.get(ROOT+':conditional_budget_review:v3');r=v['campaigns']['40945478'];assert v['status']=='complete'and r['assessment']['ready']and r['assessment']['status']=='positive'
 assert (datetime.now(timezone.utc)-datetime.fromisoformat(v['observed_at'])).total_seconds()<3600
 validate_identity(c,WB());token=os.environ['WB_TOKEN_3']
 def req(path,method='GET',body=None):
  time.sleep(.8);z=requests.request(method,'https://advert-api.wildberries.ru'+path,json=body,headers={'Authorization':token},timeout=(10,55));assert z.ok,path+' HTTP '+str(z.status_code);return z.json()if z.content else None
 def cash():
  rr=req('/api/advert/v2/budget','POST',{'advertIds':[40945478]})['adverts'];assert len(rr)==1 and rr[0]['currency']=='CNY';return rr[0]['total']
 state=req('/api/advert/v2/adverts?ids=40945478')['adverts'][0];old=next(s for s in v['states']if s['id']==40945478);assert projection(state)==projection(old)and state['status']==9
 wanted={n['nm_id']for n in state['nm_settings']};oldp={p['nm_id']:p for p in v['prices']['rows']if p['nm_id']in wanted};fresh={}
 for off in range(0,10000,1000):
  rr=requests.get('https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',params={'limit':1000,'offset':off},headers={'Authorization':token},timeout=(10,55));assert rr.ok;rows=rr.json()['data']['listGoods']
  for g in rows:
   if g['nmID']in wanted:
    values={s['discountedPrice']for s in g['sizes']};assert g['currencyIsoCode4217']=='CNY'and len(values)==1 and next(iter(values))==oldp[g['nmID']]['seller_price'];fresh[g['nmID']]=g
  if len(rows)<1000:break
 assert set(fresh)==wanted
 before=cash();assert before<=r['balance']+2,'Possible intervening funding';wallet=req('/adv/v1/balance');assert wallet['currency']=='CNY';source=0 if wallet.get('balance',0)>=100 else 1 if wallet.get('net',0)>=100 else None;assert source is not None
 journal=dict(status='submitting',created_at=stamp(),campaign_id=40945478,amount_cny=100,before_budget=before,approval_key=ROOT+':approval',review_key=ROOT+':conditional_budget_review:v3',telegram_calls=0)
 assert c.create(key,journal)
 try:
  req('/adv/v1/budget/deposit?id=40945478','POST',{'sum':100,'type':source});journal['status']='accepted';c.put(key,journal)
  for delay in (1,3,5,8):
   time.sleep(delay);after=cash()
   if before+95<=after<=before+100:break
  else:raise ValueError('Uncertain readback; never repeat deposit')
  journal.update(status='verified',after_budget=after,verified_at=stamp(),wb_writes=1);c.put(key,journal);assert c.get(key)==journal;print('Verified100CNY40945478')
 except Exception as ex:journal.update(status='uncertain',reason=str(ex)[:200]);c.put(key,journal);raise
if __name__=='__main__':main()