"""One-off read-only30SKU review of approved and owner manual changes. Never mutate WB or send Telegram."""
import os,json,time
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import requests
from china_hourly_sales_read import read_orders,select_rows
from china_wb_evidence import Reports,FUNNEL,normalize_funnel
ROOT='china_agent:owner_changes_review:2026-11-30:v1'
MSK=ZoneInfo('Europe/Moscow')
RECEIPTS=['china_agent:owner_monday208_apply:2026-11-30:v1:execution','china_agent:owner_58_search_apply:2026-11-30:v1:execution','china_agent:owner_evening7_apply:2026-11-30:v1:execution','china_agent:owner_evening3_apply:2026-11-30:v1:execution','china_agent:owner_evening_cr3_apply:2026-11-30:v1:execution','china_agent:owner_screen13_apply:2026-11-30:v1:execution']
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 session=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];headers={'apikey':sec,**({} if (sec).startswith("sb_secret_") else {"Authorization": "Bearer " + (sec)})}
 def dbget(key):
  r=session.get(base+'/rest/v1/telegram_api_cache',headers=headers,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();rows=r.json();return rows[0]['payload'] if rows else None
 def save(key,value,create=False):
  h=dict(headers,Prefer='resolution='+('ignore-duplicates' if create else 'merge-duplicates')+',return=representation')
  r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=h,json={'cache_key':key,'payload':value,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status();return r.json()
 if dbget(ROOT):print('Existing completed followup reused, no new collection');return
 receipts={k:dbget(k) for k in RECEIPTS};assert all(r and r['status']=='verified' for r in receipts.values())
 nmids=sorted({s['nm_id'] for r in receipts.values() for s in (r.get('items')or[r['spec']])});assert len(nmids)==28
 nmids=sorted(set(nmids)|{1473244988,1473246032});assert len(nmids)==30
 source=dbget('china_agent:owner_screen_full:2026-11-30:v1');assert source['status']=='complete'
 ids=sorted({c['id'] for c in source['campaigns'] if c['status'] in [9,11]})
 calls=[]
 def get(path,params=None,host='advert-api.wildberries.ru'):
  assert (host=='advert-api.wildberries.ru' and path in ['/api/advert/v2/adverts','/adv/v3/fullstats']) or (host=='marketplace-api.wildberries.ru' and path=='/api/v3/orders')
  for i in range(4):
   calls.append({'method':'GET','host':host,'path':path,'at':now()})
   r=session.get('https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},params=params,timeout=(10,55))
   if r.status_code==429 and i<3:time.sleep(min(30,max(5,int(r.headers.get('X-Ratelimit-Retry','15')))));continue
   if not r.ok:raise RuntimeError(path+' HTTP '+str(r.status_code))
   return r.json()
 out={'status':'collecting','cabinet':'token_3','period':'2026-11-30','started_at':now(),'nm_ids':nmids,'receipt_keys':RECEIPTS,'receipts':receipts,'source_key':'china_agent:owner_screen_full:2026-11-30:v1','wb_writes':0,'telegram_calls':0,'workflow_run':os.environ.get('GITHUB_RUN_ID')}
 out['campaigns']=get('/api/advert/v2/adverts',{'ids':','.join(map(str,ids))})['adverts'];out['campaigns_observed_at']=now()
 out['stats']=get('/adv/v3/fullstats',{'ids':','.join(map(str,ids)),'beginDate':'2026-11-30','endDate':'2026-11-30'});out['ads_observed_at']=now();out['ad_requested_ids']=ids;out['ad_missing_ids']=sorted(set(ids)-{c['advertId'] for c in out['stats']})
 start=datetime(2026,11,30,tzinfo=MSK);end=datetime.now(timezone.utc).astimezone(MSK)
 raw=read_orders(lambda p,ps:get(p,ps,host='marketplace-api.wildberries.ru'),start,end)
 out['orders']=select_rows(list(raw.values()),start,end);out['orders_cutoff_msk']=end.isoformat();out['orders_observed_at']=now()
 save(ROOT+':core',dict(out,status='core_complete'),True)
 class Adapter:
  def get(self,key):return dbget(key)
  def save(self,key,value):return save(key,value)
  def db(self,method,table,params=None,body=None,prefer=None):
   assert table=='telegram_api_cache' and method=='POST' and body['cache_key'].startswith('china_agent:wb_evidence:v1:rate_claim:funnel:')
   h=dict(headers,Prefer=prefer or 'return=representation');r=session.post(base+'/rest/v1/'+table,headers=h,params=params,json=body,timeout=(10,60));r.raise_for_status();return r.json()
 selected={'start':'2026-11-30','end':'2026-11-30'};past={'start':'2026-11-29','end':'2026-11-29'}
 body={'selectedPeriod':selected,'pastPeriod':past,'nmIds':nmids,'brandNames':[],'subjectIds':[],'tagIds':[],'skipDeletedNm':False,'orderBy':{'field':'openCard','mode':'desc'},'limit':100,'offset':0}
 try:
  r=Reports(Adapter()).request(FUNNEL,body)
  if r['available']:
   data=r['data']['data'];assert data['currency'].upper()=='CNY'
   rows=normalize_funnel(data['products'],selected,past,ROOT)
   out['general_funnel']={'status':'complete' if {v['nm_id'] for v in rows}==set(nmids) else 'partial','observed_at':r['observed_at'],'rows':rows,'missing_nm_ids':sorted(set(nmids)-{v['nm_id'] for v in rows}),'update_delay_hours':2}
  else:out['general_funnel']={'status':'unavailable','reason':r.get('status'),'retry_at':r.get('retry_at')}
 except Exception as ex:out['general_funnel']={'status':'unavailable','reason':str(ex)[:200]}
 out.update(status='complete',completed_at=now(),calls=calls);save(ROOT,out,True)
 print(json.dumps({'status':'complete','nm_count':len(nmids),'orders_count':len(out['orders']),'ads_observed_at':out['ads_observed_at'],'orders_cutoff_msk':out['orders_cutoff_msk'],'funnel_status':out['general_funnel']['status'],'wb_writes':0,'telegram_calls':0}))
if __name__=='__main__':main()
