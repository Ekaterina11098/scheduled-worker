"""Replay the shared decision contract against an existing read-only six-item receipt. No WB calls."""
import copy,json
from datetime import datetime
from china_cloud_cost_control import Cache,stamp
from china_advertising_decision_contract import finalize,changed_day
from china_advertising_v2 import history
ROOT='china_agent:owner_six_growth_recheck:2026-12-03:v1'
def main():
 c=Cache();scope=c.get(ROOT+':request');assert scope and scope['read_only'] and scope['owner_id']==5122667182
 if c.get(ROOT+':assessment'):print('Existing analysis retained');return
 fresh=c.get(ROOT+':collection');assert fresh['status']=='complete'and not fresh['errors']
 source=c.get('china_agent:advertising_source:2026-12-03:v2');seed=c.get(ROOT+':seed:v2');assert source and seed
 original=copy.deepcopy(seed);wanted=set(scope['nm_ids']);states={x['id']:x for x in fresh['campaigns']}
 source['executions']=list(source.get('executions',[]))
 for key in('china_agent:owner_final_apply:2026-12-03:v1:execution','china_agent:owner_growth6:2026-12-02:v1:execution','china_agent:owner_add624:2026-12-03:v1:execution'):
  rec=c.get(key)
  if rec and rec.get('status')=='verified':source['executions'].append(rec)
 source['batches']={'scoped':{'stats':fresh['statistics'],'campaigns':{'adverts':[states[i]for i in scope['campaign_ids']]}}}
 source['config']=fresh['config'];source['period_to']='2026-12-02';source['observed_at']=fresh['completed_at']
 minima={}
 for cid,q in fresh['minimum_quotes'].items():
  for r in q['bids']:minima[cid+':'+str(r['nm_id'])]=r['bids'][0]['value']
 details=[]
 for cp in seed['campaigns']:
  state=states[cp['id']];cp['status']=state['status'];cp['balance']=next(x['total']for x in fresh['budgets']['adverts']if x['advertId']==cp['id'])
  for row in cp['focus']:
   a=row['action'];nm=row['nm'];ev=a['growth_evidence'];g=next(x for x in fresh['goods']if x['nmID']==nm);st=next(x for x in fresh['msk']['rows']if x['article']==row['article'])
   price=g['sizes'][0]['discountedPrice'];assert g['currencyIsoCode4217']=='CNY'and g['vendorCode']==row['article'];chars={z['sizeID']for z in g['sizes']};published=sum(x['amount']for w in fresh['stocks'].values()for x in w['stocks']if x['chrtId']in chars)
   model=copy.deepcopy(ev);q=model['buyout'];cost=st['price']/100;reverse=model.get('observed_reverse_cost_per_created_order_cny',0)
   margin=q*(price*(1-(model['commission_pct']+model['tax_pct']+model['payment_reserve_pct'])/100)-cost)-model['logistics_cny']-reverse
   model.update(seller_price_cny=price,own_cogs_cny=cost,own_cogs_rub=cost*model['fx_rub_per_cny'],stock_free=st['stock']-st['reserve'],published_stock=published,expected_margin_before_ads_cny=margin,stock_observed_at=fresh['msk']['observed_at'],price_observed_at=fresh['goods_observed_at'],published_stock_observed_at=fresh['stocks_observed_at'],observed_at=fresh['completed_at'])
   source.setdefault('economics',{}).setdefault('rows',{})[str(nm)]=model
   source.setdefault('full_growth_inputs',{}).setdefault('published_stock',{}).setdefault('amounts',{})[str(nm)]=published
   source['full_growth_inputs'].setdefault('economics',{}).setdefault('rows',{})[str(nm)]=model
   if nm not in{n['nm_id']for n in state['nm_settings']}:
    peer=next(n for n in state['nm_settings']if n['subject']['id']==50);minimum=next(r['bids'][0]['value']for r in fresh['minimum_quotes'][str(cp['id'])]['bids']if r['nm_id']==peer['nm_id']) if any(r['nm_id']==peer['nm_id']for r in fresh['minimum_quotes'][str(cp['id'])]['bids'])else min(r['bids'][0]['value']for r in fresh['minimum_quotes'][str(cp['id'])]['bids'])
    minima[str(cp['id'])+':'+str(nm)]=minimum
   details.append(dict(article=row['article'],campaign_id=cp['id'],nm_id=nm,latest_change_day=changed_day(source,state,nm),current_member=next((x for x in state['nm_settings']if x['nm_id']==nm),None),price=price,cost=cost,published=published,free=model['stock_free'],buyout=q,sample=model['sample_size'],margin_before_ads=margin,headroom_at5=margin-price*.05,minimum_minor=minima.get(str(cp['id'])+':'+str(nm)),minimum_is_peer=nm not in{n['nm_id']for n in state['nm_settings']}))
 class LocalIO:
  def __init__(self):self.local={}
  def get(self,key):return self.local[key]if key in self.local else c.get(key)
  def put(self,key,value):self.local[key]=value
  def create(self,key,value):self.local[key]=value;return True
 # Preserve the shared report contract, with any ledger output kept local to this analysis.
 out=finalize(LocalIO(),seed,source,minima)
 events=[x for x in history(source['executions'])if x.get('nm')in wanted]
 for rec in source.get('experience',[]):
  e=rec.get('payload',rec);a=e.get('action',{})
  if a.get('kind')=='price_change':
   for nm in a.get('nm_ids',[]):
    if nm in wanted:events.append(dict(nm=nm,kind='price',at=e.get('started_at')))
 result=dict(status='complete',observed_at=stamp(),fresh_receipt=ROOT+':collection',rows=[dict(campaign_id=cp['id'],row=r)for cp in out['campaigns']for r in cp.get('focus',[])if r['nm']in wanted],details=details,events=events,wb_writes=0,telegram_calls=0,ledger_writes=0)
 c.put(ROOT+':assessment',result);print(json.dumps(dict(status='complete',rows=len(result['rows']),wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
