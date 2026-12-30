"""Owner-authorized exact ten new-receipt prices; no ads, stock or Telegram changes."""
import os,json,time,requests
from datetime import datetime,timezone
from decimal import Decimal as D
KEY='china_agent:owner_newgoods_prices30_apply:v1'
TARGETS=[(2361542982,'366-SamantaBag-black',608),(2361543285,'367-SamantaBag-coffee',608),(2361543194,'368-SamantaBag-darkred',608),(2361543691,'369-PamelaBag-black',517),(2361542914,'370-PamelaBag-coffee',517),(2361543016,'371-PamelaBag-darkred',517),(2361543301,'372-LeonieBag-black',503),(2361543362,'373-LeonieBag-darkred',503),(2361543225,'374-LeonieBag-green',503),(1473245494,'143-ReginaBag-black',518)]
def now():return datetime.now(timezone.utc).isoformat()
def run():
 s=requests.Session();sb=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];h={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})};wh={'Authorization':os.environ['WB_TOKEN_3']};base='https://discounts-prices-api.wildberries.ru'
 assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 def getcache(k):
  r=s.get(sb+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+k,'select':'payload'},timeout=50);r.raise_for_status();v=r.json();return v[0]['payload'] if v else None
 def save(v):
  r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(h,Prefer='resolution=merge-duplicates,return=minimal'),json={'cache_key':KEY,'payload':v,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=50);r.raise_for_status()
 def prices():
  r=s.get(base+'/api/v2/list/goods/filter',headers=wh,params={'limit':1000,'offset':0},timeout=50);r.raise_for_status();v=r.json()['data']['listGoods'];assert len(v)<1000
  result={x['nmID']:x for x in v}
  for nm,art,target in TARGETS:
   x=result[nm];assert x['vendorCode']==art and x['currencyIsoCode4217']=='CNY' and len(x['sizes'])==1
  return {str(n):result[n] for n,a,p in TARGETS}
 def correct(g,n,a,p):
  x=g[str(n)];return x['discount']==50 and all(D(str(z['price']))==p*2 and D(str(z['discountedPrice']))==p for z in x['sizes'])
 old=getcache(KEY)
 if old and old.get('status')=='verified':print('Already verified; no repeat');return
 if old:raise ValueError('Existing execution journal: reconcile only, no automatic repeat')
 inputs=getcache('china_agent:owner_newgoods_price30:v1:inputs');assert inputs['status']=='complete'
 calc=getcache('china_agent:owner_newgoods_price30:v1:calculation');assert calc
 before=prices();pending=[]
 for n,a,p in TARGETS:
  if correct(before,n,a,p):continue
  g=before[str(n)]
  if a.startswith('143-'):assert g['discount']==45 and all(D(str(z['discountedPrice']))==D('479.05') for z in g['sizes']),'143 changed since proposal'
  else:assert all(D(str(z['price']))==0 for z in g['sizes']) and g['discount']==0,'New SKU already priced differently'
  pending.append(dict(nmID=n,price=p*2,discount=50))
 out=dict(status='preflight_verified',cabinet='token_3',owner_authorization='Codex owner 30Nov set all calculated new receipt prices, discount50',started_at=now(),before=before,request={'data':pending},telegram_calls=0,wb_write_calls=0)
 save(out)
 if pending:
  out.update(status='upload_started',upload_started_at=now());save(out)
  try:
   r=s.post(base+'/api/v2/upload/task',headers=wh,json={'data':pending},timeout=50);out['wb_write_calls']=1;r.raise_for_status();j=r.json();out['upload_response']=j;assert not j.get('error'),j.get('errorText');out['upload_id']=j['data']['id'];out['status']='uploaded';save(out)
  except Exception as e:
   out.update(status='upload_failed_or_uncertain',error=str(e));save(out);raise
 for attempt in range(10):
  if attempt:time.sleep(8)
  after=prices();out.update(after=after,verified_at=now())
  if all(correct(after,*t) for t in TARGETS):out.update(status='verified',verified_count=10);save(out);print('Verified exact10 prices and50percent discounts; one batch maximum; no TG');return
  out['status']='awaiting_wb_readback';save(out)
 raise ValueError('WB readback not yet matches; no repeat upload')
if __name__=='__main__':run()
