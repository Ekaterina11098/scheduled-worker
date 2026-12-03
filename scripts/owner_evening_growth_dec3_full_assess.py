"""Read-only cached whole cabinet growth assessment and one official funnel read."""
import copy,json,math,requests
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,stamp
from china_wb_evidence import Reports,FUNNEL
from china_advertising_v2 import build,history
from china_advertising_decision_contract import normalize,finalize,changed_day
ROOT='china_agent:owner_evening_growth:2026-12-03:v1'
def main():
 c=Cache();e=c.get(ROOT+':collection');assert e and e.get('statistics') and e.get('msk') and e.get('guangzhou')
 original=requests.sessions.Session.request
 def guard(session,method,url,*a,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/')and(m=='GET'or m=='POST'and u.path.endswith('/telegram_api_cache'))
  assert private or m=='POST'and url==FUNNEL,'Analysis is read-only'
  return original(session,method,url,*a,**kw)
 requests.sessions.Session.request=guard
 class IO:
  def get(self,k):return c.get(k)
  def save(self,k,v):return c.put(k,v)
  def db(self,m,t,params=None,body=None,prefer=None):
   assert t=='telegram_api_cache';return c.req(m,params,body,prefer)
 body=dict(selectedPeriod={'start':'2026-12-03','end':'2026-12-03'},pastPeriod={'start':'2026-12-02','end':'2026-12-02'},nmIds=[],brandNames=[],subjectIds=[],tagIds=[],skipDeletedNm=False,orderBy={'field':'openCard','mode':'desc'},limit=1000,offset=0)
 funnel=(c.get(ROOT+':funnel')or{}).get('response')or Reports(IO()).request(FUNNEL,body);c.put(ROOT+':funnel',dict(request=body,response=funnel,wb_writes=0,telegram_calls=0))
 s=c.get('china_agent:advertising_midday_source:2026-12-03:v2')or c.get('china_agent:advertising_source:2026-12-03:v2')
 s=copy.deepcopy(s);s.update(period_from='2026-11-26',period_to='2026-12-02',observed_at=e['completed_at'],target_drr_pct=5)
 s['ids']=[x['id']for x in e['campaigns']]
 s['batches']={'fresh':dict(campaigns={'adverts':e['campaigns']},stats=e['statistics'],budgets=e['budgets'])}
 s['catalogue']={'rows':e['goods']};s['config']=e['config']
 reg=c.get('china_agent:verified_campaign_state:v1')or{}
 for k in set(reg.values()):
  r=c.get(k)
  if r and r.get('status')=='verified':s.setdefault('executions',[]).append(r)
 for key in ['china_agent:owner_gz12_margin10:20261203:v1:execution']:
  r=c.get(key)
  if r:s.setdefault('executions',[]).append(r)
 labels={g['nmID']:g for g in e['goods']};sizes={z['sizeID']:g['nmID']for g in e['goods']for z in g['sizes']}
 pubs={}
 for wh,reply in e['stocks'].items():
  for st in reply['stocks']:pubs.setdefault(sizes[st['chrtId']],{}).setdefault(wh,0);pubs[sizes[st['chrtId']]][wh]+=st['amount']
 stores={role:{x['article']:x for x in e[role]['rows']}for role in ('msk','guangzhou')}
 growth=c.get('china_agent:advertising_full_growth:2026-12-03:v1:inputs:midday')or c.get('china_agent:advertising_full_growth:2026-12-03:v1:inputs')
 assert growth and growth.get('economics',{}).get('rows'),'Own buyout economics unavailable'
 s['economics']=copy.deepcopy(growth['economics']);economics=s['economics']['rows']
 for nm,g in labels.items():
  eco=economics.setdefault(str(nm),{});p=g['sizes'][0]['discountedPrice'];stock=pubs.get(nm,{})
  msk=stock.get('2126188',0);gua=sum(v for k,v in stock.items()if k!='2126188')
  role='msk'if msk>0 and gua==0 else'guangzhou'if gua>0 and msk==0 else None
  st=stores.get(role,{}).get(g['vendorCode'],{})
  eco.update(seller_price_cny=p,published_stock=sum(stock.values()),stock_free=st.get('stock',0)-st.get('reserve',0),route=role,price_observed_at=e['goods_observed_at'],stock_observed_at=e['stocks_observed_at'])
  cost=st.get('price',0)/100
  if role=='msk'and cost>0 and isinstance(eco.get('buyout'),(int,float))and isinstance(eco.get('logistics_cny'),(int,float)):
   eco.update(own_cogs_cny=cost,own_cogs_rub=cost*eco.get('fx_rub_per_cny',12.4308),expected_margin_before_ads_cny=eco['buyout']*(p*.72-cost)-eco['logistics_cny']-eco.get('observed_reverse_cost_per_created_order_cny',0))
  else:eco['expected_margin_before_ads_cny']=None
 s['economics']['rows']=economics
 minima={}
 for cid,q in e.get('minimum_quotes',{}).items():
  for n in q.get('bids',[]):
   v=[x['value']for x in n['bids']if x['currency']=='CNY']
   if len(v)==1:minima[cid+':'+str(n['nm_id'])]=v[0]
 bundle=normalize(build(s,minima),s)
 # Restore all comparable full days supplied by the official response.
 bundle['days']=['2026-11-26','2026-11-27','2026-11-28','2026-11-29','2026-11-30','2026-12-01','2026-12-02']
 bundle=normalize(bundle,s)
 bycid={x['id']:x for x in e['campaigns']};stat={x['advertId']:x for x in e['statistics']}
 def metrics(cid,nm,day):
  out=dict(views=0,clicks=0,spend=0,orders=0,amount=0,carts=0)
  for d in stat.get(cid,{}).get('days',[]):
   if d['date'][:10]!=day:continue
   for a in d.get('apps',[]):
    for n in a.get('nms',[]):
     if n['nmId']!=nm:continue
     for k,f in dict(views='views',clicks='clicks',spend='sum',orders='orders',amount='sum_price',carts='atbs').items():out[k]+=n.get(f,0)
  return out
 for cp in bundle['campaigns']:
  state=bycid[cp['id']];present={r['nm']for r in cp.get('focus',[])}
  for n in state.get('nm_settings',[]):
   nm=n['nm_id']
   if nm in present or state['status']!=9 or nm not in labels:continue
   epoch=changed_day(s,state,nm);days=[d for d in bundle['days']if d>epoch]
   mm={k:0 for k in ('spend','views','amount','clicks','orders')}
   for d in days:
    for k in mm:mm[k]+=metrics(cp['id'],nm,d)[k]
   daily=[{k:metrics(cp['id'],nm,d)[k]for k in mm}for d in bundle['days']]
   period={k:sum(r[k]for r in daily)for k in mm}
   cp['focus'].append(dict(nm=nm,article=labels[nm]['vendorCode'],daily=daily,period=period,period_drr=100*period['spend']/period['amount']if period['amount']else None,action=None,decision='Сохранить текущую ставку до проверки.',reason='',done='Текущая проверенная ставка',comparison={'after':mm,'to_days':days},decision_window={'revision':'completed-postchange-economics-v5-current-growth-stock','changed_day':epoch,'days':days,'metrics':mm,'launch_change_day_excluded':True},pending_first_day=not bool(days)))
 screened=[]
 for cp in bundle['campaigns']:
  state=bycid[cp['id']]
  for row in cp.get('focus',[]):
   nm=row['nm'];mem=next((x for x in state['nm_settings']if x['nm_id']==nm),None)
   if not mem:continue
   zone='search'if state['settings']['placements'].get('search')else'recommendations'
   old=mem['bids_kopecks'].get(zone,0);target=old+max(1,round(old*.05));win=row.get('decision_window',{});m=win.get('metrics',{});eco=economics.get(str(nm),{});today=metrics(cp['id'],nm,'2026-12-03')
   candidate=dict(campaign_id=cp['id'],nm_id=nm,article=row['article'],old_minor=old,target_minor=target,placement=zone,today=today,window=win,economics=eco,minimum=minima.get(str(cp['id'])+':'+str(nm)),current_status=state['status'],available_stock=pubs.get(nm,{}),source_action=copy.deepcopy(row.get('action')))
   if m.get('orders',0)>0 and m.get('clicks',0)>0 and m.get('amount',0)>0:
    candidate['scenario_drr']=target*m['clicks']/m['amount']
   else:candidate['scenario_drr']=None
   if today['orders']>0 and today['amount']>0:candidate['today_drr']=100*today['spend']/today['amount']
   if today['orders']>0 or m.get('orders',0)>0:screened.append(candidate)
   # Existing reductions/exclusions take precedence. No same-day completed window is invented.
   if not row.get('action')and state['status']==9 and candidate['scenario_drr']is not None and candidate['scenario_drr']<=5 and eco.get('expected_margin_before_ads_cny')and eco['expected_margin_before_ads_cny']>target/100*m['clicks']/m['orders']and candidate['minimum']is not None and sum(pubs.get(nm,{}).values())>0 and eco.get('stock_free',0)>0:
    ev=copy.deepcopy(eco);ev.update(cabinet='token_3',currency='CNY',source_key=ROOT+':collection',price_cny=eco['seller_price_cny'],decision_days=win.get('days'),metrics=m,minimum_minor=candidate['minimum'],manual_strategy_proposal=True)
    row.update(action=dict(id=str(cp['id'])+':'+str(nm),kind='ad_set_bid',nm_id=nm,article=row['article'],direction='raise',campaign_id=cp['id'],placement=zone,old_minor=old,target_minor=target,growth_evidence=ev),decision='Повысить '+str(old/100)+' → '+str(target/100)+' CNY.')
 result=finalize(None,bundle,s,minima)
 c.put(ROOT+':analysis',dict(status='complete',observed_at=stamp(),screened=screened,contract=result['decision_contract'],directions=result.get('recommendation_directions'),wb_writes=0,telegram_calls=0,ledger_writes=0,source_key=ROOT+':collection',funnel_available=funnel.get('available')))
 print(json.dumps(dict(status='complete',screened=len(screened),wb_writes=0,telegram_calls=0)))
if __name__=='__main__':main()
