"""Shared-contract preview from fresh saved evidence; no API or marketplace changes."""
import copy,json
from china_cloud_cost_control import Cache,stamp
from china_advertising_v2 import build
from china_advertising_decision_contract import finalize
ROOT='china_agent:owner_growth_today:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':decisions'):print('Existing preview');return
 e=c.get(ROOT+':collection');assert e['status']=='complete'
 s=copy.deepcopy(c.get('china_agent:advertising_source:2026-12-05:v2'))
 cps=e['data']['campaigns']['data']
 ids={p['id']for p in cps};stats=[r for r in e['data']['v3']['data']if r['advertId']in ids]
 s.update(ids=sorted(ids),period_from='2026-12-02',period_to='2026-12-04',observed_at=e['observed_at'],batches={'owner':dict(campaigns={'adverts':cps},stats=stats,budgets=e['data']['budgets']['data'])},target_drr_pct=5)
 goods=e['data']['prices']['data'];s['catalogue']=dict(rows=goods,observed_at=e['data']['prices']['observed_at'])
 s.setdefault('executions',[])
 registry=c.get('china_agent:verified_campaign_state:v1')or{}
 for cid in ids:
  rec=c.get(registry.get(str(cid),''))if registry.get(str(cid))else None
  if rec and rec.get('status')=='verified':s['executions'].append(rec)
 for key in ['china_agent:owner_package:2026-12-04:v1:execution','china_agent:owner_final_apply:2026-12-03:v1:execution','china_agent:owner_cpm14_raise:2026-12-04:v1:execution','china_agent:owner_samanta_search:2026-12-04:v3:execution']:
  rec=c.get(key)
  if rec and rec.get('status')=='verified':s['executions'].append(rec)
 changes=list(s.get('verified_composition_changes',[]))
 pricepack=c.get('china_agent:owner_panamas_scarves_apply:2026-12-04:v2:execution')
 if pricepack and pricepack.get('status')=='verified':
  changes += [dict(cid=None,nm=r['nm_id'],kind='price',at=pricepack['verified_at'],text='Verified owner price change')for r in pricepack['price_items']if r['status']=='verified']
 for key,nm in [('china_agent:owner_scarf22_clearance:2026-12-05:v1:execution',1560345286),('china_agent:owner_scarf21_price:2026-12-05:v1:execution',1560345285)]:
  rec=c.get(key)
  if rec and rec.get('status')=='verified':changes.append(dict(cid=None,nm=nm,kind='price',at=rec['verified_at'],text='Verified owner price change'))
 s['verified_composition_changes']=changes
 econ=copy.deepcopy(s['economics']);new=e['data']['economics']['data']
 mapping={sz['sizeID']:g['nmID']for g in goods for sz in g['sizes']};pub={str(nm):0 for nm in mapping.values()}
 for wh in(2126188,2373413):
  for r in e['data']['stock_'+str(wh)]['data']['stocks']:pub[str(mapping[r['chrtId']])]+=r['amount']
 for nm,m in new['rows'].items():
  if nm=='1473245494':continue
  if m.get('model_unavailable'):
   prior=econ.get('rows',{}).get(nm,{})
   if prior.get('warehouse_role')=='guangzhou'and prior.get('seller_price_cny')==m.get('seller_price_cny'):continue
  econ['rows'][nm]=m
  econ['rows'][nm].update(published_stock=pub[nm],published_stock_observed_at=e['observed_at'])
 econ['missing'].update(new['missing'])
 s['economics']=econ
 pp=dict(rows=[dict(nm_id=g['nmID'],article=g['vendorCode'],currency='CNY',seller_price=g['sizes'][0]['discountedPrice'])for g in goods],observed_at=e['data']['prices']['observed_at'])
 full=s.get('full_growth_inputs')or{}
 full.update(prices=pp,stock=e['data']['msk']['data'],own=new['own'],published_stock=dict(amounts=pub,observed_at=e['observed_at'],missing_nm_ids=[],availability_scope='requested_FBS_warehouses_only'))
 s['full_growth_inputs']=full

 from china_advertising_full_growth import proposed_actions,addition_actions
 from china_advertising_growth import merge
 from china_growth_placements import placement_candidates
 import os,time,requests
 v=s['full_growth_inputs'];v.update(campaigns=cps,budgets=e['data']['budgets']['data'],observed_at=e['observed_at'],economics=econ,own=new['own'],catalogue=s['catalogue'],screened_nm_ids=sorted(int(g['nmID'])for g in goods))
 # Read today's full funnel through the existing official read-only report adapter.
 from china_wb_evidence import Reports
 class Work:
  def get(self,k):return c.get(k)
  def save(self,k,p):return c.put(k,p)
  def db(self,method,table,params=None,body=None,prefer=None):
   assert table=='telegram_api_cache'and method in('GET','POST')
   return c.req(method,params,body,prefer)
 try:
  f=Reports(Work()).funnel('2026-12-05','2026-12-05');c.put(ROOT+':funnel_today',f)
 except Exception as ex:c.put(ROOT+':funnel_today',dict(status='unavailable',reason=str(ex)[:180]))
 # Refresh exact CPC minimum quotes for the current full membership before ready proposals.
 v['minimums']={};quote_errors={};minima={}
 active=[cp for cp in cps if cp['status']==9 and cp['settings']['payment_type']=='cpc']
 for cp in active:
  cid=cp['id'];ns=[n['nm_id']for n in cp['nm_settings']];zone='search'if cp['settings']['placements']['search']else'recommendation'
  try:
   r=requests.post('https://advert-api.wildberries.ru/api/advert/v1/bids/min',json=dict(advert_id=cid,nm_ids=ns,payment_type='cpc',placement_types=[zone]),headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55);assert r.ok,'HTTP '+str(r.status_code)
   q=r.json();v['minimums'][str(cid)]=q
   for row in q['bids']:
    vals=[b['value']for b in row['bids']if b['currency']=='CNY'and b['type']==zone]
    if len(vals)==1:minima[str(cid)+':'+str(row['nm_id'])]=vals[0]
  except Exception as ex:quote_errors[str(cid)]=str(ex)[:100]
  c.put(ROOT+':quote_progress',dict(minimums=v['minimums'],errors=quote_errors,observed_at=stamp()))
  time.sleep(13)
 v['addition_candidates']=placement_candidates(s,v)
 c.put(ROOT+':source_preview',s)
 bundle=build(s,minima);actions,unready=proposed_actions(s);bundle=merge(bundle,actions)
 # No new placement becomes ready from an old quote; retain the shortlist for exact subsequent reads.
 s['addition_bid_quotes']={};s['addition_scan']=dict(status='partial',period_from='2026-11-05',period_to='2026-12-04',candidate_ids=[r['nm_id']for r in v['addition_candidates']])
 bundle['decision_conflict_policy']='withhold_unconfirmed_sku'
 out=finalize(None,bundle,s,minima)
 assert c.create(ROOT+':decisions',dict(status='analysis_only',bundle=out,observed_at=e['observed_at'],shared_contract=True,wb_writes=0,telegram_calls=0,quote_errors=quote_errors,source_key=ROOT+':collection',growth_unready=unready,addition_candidates=v['addition_candidates']))
 print(json.dumps(dict(status='analysis_only',campaigns=len(out['campaigns']),raises=len(actions),addition_candidates=len(v['addition_candidates']),wb_writes=0)))
if __name__=='__main__':main()
