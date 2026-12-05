"""Shared-contract preview from fresh saved evidence; no API or marketplace changes."""
import copy,json
from china_cloud_cost_control import Cache,stamp
from china_advertising_v2 import build
from china_advertising_decision_contract import finalize
ROOT='china_agent:owner_budget_review:2026-12-05:v1'
EVIDENCE='china_agent:owner_all_high_drr:2026-12-05:v2'
def main():
 c=Cache()
 if c.get(ROOT+':decisions_v2'):print('Existing preview');return
 e=c.get(EVIDENCE+':collection');assert e['status']=='complete'
 fresh=c.get(ROOT+':collection');assert fresh['status']=='complete'
 s=copy.deepcopy(c.get('china_agent:advertising_source:2026-12-05:v2'))
 cps=fresh['campaigns']
 ids={p['id']for p in cps};stats=[r for r in e['data']['v3']['data']if r['advertId']in ids]
 s.update(ids=sorted(ids),period_from='2026-12-02',period_to='2026-12-04',observed_at=fresh['observed_at'],current_state_observed_at=fresh['observed_at'],budget_balance_observed_at_iso=fresh['observed_at'],batches={'owner':dict(campaigns={'adverts':cps},stats=stats,budgets=fresh['budgets'])},target_drr_pct=5)
 for st in stats:st['days']=[d for d in st.get('days',[])if d['date'][:10]>='2026-12-02']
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
 prices0={r['nm_id']:r for r in full['prices']['rows']};prices0.update({r['nm_id']:r for r in pp['rows']});pp['rows']=list(prices0.values())
 stock0=copy.deepcopy(full['stock']);sr={r['article']:r for r in stock0['rows']};sr.update({r['article']:r for r in e['data']['msk']['data']['rows']});stock0['rows']=list(sr.values())
 pub0=copy.deepcopy(full.get('published_stock',{}));pub0.setdefault('amounts',{}).update(pub)
 full.update(prices=pp,stock=stock0,own=new['own'],published_stock=pub0)
 s['full_growth_inputs']=full
 minima={}
 for cid,q in e['data']['minima']['data']['quotes'].items():
  for r in q['bids']:
   vals=[b['value']for b in r['bids']if b['currency']=='CNY']
   if len(vals)==1:minima[cid+':'+str(r['nm_id'])]=vals[0]
 bundle=build(s,minima);bundle['decision_conflict_policy']='withhold_unconfirmed_sku'
 out=finalize(None,bundle,s,minima)
 assert c.create(ROOT+':decisions_v2',dict(status='analysis_only',bundle=out,observed_at=e['observed_at'],price_history_correction=True,shared_contract=True,wb_writes=0,telegram_calls=0,source_key=ROOT+':collection'))
 print(json.dumps(dict(status='analysis_only',campaigns=len(out['campaigns']),wb_writes=0)))
if __name__=='__main__':main()
