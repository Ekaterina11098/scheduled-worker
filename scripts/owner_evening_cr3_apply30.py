"""Three explicitly approved evening CPC raises. No Telegram or other WB mutations."""
import os,json,copy,time
from datetime import datetime,timezone
import requests
from china_moysklad_read import read_stock

ROOT='china_agent:owner_evening_cr3_apply:2026-11-30:v1'
INPUT='china_agent:advertising_full_growth:2026-11-30:v1:inputs:midday'
SPECS=[{"campaign_id":40945502,"nm_id":1560345290,"article":"39-FurManizhka-black","placement":"recommendations","old_minor":17,"target_minor":19},{"campaign_id":41298169,"nm_id":1473243913,"article":"61-NoelBag-beige","placement":"search","old_minor":32,"target_minor":34},{"campaign_id":41298169,"nm_id":1473243825,"article":"52-NoelBag-fuchsia","placement":"search","old_minor":28,"target_minor":30}]
CIDS=sorted({s['campaign_id'] for s in SPECS})
def now():return datetime.now(timezone.utc).isoformat()
def project(c):return {k:copy.deepcopy(c[k]) for k in ['id','status','bid_type','currency','settings','nm_settings']}
def member(c,nm):return next(n for n in c['nm_settings'] if n['nm_id']==nm)
def metrics(raw,cid,nm,past=False):
 return {k:sum(n.get(f,0) for c in raw if c['advertId']==cid for d in c.get('days',[]) if (d['date'][:10]<'2026-11-30' if past else d['date'][:10]=='2026-11-30') for a in d.get('apps',[]) for n in a.get('nms',[]) if n['nmId']==nm) for k,f in [('spend','sum'),('amount','sum_price'),('orders','orders'),('clicks','clicks'),('views','views')]}
def bid_body(specs):
 return {'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':s['nm_id'],'bid_kopecks':s['target_minor'],'placement':s['placement']} for s in specs if s['campaign_id']==cid]} for cid in sorted({s['campaign_id'] for s in specs})]}
def run():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 session=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3']
 assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 def db(method,key,value=None,create=False):
  assert key.startswith(ROOT) or key in [INPUT,'china_agent:verified_campaign_state:v1']
  h={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})}
  if method=='GET':
   r=session.get(base+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();rows=r.json();return rows[0]['payload'] if rows else None
  h['Prefer']='resolution='+('ignore-duplicates' if create else 'merge-duplicates')+',return=representation'
  r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=h,json={'cache_key':key,'payload':value,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status();return bool(r.json())
 def approve():
  a=db('GET',ROOT+':approval')
  assert a and a['status']=='approved' and a['owner_id']==5122667182 and a['source_channel']=='codex' and a['scope']==SPECS
  assert a['execution_authorized'] is True and a['telegram_forbidden'] is True and a['early_evening_test_authorized'] is True
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
  return a
 calls=[];writes=0;allowed_body=None
 def wb(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal writes
  allowed=method=='GET' and host=='advert-api.wildberries.ru' and path in ['/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats']
  allowed|=method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter' and params['filterNmID'] in [s['nm_id'] for s in SPECS]
  allowed|=method=='POST' and host=='advert-api.wildberries.ru' and path=='/api/advert/v1/bids/min' and body['advert_id'] in CIDS and body['nm_ids']==[s['nm_id'] for s in SPECS if s['campaign_id']==body['advert_id']] and body['payment_type']=='cpc' and body['placement_types']==sorted({'search' if s['placement']=='search' else 'recommendation' for s in SPECS if s['campaign_id']==body['advert_id']})
  allowed|=method=='POST' and host=='marketplace-api.wildberries.ru' and path=='/api/v3/stocks/2126188' and set(body)=={'chrtIds'}
  if method=='PATCH':
   assert host=='advert-api.wildberries.ru' and path=='/api/advert/v1/bids' and body==allowed_body and writes==0
   approve();writes+=1;e['wb_writes']=writes;save();allowed=True
  assert allowed,'Forbidden endpoint'
  for attempt in range(4):
   calls.append({'method':method,'host':host,'path':path,'at':now()})
   r=session.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},json=body,params=params,timeout=(10,55))
   if r.status_code==429 and method!='PATCH' and attempt<3:time.sleep(min(25,max(3,int(r.headers.get('X-Ratelimit-Retry','10')))));continue
   if not r.ok:raise RuntimeError('WB '+path+' HTTP '+str(r.status_code))
   return r.json() if r.content else None
 def campaigns():
  cs=wb('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,CIDS))}).get('adverts',[])
  assert sorted(c['id'] for c in cs)==CIDS
  return {str(c['id']):c for c in cs}
 def prices(s):
  gs=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':0,'filterNmID':s['nm_id']},host='discounts-prices-api.wildberries.ru')['data']['listGoods']
  gs=[g for g in gs if g['nmID']==s['nm_id']];assert len(gs)==1;g=gs[0]
  assert g['vendorCode']==s['article'] and g['currencyIsoCode4217']=='CNY'
  assert len({z['discountedPrice'] for z in g['sizes']})==1
  return g
 def save():db('POST',ROOT+':execution',e)
 approve();prior=db('GET',ROOT+':execution')
 if prior and prior['status']=='blocked' and prior.get('wb_writes')==0:
  db('POST',ROOT+':preflight_attempt:'+prior['created_at'],prior,True)
  prior=None;restart_verified_no_writes=True
 else:restart_verified_no_writes=False
 if prior:
  assert prior['status']=='verified','Existing journal: inspect, never replay uncertain writes'
  cs=campaigns()
  assert all(member(cs[str(s['campaign_id'])],s['nm_id'])['bids_kopecks'][s['placement']]==s['target_minor'] for s in SPECS)
  print(json.dumps({'status':'verified_already','count':3,'wb_writes':0,'telegram_calls':0}));return
 e={'status':'preflight','created_at':now(),'approval_key':ROOT+':approval','specs':SPECS,'items':[],'wb_writes':0,'price_writes':0,'budget_writes':0,'telegram_calls':0,'early_test_exception':True}
 assert db('POST',ROOT+':execution',e,not restart_verified_no_writes),'Concurrent execution'
 try:
  source=db('GET',INPUT);assert source
  economics=source['economics']['rows'];assert all(str(s['nm_id']) in economics for s in SPECS)
  before=campaigns();e['before']=before
  cfg=wb('GET','/api/advert/v1/config');assert cfg['currency']=='CNY';e['config']=cfg
  minima={}
  for cid in CIDS:
   c=before[str(cid)];assert c['status']==9 and c['currency']=='CNY' and c['bid_type']=='manual' and c['settings']['payment_type']=='cpc' and all(c['settings']['placements'][s['placement']] is True for s in SPECS if s['campaign_id']==cid)
   ns=[s['nm_id'] for s in SPECS if s['campaign_id']==cid]
   q=wb('POST','/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':ns,'payment_type':'cpc','placement_types':sorted({'search' if s['placement']=='search' else 'recommendation' for s in SPECS if s['campaign_id']==cid})})
   for n in q['bids']:
    vals=[b['value'] for b in n['bids'] if b['type']==('search' if next(s['placement'] for s in SPECS if s['campaign_id']==cid and s['nm_id']==n['nm_id'])=='search' else 'recommendation') and b['currency']=='CNY'];assert len(vals)==1;minima[(cid,n['nm_id'])]=vals[0]
  raw=wb('GET','/adv/v3/fullstats',params={'ids':','.join(map(str,CIDS)),'beginDate':'2026-11-23','endDate':'2026-11-30'});assert sorted(c['advertId'] for c in raw)==CIDS;e['historical_and_today_statistics']=raw
  stock=read_stock([s['article'] for s in SPECS]);assert stock['coverage_complete'] and stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a' and stock['cost_currency']=='CNY';e['stock_cogs']=stock
  stockmap={r['article']:r for r in stock['rows']};assert set(stockmap)=={s['article'] for s in SPECS}
  pending=[];expected={k:project(v) for k,v in before.items()}
  for s in SPECS:
   cid=s['campaign_id'];nm=s['nm_id'];target=s['target_minor'];n=member(before[str(cid)],nm);old=n['bids_kopecks'][s['placement']]
   assert old in [s['old_minor'],target],s['article']+' unexpected current bid'
   assert minima[(cid,nm)]<=target<=cfg['cpcMaxBid'] and target%cfg['cpcStep']==0
   g=prices(s);p=g['sizes'][0]['discountedPrice'];assert p>0
   pub=wb('POST','/api/v3/stocks/2126188',{'chrtIds':[z['sizeID'] for z in g['sizes']]},host='marketplace-api.wildberries.ru');assert {z['chrtId'] for z in pub['stocks']}=={z['sizeID'] for z in g['sizes']} and sum(z['amount'] for z in pub['stocks'])>0
   st=stockmap[s['article']];assert st['stock']-st['reserve']>0 and st['price']>0
   ev=economics[str(nm)];assert ev['sample_reliable'] is True and ev['buyout_fallback'] is False
   m=metrics(raw,cid,nm);assert m['orders']>0 and m['clicks']>0 and m['amount']>0
   margin=ev['expected_margin_before_ads_cny']+ev['buyout']*((p-ev['seller_price_cny'])*(1-(ev['commission_pct']+ev['payment_reserve_pct']+ev['tax_pct'])/100)-(st['price']/100-ev['own_cogs_cny']))
   hist=metrics(raw,cid,nm,True);assert hist['orders']>0 and hist['amount']>0
   ratio=target/s['old_minor'];drr=max(m['spend']/m['amount'],hist['spend']/hist['amount'])*ratio*100;cpa=max(m['spend']/m['orders'],hist['spend']/hist['orders'])*ratio
   assert drr<=8 and margin>cpa,s['article']+' fresh economics no longer supports target'
   item=dict(s,status='already_done' if old==target else 'ready',before_minor=old,price_before=g,published_stock=pub,metrics=m,history_23_29=hist,minimum_minor=minima[(cid,nm)],economics=ev,margin_before_ads_cny=margin,projected_drr_pct=drr,projected_cpa_cny=cpa,preliminary=True,verified_at=now());e['items'].append(item)
   member(expected[str(cid)],nm)['bids_kopecks'][s['placement']]=target
   if old!=target:pending.append(s)
  e['expected']=expected;e['preflight_completed_at']=now();save()
  current=campaigns();assert {k:project(v) for k,v in current.items()}=={k:project(v) for k,v in before.items()},'Campaign changed during preflight'
  assert (datetime.now(timezone.utc)-datetime.fromisoformat(e['preflight_completed_at'])).total_seconds()<300
  if pending:
   allowed_body=bid_body(pending);e.update(status='submitting',request={'method':'PATCH','path':'/api/advert/v1/bids','body':allowed_body},submitted_at=now());save()
   e['response']=wb('PATCH','/api/advert/v1/bids',allowed_body);e['status']='accepted';save()
  for delay in [0,3,5,8,12,15]:
   if delay:time.sleep(delay)
   after=campaigns();e['after']=after;save()
   if {k:project(v) for k,v in after.items()}==expected:break
  else:raise RuntimeError('WB full campaign readback differs: no repeat write')
  for item in e['items']:
   s=item;g=prices(s);assert g==item['price_before'],'Price changed concurrently; no corrective price writes';item['price_after']=g
   item['after_minor']=member(after[str(s['campaign_id'])],s['nm_id'])['bids_kopecks'][s['placement']];item['status']='verified'
  e.update(status='verified',verified_at=now(),calls=calls,verified_count=3,changed_count=len(pending),already_done_count=3-len(pending));save()
  reg=db('GET','china_agent:verified_campaign_state:v1') or {}
  for cid,c in after.items():
   key=ROOT+':campaign:'+cid
   db('POST',key,{'status':'verified','verified_at':e['verified_at'],'before':before[cid],'after':c,'execution_key':ROOT+':execution','items':[i for i in e['items'] if str(i['campaign_id'])==cid]})
   reg[cid]=key
  db('POST','china_agent:verified_campaign_state:v1',reg)
  assert db('GET',ROOT+':execution')['status']=='verified'
  print(json.dumps({'status':'verified','verified_count':3,'changed_count':len(pending),'already_done_count':3-len(pending),'wb_writes':writes,'price_writes':0,'budget_writes':0,'telegram_calls':0}))
 except Exception as ex:
  e.update(status='uncertain' if e['status'] in ['submitting','accepted'] else 'blocked',reason=str(ex)[:400],completed_at=now(),calls=calls);save();raise
if __name__=='__main__':run()