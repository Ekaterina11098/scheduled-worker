"""Owner-authorized58 SEARCH bid only; journal before write; no Telegram transport."""
import os,json,copy,time,hashlib
from datetime import datetime,timezone
from urllib.parse import urlencode
import requests
from china_moysklad_read import read_stock
ROOT='china_agent:owner_58_search_apply:2026-11-30:v1'
CID=41967612;NM=1473243910;ARTICLE='58-NoelBag-brown'
SPEC={'kind':'ad_set_bid','campaign_id':CID,'nm_id':NM,'article':ARTICLE,'placement':'search','old_minor':40,'target_minor':42}
BODY={'bids':[{'advert_id':CID,'nm_bids':[{'nm_id':NM,'bid_kopecks':42,'placement':'search'}]}]}
def now():return datetime.now(timezone.utc).isoformat()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def project(c):return {k:copy.deepcopy(c[k])for k in ['id','status','bid_type','currency','settings','nm_settings']}
def run():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker'and os.environ['GITHUB_REF']=='refs/heads/main'
 session=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3']
 assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 def db(method,key,value=None,create=False):
  assert key.startswith(ROOT)or key in ['china_agent:owner_58_search_apply:2026-11-30:v1:proposal','china_agent:verified_campaign_state:v1']
  headers={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})}
  if method=='GET':
   r=session.get(base+'/rest/v1/telegram_api_cache',headers=headers,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();rows=r.json();return rows[0]['payload']if rows else None
  assert method=='POST'
  headers['Prefer']='resolution='+('ignore-duplicates'if create else'merge-duplicates')+',return=representation'
  r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=headers,json={'cache_key':key,'payload':value,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status();return bool(r.json())
 def save():db('POST',ROOT+':execution',e)
 def approve():
  a=db('GET',ROOT+':approval')
  assert a['status']=='approved'and a['owner_id']==5122667182 and a['source_channel']=='codex'and a['scope']==SPEC and a['execution_authorized']is True and a['telegram_forbidden']is True
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
  return a
 calls=[];write_count=0
 def wb(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal write_count
  allowed=method=='GET'and host=='advert-api.wildberries.ru'and path in ['/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats']
  allowed|=method=='POST'and host=='advert-api.wildberries.ru'and path=='/api/advert/v1/bids/min'and body=={'advert_id':CID,'nm_ids':[NM],'payment_type':'cpc','placement_types':['search']}
  allowed|=method=='GET'and host=='discounts-prices-api.wildberries.ru'and path=='/api/v2/list/goods/filter'
  allowed|=method=='POST'and host=='marketplace-api.wildberries.ru'and path=='/api/v3/stocks/2126188'
  if method=='PATCH':
   assert host=='advert-api.wildberries.ru'and path=='/api/advert/v1/bids'and body==BODY and write_count==0
   approve();write_count+=1;e['wb_writes']=write_count;save();allowed=True
  assert allowed,'Forbidden endpoint'
  calls.append({'method':method,'host':host,'path':path,'at':now()})
  r=session.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},json=body,params=params,timeout=(10,55))
  if not r.ok:raise RuntimeError('WB '+path+' HTTP '+str(r.status_code))
  return r.json()if r.content else None
 def campaign():
  r=wb('GET','/api/advert/v2/adverts',params={'ids':str(CID)}).get('adverts',[])
  assert len(r)==1 and r[0]['id']==CID
  return r[0]
 approve()
 prior=db('GET',ROOT+':execution')
 if prior:
  assert prior['status']=='verified','Existing execution requires inspection; no blind retry'
  c=campaign();n=next(n for n in c['nm_settings']if n['nm_id']==NM);assert n['bids_kopecks']['search']==42
  print(json.dumps({'status':'verified_already','wb_writes':0,'telegram_calls':0}));return
 e=dict(status='preflight',created_at=now(),approval_key=ROOT+':approval',spec=SPEC,action=dict(SPEC),items=[],wb_writes=0,price_writes=0,budget_writes=0,telegram_calls=0)
 assert db('POST',ROOT+':execution',e,True),'Concurrent execution'
 try:
  proposal=db('GET','china_agent:owner_58_search_apply:2026-11-30:v1:proposal');item=proposal['items'][0];assert {k:item[k]for k in SPEC}==SPEC
  e['before']=campaign();before=e['before'];assert before['status']==9 and before['currency']=='CNY'and before['bid_type']=='manual'and before['settings']['payment_type']=='cpc'and before['settings']['placements']['search']is True
  n=next(n for n in before['nm_settings']if n['nm_id']==NM);old=n['bids_kopecks']['search'];assert old in[40,42]
  cfg=wb('GET','/api/advert/v1/config');assert cfg['currency']=='CNY'and 42%cfg['cpcStep']==0 and 42<=cfg['cpcMaxBid'];e['config']=cfg
  q=wb('POST','/api/advert/v1/bids/min',{'advert_id':CID,'nm_ids':[NM],'payment_type':'cpc','placement_types':['search']});vals=[b['value']for n in q['bids']if n['nm_id']==NM for b in n['bids']if b['type']=='search'and b['currency']=='CNY'];assert len(vals)==1 and vals[0]<=42;e['minimum']=q
  goods=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':0,'filterNmID':NM},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];goods=[g for g in goods if g['nmID']==NM]
  assert len(goods)==1;g=goods[0];assert g['vendorCode']==ARTICLE and g['currencyIsoCode4217']=='CNY';prices={s['discountedPrice']for s in g['sizes']};assert len(prices)==1 and next(iter(prices))==item['growth_evidence']['seller_price_cny'];e['price']=g
  pub=wb('POST','/api/v3/stocks/2126188',{'chrtIds':[s['sizeID']for s in g['sizes']]},host='marketplace-api.wildberries.ru');assert {s['chrtId']for s in pub['stocks']}=={s['sizeID']for s in g['sizes']};e['published_stock']=pub;assert sum(s['amount']for s in pub['stocks'])>0
  stock=read_stock([ARTICLE]);assert stock['coverage_complete']and stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a'and len(stock['rows'])==1
  st=stock['rows'][0];assert st['article']==ARTICLE and st['stock']-st['reserve']>0 and st['price']>0;assert stock['cost_currency']=='CNY';e['stock_cogs']=stock
  raw=wb('GET','/adv/v3/fullstats',params={'ids':str(CID),'beginDate':'2026-11-23','endDate':'2026-11-30'});assert len(raw)==1 and raw[0]['advertId']==CID;assert {'2026-11-23','2026-11-24','2026-11-25','2026-11-26','2026-11-27','2026-11-28','2026-11-29'}.issubset({d['date'][:10]for d in raw[0]['days']})
  metrics={k:sum(n.get(field,0)for d in raw[0]['days'] if '2026-11-27'<=d['date'][:10]<='2026-11-30' for a in d.get('apps',[])for n in a.get('nms',[])if n['nmId']==NM)for k,field in [('spend','sum'),('amount','sum_price'),('orders','orders'),('clicks','clicks')]}
  assert metrics['orders']>=2 and metrics['clicks']>0 and metrics['amount']>0
  ev=item['growth_evidence'];margin=ev['expected_margin_before_ads_cny']-ev['buyout']*(st['price']/100-ev['own_cogs_cny'])
  projected_cost=metrics['spend']*42/40;projected_drr=projected_cost/metrics['amount']*100;cpa=projected_cost/metrics['orders']
  assert projected_drr<=8 and margin>cpa and margin-next(iter(prices))*.08>0
  e['full_23_30_metrics']={k:sum(n.get(field,0)for d in raw[0]['days']for a in d.get('apps',[])for n in a.get('nms',[])if n['nmId']==NM)for k,field in [('spend','sum'),('amount','sum_price'),('orders','orders'),('clicks','clicks')]}
  e['preflight']=dict(verified_at=now(),metrics=metrics,minimum_minor=vals[0],target_minor=42,projected_drr_pct=projected_drr,margin_before_ads_cny=margin,expected_cpa_cny=cpa,margin_after_ads_cny=margin-cpa,preliminary=True)
  current=campaign();assert project(current)==project(before),'Campaign changed during preflight; no write'
  target=project(before);next(n for n in target['nm_settings']if n['nm_id']==NM)['bids_kopecks']['search']=42;e['expected']=target;e['preflight_calls']=list(calls);save()
  if old!=42:
   e.update(status='submitting',request={'path':'/api/advert/v1/bids','method':'PATCH','body':BODY},submitted_at=now());save()
   e['response']=wb('PATCH','/api/advert/v1/bids',BODY);e['status']='accepted';save()
  else:e['already_done']=True
  for delay in[0,3,5,8,12,15]:
   if delay:time.sleep(delay)
   after=campaign();e['after']=after;save()
   if project(after)==target:break
  else:raise RuntimeError('WB readback differs; no repeat write')
  g2=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':0,'filterNmID':NM},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];assert next(gx for gx in g2 if gx['nmID']==NM)==g,'Price changed concurrently';e['price_after']=g2;e.update(status='verified',verified_at=now(),calls=calls);save()
  reg=db('GET','china_agent:verified_campaign_state:v1')or{};reg[str(CID)]=ROOT+':execution';db('POST','china_agent:verified_campaign_state:v1',reg)
  assert db('GET',ROOT+':execution')['status']=='verified'
  print(json.dumps({'status':'verified','campaign_id':CID,'nm_id':NM,'bid_minor':42,'wb_writes':e['wb_writes'],'telegram_calls':0}))
 except Exception as ex:
  e.update(status='uncertain'if e['status']in['submitting','accepted']else'blocked',reason=str(ex)[:250],completed_at=now(),calls=calls);save();raise
if __name__=='__main__':run()
