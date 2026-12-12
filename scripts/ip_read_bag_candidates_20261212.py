"""One-off candidate evidence only. Four exact read endpoints; no WB mutation methods."""
import sys,json,time,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:bag_candidates:2026-12-12:v1:read';SOURCE='ip_agent:remove018_fund2:2026-12-12:v1:execution';HOST='advert-api.wildberries.ru'
NMS=[491575748,526164573,809062616,260171371,809061071,776196389,776026702,876583372,1007948811]
def run():
 db=State();wb=ReadWB(db,'token_2');s=dict(status='reading',started_at=stamp(),wb_writes=0,telegram=0,source_calls=0);deadline=time.time()+3600
 allowed={('GET',HOST,'/adv/v1/promotion/count'),('POST',HOST,'/api/advert/v1/bids/min'),('POST','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products'),('POST','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter')};wb.READS=allowed
 def save():db.put(ROOT,s)
 def call(label,host,path,method='GET',params=None,body=None):
  if(method,host,path)not in allowed:raise PermissionError('Read-only exact boundary')
  key='wb-pause:'+hashlib.sha256((wb.token+host+path).encode()).hexdigest()
  for attempt in range(3):
   until=float((db.get(key)or{}).get('until',0))
   if host=='discounts-prices-api.wildberries.ru':until=max(until,float((db.get('wb-price-category:token_2:until')or{}).get('until',0)))
   if until>deadline:raise RuntimeError('Read cooldown beyond task bound')
   while until>time.time():s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat(),wait_endpoint=path);save();time.sleep(min(25,max(.1,until-time.time())))
   try:
    value=wb.read(host,path,method,params=params,body=body);s['source_calls']+=1;s[label]=dict(data=value,observed_at=stamp());save()
    if host=='discounts-prices-api.wildberries.ru':db.put('wb-price-category:token_2:until',dict(until=time.time()+905,basis='shared price interval'))
    return value
   except RuntimeError as e:
    if str(e).startswith('Shared provider cooldown')or str(e).startswith('WB read HTTP 429'):continue
    raise
   except requests.RequestException:
    if attempt==2:raise RuntimeError('Read-only network retry exhausted')
    time.sleep(3)
  raise RuntimeError('Read retry exhausted')
 if db.get(ROOT):raise RuntimeError('Existing candidate read retained; no duplicate run')
 if not db.put(ROOT,s,once=True):raise RuntimeError('Read already claimed')
 try:
  wb.identity();src=db.get(SOURCE)or{}
  if src.get('status')!='verified_removed2_funded3000'or time.time()-datetime.datetime.fromisoformat(src['config_readback_at']).timestamp()>3600:raise ValueError('Fresh verified composition basis required')
  s['configs_basis']=dict(data=src['after'],observed_at=src['config_readback_at'],execution_key=SOURCE);save()
  inv=call('catalog',HOST,'/adv/v1/promotion/count');cat={x['advertId']:g['status']for g in inv['adverts']for x in g['advert_list']}
  if len(cat)!=inv['all']or sum(len(g['advert_list'])for g in inv['adverts'])!=inv['all']:raise ValueError('Full catalogue identity coverage')
  active={n for n,st in cat.items()if st==9};assert active=={int(k)for k,c in src['after'].items()if c['status']==9}
  already={n['nmId']for c in src['after'].values()if c['status']==9 for n in c['nms']}
  if set(NMS)&already:raise ValueError('Candidate became active; do not propose duplicate')
  call('stock','seller-analytics-api.wildberries.ru','/api/analytics/v3/sales-funnel/products','POST',body={'selectedPeriod':{'start':'2026-12-12','end':'2026-12-12'},'pastPeriod':{'start':'2026-12-11','end':'2026-12-11'},'nmIds':NMS,'skipDeletedNm':False,'limit':1000,'offset':0})
  call('prices','discounts-prices-api.wildberries.ru','/api/v2/list/goods/filter','POST',body={'nmList':NMS})
  call('minimum_bags',HOST,'/api/advert/v1/bids/min','POST',body={'advert_id':42197035,'nm_ids':[1007948812],'payment_type':'cpc','placement_types':['recommendation']})
  s.update(status='complete',finished_at=stamp(),active_ids=sorted(active),candidate_nms=NMS);save()
 except Exception as e:s.update(status='attention',error=str(e)if isinstance(e,(PermissionError,ValueError,RuntimeError,AssertionError))else type(e).__name__,finished_at=stamp());save()
 print(json.dumps({k:s.get(k)for k in('status','error','source_calls','wb_writes')}))
if __name__=='__main__':run()

