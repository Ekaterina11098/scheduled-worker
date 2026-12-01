"""Owner1Dec fourteen approved raises and one conditional return. No TG, funding, prices."""
import os,json,copy,time
from datetime import datetime,timezone
import requests
from china_moysklad_read import read_stock
from china_cloud_cost_control import Cache,validate_identity
ROOT='china_agent:owner_growth14_dec1:2026-12-01:v1'
INPUT=ROOT+':inputs'
PROPOSAL=ROOT+':proposal'
SPECS=[{"kind":"ad_set_bid","campaign_id":41967612,"nm_id":1473244359,"article":"579-AngelaBag-burgundy","placement":"search","old_minor":28,"target_minor":32,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41298169,"nm_id":1473243905,"article":"668-NoelBag-burgundy","placement":"search","old_minor":32,"target_minor":37,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":40933588,"nm_id":1473243893,"article":"041-NoelBag-beige","placement":"recommendations","old_minor":30,"target_minor":35,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":42068186,"nm_id":1556488188,"article":"31-Zont-white","placement":"search","old_minor":27,"target_minor":32,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":40933588,"nm_id":1473243818,"article":"529-NoelBag-lpink","placement":"recommendations","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":40933588,"nm_id":1473243919,"article":"673-NoelBag-green","placement":"recommendations","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":40933588,"nm_id":1473243895,"article":"045-NoelBag-ginger","placement":"recommendations","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41270309,"nm_id":1473246042,"article":"628-MadisonBag-beige","placement":"recommendations","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41298169,"nm_id":1473243826,"article":"53-NoelBag-beige","placement":"search","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41298169,"nm_id":1473244356,"article":"576-AngelaBag-ginger","placement":"search","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41298169,"nm_id":1594309320,"article":"528-NoelBag-ginger","placement":"search","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":41967612,"nm_id":1473245497,"article":"73-BonnieBag-black","placement":"search","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":42068186,"nm_id":1556488205,"article":"113-Zont-blue","placement":"search","old_minor":27,"target_minor":32,"trial_target_drr_pct":8},{"kind":"ad_set_bid","campaign_id":42068228,"nm_id":1473242772,"article":"479-DominiqueBag-cream","placement":"search","old_minor":28,"target_minor":33,"trial_target_drr_pct":8},{"kind":"ad_add_sku","campaign_id":41055480,"nm_id":1473245002,"article":"625-AudreyBag-gray","placement":"recommendations","target_minor":28,"trial_target_drr_pct":8}]
CIDS=sorted({s['campaign_id'] for s in SPECS})
def now():return datetime.now(timezone.utc).isoformat()
def proj(c):
 return {**{k:copy.deepcopy(c[k]) for k in ['id','status','bid_type','currency','settings']},'nm_settings':sorted(copy.deepcopy(c['nm_settings']),key=lambda n:n['nm_id'])}
def member(c,nm):return next((n for n in c['nm_settings'] if n['nm_id']==nm),None)
def bidbody(specs):
 return {'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':s['nm_id'],'bid_kopecks':s['target_minor'],'placement':s['placement']} for s in specs if s['campaign_id']==cid]} for cid in sorted({s['campaign_id'] for s in specs})]}
def addbody(s,remove=False):
 return {'nms':[{'advert_id':s['campaign_id'],'nms':{'add':[] if remove else [s['nm_id']],'delete':[s['nm_id']] if remove else []}}]}
def metrics(raw,cid,nm,past=False):
 return {k:sum(n.get(f,0) for c in raw if c['advertId']==cid for d in c.get('days',[]) if (d['date'][:10]<'2026-12-01' if past else d['date'][:10]=='2026-12-01') for a in d.get('apps',[]) for n in a.get('nms',[]) if n['nmId']==nm) for k,f in [('spend','sum'),('amount','sum_price'),('orders','orders'),('clicks','clicks'),('views','views')]}
def exact_membership(before,after,s,remove=False):
 bp,ap=proj(before),proj(after);nm=s['nm_id'];old={n['nm_id']:n for n in bp.pop('nm_settings')};new={n['nm_id']:n for n in ap.pop('nm_settings')}
 if bp!=ap or set(new)!=(set(old)-{nm} if remove else set(old)|{nm}):return False
 if any(new[k]!=v for k,v in old.items() if k!=nm):return False
 if not remove and (new[nm]['subject']['id']!=50 or any(v!=0 for k,v in new[nm]['bids_kopecks'].items() if k!=s['placement'])):return False
 return True
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 session=requests.Session();base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];h={'apikey':sec}
 if not sec.startswith('sb_secret_'):h['Authorization']='Bearer '+sec
 def db(method,key,value=None,create=False):
  assert key.startswith(ROOT) or key in [INPUT,PROPOSAL,'china_agent:verified_campaign_state:v1']
  if method=='GET':
   r=session.get(base+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+key,'select':'payload'},timeout=(10,60));r.raise_for_status();rows=r.json();return rows[0]['payload'] if rows else None
  hh=dict(h,Prefer='resolution='+('ignore-duplicates' if create else 'merge-duplicates')+',return=representation')
  r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=hh,json={'cache_key':key,'payload':value,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status();return bool(r.json())
 def approve():
  a=db('GET',ROOT+':approval');assert a and a['status']=='approved' and a['owner_id']==5122667182 and a['source_channel']=='codex' and a['scope']==SPECS
  assert a['execution_authorized'] is True and a['telegram_forbidden'] is True and a['exploratory_trial_authorized'] is True
  assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 def save():db('POST',ROOT+':execution',e)
 calls=[];permitted_write=None;added_here=set()
 def wb(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  allowed=(method=='GET' and host=='advert-api.wildberries.ru' and path in ['/api/advert/v2/adverts','/api/advert/v1/config','/adv/v3/fullstats']) or (method=='GET' and host=='discounts-prices-api.wildberries.ru' and path=='/api/v2/list/goods/filter') or (method=='POST' and host=='marketplace-api.wildberries.ru' and path=='/api/v3/stocks/2126188') or (method=='POST' and host=='advert-api.wildberries.ru' and path in ['/api/advert/v1/bids/min','/api/advert/v2/budget'] and (body.get('advert_id') in CIDS or body.get('advertIds')==CIDS))
  if method=='PATCH':
   assert host=='advert-api.wildberries.ru' and permitted_write==(path,body)
   approve();e['wb_writes']+=1;save();allowed=True
  assert allowed,'Forbidden endpoint'
  for attempt in range(4):
   calls.append({'method':method,'host':host,'path':path,'at':now()})
   r=session.request(method,'https://'+host+path,headers={'Authorization':token,'Cache-Control':'no-cache'},json=body,params=params,timeout=(10,55))
   if r.status_code==429 and method!='PATCH' and attempt<3:time.sleep(12);continue
   if not r.ok:raise RuntimeError(path+' HTTP '+str(r.status_code))
   return r.json() if r.content else None
 def campaigns(ids):
  rows=wb('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];assert sorted(c['id'] for c in rows)==sorted(ids)
  return {str(c['id']):c for c in rows}
 def goods():
  rows=[];offset=0
  while True:
   page=wb('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':offset},host='discounts-prices-api.wildberries.ru')['data']['listGoods'];rows.extend(page)
   if len(page)<1000:break
   offset+=1000
  out={str(g['nmID']):g for g in rows if g['nmID'] in {s['nm_id'] for s in SPECS}}
  assert set(out)=={str(s['nm_id']) for s in SPECS};return out
 def quote(cid,nms,placement):
  typ='search' if placement=='search' else 'recommendation'
  raw=wb('POST','/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':[typ]})
  out={}
  for n in raw['bids']:
   vals=[b['value'] for b in n['bids'] if b['type']==typ and b['currency']=='CNY'];assert len(vals)==1;out[n['nm_id']]=vals[0]
  assert set(out)==set(nms);return out
 def submit(label,path,body,before,scope):
  nonlocal permitted_write
  key=ROOT+':step:'+label
  step={'status':'submitting','before':before,'items':scope,'request':{'method':'PATCH','path':path,'body':body},'submitted_at':now()}
  assert db('POST',key,step,True),'Existing child: do not replay'
  e['steps'][label]=key;e['status']='applying';save();permitted_write=(path,body)
  try:
   step['response']=wb('PATCH',path,body);step['status']='accepted';db('POST',key,step)
  except Exception as ex:
   step.update(status='uncertain',reason=str(ex));db('POST',key,step);raise
  finally:permitted_write=None
  return key,step
 approve();validate_identity(Cache(),type('Identity',(),{'token':token})());prior=db('GET',ROOT+':execution')
 if prior:
  assert prior['status']=='verified','Prior journal exists: inspect; no replay'
  current=campaigns(CIDS)
  assert all(member(current[str(s['campaign_id'])],s['nm_id']) and member(current[str(s['campaign_id'])],s['nm_id'])['bids_kopecks'][s['placement']]==s['target_minor'] for s in SPECS)
  print(json.dumps({'status':'verified_already','wb_writes':0,'telegram_calls':0}));return
 e={'status':'preflight','created_at':now(),'approval_key':ROOT+':approval','proposal_key':PROPOSAL,'items':[],'steps':{},'wb_writes':0,'price_writes':0,'budget_writes':0,'telegram_calls':0,'exploratory_trial':True}
 assert db('POST',ROOT+':execution',e,True),'Concurrent execution'
 try:
  source=db('GET',INPUT);proposal=db('GET',PROPOSAL);assert source and proposal
  expected_scope=[{k:x[k] for k in s} for s,x in zip(SPECS,proposal['actions'])];assert expected_scope==SPECS
  inventory={str(x['nm_id']):x for x in proposal['inventory']}
  allids=sorted({c['id'] for c in source['campaigns'] if c['status'] in [9,11]})
  allc=campaigns(allids);cs={str(cid):allc[str(cid)] for cid in CIDS};e['before']=copy.deepcopy(cs)
  config=wb('GET','/api/advert/v1/config');assert config['currency']=='CNY';e['config']=config
  balances=wb('POST','/api/advert/v2/budget',{'advertIds':CIDS});e['budgets_readonly']=balances;cash={b['advertId']:b['total'] for b in balances['adverts']}
  ps=goods();e['prices_before']=ps
  chars=[z['sizeID'] for g in ps.values() for z in g['sizes']]
  pubraw=wb('POST','/api/v3/stocks/2126188',{'chrtIds':chars},host='marketplace-api.wildberries.ru');pub={z['chrtId']:z['amount'] for z in pubraw['stocks']};assert set(pub)==set(chars);e['published_stock']=pubraw
  stock=read_stock([s['article'] for s in SPECS]);assert stock['coverage_complete'] and stock['warehouse_id']=='3c67619d-f25d-11ee-0a80-0c6f000a027a' and stock['cost_currency']=='CNY'
  sm={r['article']:r for r in stock['rows']};e['stock_cogs']=stock
  rawstats=wb('GET','/adv/v3/fullstats',params={'ids':','.join(map(str,CIDS)),'beginDate':'2026-12-01','endDate':'2026-12-01'})
  minimums={}
  for cid in CIDS:
   c=cs[str(cid)];assert c['status']==9 and c['currency']=='CNY' and c['bid_type']=='manual' and c['settings']['payment_type']=='cpc'
   for zone in {s['placement'] for s in SPECS if s['campaign_id']==cid}:
    ns=[s['nm_id'] for s in SPECS if s['campaign_id']==cid and s['placement']==zone and member(c,s['nm_id'])]
    if ns:
     for nm,val in quote(cid,ns,zone).items():minimums[(cid,nm)]=val
  for s in SPECS:
   item=dict(s,status='ready');e['items'].append(item)
   try:
    cid=s['campaign_id'];nm=s['nm_id'];target=s['target_minor'];c=cs[str(cid)];n=member(c,nm);g=ps[str(nm)];st=sm[s['article']]
    assert c['settings']['placements'][s['placement']] is True and cash[cid]>0,'Campaign not active or no balance'
    assert g['vendorCode']==s['article'] and g['currencyIsoCode4217']=='CNY'
    values={z['discountedPrice'] for z in g['sizes']};assert len(values)==1;p=next(iter(values));assert p==inventory[str(nm)]['price_cny'],'Price changed since proposal'
    assert st['stock']-st['reserve']>0 and st['price']>0 and sum(pub[z['sizeID']] for z in g['sizes'])>0,'Unavailable stock or cost'
    ev=source['economics']['rows'][str(nm)];assert 0<ev['buyout']<=1 and not ev['buyout_fallback']
    margin=ev['expected_margin_before_ads_cny']+ev['buyout']*((p-ev['seller_price_cny'])*(1-(ev['commission_pct']+ev['payment_reserve_pct']+ev['tax_pct'])/100)-(st['price']/100-ev['own_cogs_cny']))
    basis=inventory[str(nm)].get('completed_metrics')
    if s['kind']=='ad_set_bid':
     assert basis and basis['orders']>0 and basis['clicks']>0 and basis['amount']>0,'Missing approved completed basis'
     projected_cpa=target/100*basis['clicks']/basis['orders'];projected_drr=target*basis['clicks']/basis['amount']
     assert projected_drr<=8 and margin>projected_cpa,'Fresh price/COGS cannot support approved bid'
     item.update(projected_cpa_cny=projected_cpa,projected_drr_pct=projected_drr,decision_days=inventory[str(nm)]['decision_days'])
    else:
     assert margin>p*s['trial_target_drr_pct']/100,'Current preliminary model cannot support addition trial target'
    assert target%config['cpcStep']==0 and 0<target<=config['cpcMaxBid']
    if s['kind']=='ad_set_bid':
     assert n is not None,'Approved member no longer present'
     current=n['bids_kopecks'][s['placement']];assert current in [s['old_minor'],target],'Current bid differs from approved before/target'
     minimum=minimums[(cid,nm)];assert minimum<=target
     item.update(status='already_done' if current==target else 'ready',before_minor=current)
    elif n:
     assert n['bids_kopecks'][s['placement']]==target,'Addition already present with different bid'
     minimum=minimums[(cid,nm)];assert minimum<=target;item['status']='already_done'
    else:
     assert not any(member(x,nm) for x in allc.values() if x['status']==9),'Already in another active campaign; no duplicate add'
     assert c.get('restrictions',{}).get('can_change_nms') and len(c['nm_settings'])<50
     assert source['subjects']['by_nm'][str(nm)]==50 and {z['subject']['id'] for z in c['nm_settings']}=={50},'Addition subject mismatch'
     peer=next(z['nm_id'] for z in c['nm_settings'] if z['subject']['id']==50)
     minimum=quote(cid,[peer],s['placement'])[peer];assert minimum<=target,'Fresh same-subject minimum above approved target'
     item.update(preadd_quote='same-subject-peer',peer_nm_id=peer)
    item.update(minimum_minor=minimum,price_cny=p,published_stock=sum(pub[z['sizeID']] for z in g['sizes']),stock_free=st['stock']-st['reserve'],cogs_cny=st['price']/100,buyout=ev['buyout'],buyout_sample_size=ev['sample_size'],buyout_reliable=ev['sample_reliable'],margin_before_ads_cny=margin,margin_at_trial_target_cny=margin-p*s['trial_target_drr_pct']/100,today=metrics(rawstats,cid,nm),completed_window_metrics=metrics(source['completed_stats'],cid,nm,True),preliminary=True,preflight_at=now())
   except (AssertionError,KeyError,ValueError,TypeError) as ex:item.update(status='blocked',reason=str(ex) or type(ex).__name__)
  save();fresh=campaigns(CIDS);assert {k:proj(v) for k,v in fresh.items()}=={k:proj(v) for k,v in cs.items()},'Campaign changed during preflight'
  e['preflight_completed_at']=now();save()
  for item in e['items']:
   if item['kind']!='ad_add_sku' or item['status']!='ready':continue
   cid=item['campaign_id'];nm=item['nm_id'];before=cs[str(cid)]
   current=campaigns([cid])[str(cid)];assert proj(current)==proj(before),'Campaign changed before add'
   key,step=submit('add:'+str(cid)+':'+str(nm),'/adv/v0/auction/nms',addbody(item),before,[item])
   for delay in [0,3,5,8,12]:
    if delay:time.sleep(delay)
    after=campaigns([cid])[str(cid)]
    if exact_membership(before,after,item):break
   else:raise RuntimeError('Added membership readback mismatch; no replay')
   added_here.add((cid,nm));cs[str(cid)]=after;minimum=quote(cid,[nm],item['placement'])[nm];item['exact_added_minimum_minor']=minimum
   if minimum>item['target_minor']:
    rollback_key,rollback=submit('rollback:'+str(cid)+':'+str(nm),'/adv/v0/auction/nms',addbody(item,True),after,[item])
    back=campaigns([cid])[str(cid)];assert proj(back)==proj(before),'Failed addition rollback readback mismatch'
    rollback.update(status='verified',after=back,verified_at=now());db('POST',rollback_key,rollback)
    cs[str(cid)]=back;item.update(status='blocked',reason='Exact added minimum exceeds approved target; addition reverted')
   else:item['status']='added_pending_bid'
   step.update(status='verified',after=after,verified_at=now());db('POST',key,step);save()
  pending=[s for s in e['items'] if s['status'] in ['ready','added_pending_bid'] and member(cs[str(s['campaign_id'])],s['nm_id'])['bids_kopecks'][s['placement']]!=s['target_minor']]
  expected={cid:proj(c) for cid,c in cs.items()}
  for s in e['items']:
   if s['status'] not in ['ready','added_pending_bid','already_done']:continue
   member(expected[str(s['campaign_id'])],s['nm_id'])['bids_kopecks'][s['placement']]=s['target_minor']
  current=campaigns(CIDS);assert {k:proj(v) for k,v in current.items()}=={k:proj(v) for k,v in cs.items()},'Campaign changed before bid patch'
  if pending:
   key,step=submit('bids','/api/advert/v1/bids',bidbody(pending),copy.deepcopy(cs),pending)
  for delay in [0,3,5,8,12,15]:
   if delay:time.sleep(delay)
   after=campaigns(CIDS)
   if {k:proj(v) for k,v in after.items()}==expected:break
  else:raise RuntimeError('Full final campaign readback mismatch; no repeat')
  if pending:step.update(status='verified',after=after,verified_at=now());db('POST',key,step)
  prices_after=goods();assert prices_after==ps,'Prices changed concurrently; no price corrective writes';e['prices_after']=prices_after
  for s in e['items']:
   if s['status']=='blocked':continue
   n=member(after[str(s['campaign_id'])],s['nm_id']);assert n and n['bids_kopecks'][s['placement']]==s['target_minor']
   s['already_done']=s['status']=='already_done';s.update(status='verified',after_minor=n['bids_kopecks'][s['placement']],verified_at=now())
  verified=[s for s in e['items'] if s['status']=='verified'];e.update(status='verified' if len(verified)==len(SPECS) else 'partial_or_blocked',after=after,verified_at=now(),verified_count=len(verified),added_count=sum(s['kind']=='ad_add_sku' and not s.get('already_done') for s in verified),raised_count=sum(s['kind']=='ad_set_bid' and not s.get('already_done') for s in verified),already_done_count=sum(s.get('already_done',False) for s in verified),calls=calls);save()
  reg=db('GET','china_agent:verified_campaign_state:v1') or {}
  for cid,c in after.items():
   key=ROOT+':campaign:'+cid;receipt={'status':'verified','verified_at':e['verified_at'],'before':e['before'][cid],'after':c,'execution_key':ROOT+':execution','items':[s for s in verified if str(s['campaign_id'])==cid]}
   db('POST',key,receipt);reg[cid]=key
  db('POST','china_agent:verified_campaign_state:v1',reg);assert db('GET',ROOT+':execution')['status']==e['status']
  print(json.dumps({k:e[k] for k in ['status','verified_count','added_count','raised_count','already_done_count','wb_writes','price_writes','budget_writes','telegram_calls']}))
 except Exception as ex:
  e.update(status='uncertain' if e['wb_writes'] else 'blocked',reason=str(ex)[:400],completed_at=now(),calls=calls);save();raise
if __name__=='__main__':main()
