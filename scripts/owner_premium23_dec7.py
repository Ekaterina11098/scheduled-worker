"""Apply the owner-approved dated price package; preserve discounts, excluded items and ads."""
import copy,hashlib,json,os,time
from datetime import datetime,timezone,timedelta
from decimal import Decimal as D
from urllib.parse import urlparse
import requests
import china_price_apply as prices
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_premium23:2026-12-07:v1'


def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 assert prices.day()=='2026-12-07','Dated instruction expired'
 c=Cache();auth=c.get(ROOT+':approval')or{}
 SCOPE=[(i['nm_id'],i['article'],i['current_cny'],i['target_cny'],i['old_base'],i['base_cny'],i['seller_discount'])for i in auth['items']]
 expected=[dict(nm_id=n,article=a,current_cny=o,target_cny=t,old_base=b,base_cny=new,seller_discount=disc)for n,a,o,t,b,new,disc in SCOPE]
 def authority():
  assert c.get(ROOT+':approval')==auth and auth.get('status')=='approved' and auth.get('owner_id')==5122667182 and auth.get('source_channel')=='codex' and auth.get('items')==expected
  assert auth.get('exact_target_override_5pct_cap') is True and auth.get('preserve_discounts') is True
  assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority()
 prior=c.get(ROOT+':execution')
 if prior:print(json.dumps(dict(status=prior['status'],existing=True,execution_key=ROOT+':execution')));return
 e=dict(status='preflight',approval_key=ROOT+':approval',created_at=stamp(),wb_writes=0,advertising_writes=0,stock_writes=0,moysklad_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;allowed={n:dict(nmID=n,price=new,discount=disc)for n,_,_,_,_,new,disc in SCOPE};submitted=False
 def guard(session,method,url,*args,**kw):
  nonlocal submitted
  u=urlparse(url);m=method.upper();body=kw.get('json')
  if u.hostname==urlparse(os.environ['SUPABASE_URL']).hostname:ok=u.path.startswith('/rest/v1/') and m in('GET','POST','PATCH')
  elif u.hostname=='api.moysklad.ru':ok=m=='GET' and u.path in('/api/remap/1.2/entity/store','/api/remap/1.2/entity/product','/api/remap/1.2/entity/currency','/api/remap/1.2/report/stock/all')
  elif u.hostname=='marketplace-api.wildberries.ru':ok=m=='POST' and u.path=='/api/v3/stocks/2126188' and set(body)=={'chrtIds'} and set(body['chrtIds'])==set(e['chrt_ids'])
  elif u.hostname=='discounts-prices-api.wildberries.ru':
   ok=m=='GET' and u.path in('/ping','/api/v2/list/goods/filter','/api/v2/history/tasks','/api/v2/history/goods/task')
   if m=='POST':
    ok=u.path=='/api/v2/upload/task' and isinstance(body,dict) and set(body)=={'data'} and 1<=len(body['data'])<=len(SCOPE) and len({r['nmID']for r in body['data']})==len(body['data']) and all(allowed.get(r['nmID'])==r for r in body['data'])
    assert ok and not submitted,'Only one exact absolute-price upload permitted';authority();submitted=True;e.update(submitted_at=stamp(),submitted_body=body);save()
  else:ok=False
  assert ok,'Endpoint outside approved-price scope';return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 class OwnerIO(prices.IO):
  def __init__(self):
   os.environ.setdefault('CHINA_TELEGRAM_BOT_TOKEN','');super().__init__()
  def validate(self,a):authority();assert a['owner_approval_key']==ROOT+':approval' and a['selections']==self.selections
  def tg(self,*args,**kwargs):raise RuntimeError('No Telegram in this scope')
 def exact_plan(s,p):
  authority();it=next(i for i in expected if str(i['nm_id'])==s['nm_id'])
  assert p['nmID']==it['nm_id'] and p['vendorCode']==it['article'] and p['currencyIsoCode4217']=='CNY' and p['editableSizePrice'] is False
  assert p['discount']==it['seller_discount']==s['seller_discount'] and p.get('clubDiscount')==s['club_discount']
  assert p['sizes'] and len({D(str(z['discountedPrice']))for z in p['sizes']})==1 and len({D(str(z['price']))for z in p['sizes']})==1
  current=D(str(p['sizes'][0]['discountedPrice']));target=D(it['target_cny'])
  if current==target:return None
  assert current==D(it['current_cny']) and D(str(p['sizes'][0]['price']))==D(it['old_base']),'Fresh price changed; no stale/repeated cut'
  assert D(it['base_cny'])*D(100-it['seller_discount'])/100==target
  return allowed[it['nm_id']]
 prices.plan=exact_plan;io=OwnerIO()
 try:
  validate_identity(c,WB());io.capability();before=io.prices([n for n,*_ in SCOPE]+auth['excluded_nm_ids']);e['before']=before
  excluded_before={str(n):copy.deepcopy(before[str(n)]) for n in auth['excluded_nm_ids']}
  stocks=read_stock([a for _,a,*_ in SCOPE],'msk');e['stock_preflight']=stocks
  assert stocks.get('coverage_complete') is True
  e['chrt_ids']=sorted({z['sizeID']for g in before.values()for z in g['sizes']})
  r=requests.post('https://marketplace-api.wildberries.ru/api/v3/stocks/2126188',json={'chrtIds':e['chrt_ids']},headers={'Authorization':io.token},timeout=45)
  assert r.ok,'Published stock unavailable';pub=r.json();e['published_preflight']=pub;pubmap={int(z['chrtId']):z['amount']for z in pub['stocks']}
  source=c.get(auth['source_key']);assert source['status']=='complete';e['models']={}
  selections=[];already=[]
  for it in expected:
   n=str(it['nm_id']);p=before[n];st=next(z for z in stocks['rows']if z['article'].casefold()==it['article'].casefold())
   assert st['stock']-st['reserve']>0 and all(pubmap.get(z['sizeID'],0)>0 for z in p['sizes']),'Availability changed'
   assert stocks['cost_currency']=='CNY'and st['price']>0
   base=source['full_growth_inputs']['economics']['rows'][n];assert base['period_to']>='2026-12-06'
   q=auth['scenario_buyout'];cost=st['price']/100;target=float(it['target_cny'])
   profit=q*(target*(1-(base['commission_pct']+base['tax_pct']+base['payment_reserve_pct'])/100)-cost)-base['logistics_cny']-.05*target
   assert q==.4 and profit/(q*target)>=.10,'Fresh scenario margin below10pct: '+it['article']
   e['models'][n]=dict(price=target,cogs=cost,scenario_buyout=q,scenario_not_actual=True,profit_at_drr5=profit,preliminary=True,historical_logistics=True)
   s=dict(nm_id=n,article=it['article'],current_cny=it['current_cny'],target_cny=it['target_cny'],base_cny=str(p['sizes'][0]['price']),seller_discount=p['discount'],club_discount=p.get('clubDiscount'),action='Снижение')
   body=exact_plan(s,p)
   if body:selections.append(s)
   else:already.append(s)
  e.update(preflight_verified_at=stamp(),already=already,items=selections,status='prepared');save()
  result=None;ek=None
  if selections:
   io.selections=selections;h=hashlib.sha256(json.dumps(selections,ensure_ascii=False,sort_keys=True).encode()).hexdigest();ak=prices.PREFIX+'-1004342917488:0:5122667182:'+h;ek='china_agent:price_execution:v1:'+ak[len(prices.PREFIX):]
   a=dict(schema_version=2,execution_authorized=True,execution_policy=prices.POLICY,approval_policy='all_current_human_group_members',decision='approved_recommendation',chat_id=-1004342917488,bot_id=8780468043,report_job_id=0,report_date=prices.day(),actor_user_id=5122667182,created_at=stamp(),selections=selections,owner_approval_key=ROOT+':approval',telegram_notifications=False)
   assert io.create(ak,a),'Existing standard approval; no replay';e.update(status='running',standard_execution_key=ek);save()
   result=prices.process(io,ak,polls=14);e['standard_result']=result;e['wb_writes']=int(bool(result.get('upload_id')));save()
   assert result['status']=='done' and all(z['status']in('applied','already_at_target')for z in result['items']),'WB not fully verified; readback only'
  after=io.prices([n for n,*_ in SCOPE]+auth['excluded_nm_ids']);time.sleep(2);second=io.prices([n for n,*_ in SCOPE]+auth['excluded_nm_ids']);at=stamp()
  for n,p in excluded_before.items():
   assert after[n]==p and second[n]==p,'Excluded price changed: '+n
  e['excluded_verified_unchanged']=excluded_before
  for it in expected:
   n=str(it['nm_id'])
   for snap in(after,second):
    p=snap[n];assert p['vendorCode']==it['article'] and p['currencyIsoCode4217']=='CNY' and p['discount']==it['seller_discount'] and p.get('clubDiscount')==before[n].get('clubDiscount')
    assert all(D(str(z['discountedPrice']))==D(it['target_cny']) and D(str(z['price']))==D(it['base_cny'])for z in p['sizes'])
   if any(s['nm_id']==n for s in selections):
    from china_experiment_journal import receipt_changes
    key=ROOT+':item:'+n;rec=dict(status='verified',kind='price_change',cabinet='token_3',before=before[n],after=second[n],submitted_at=e['submitted_at'],verified_at=at,approval_key=ROOT+':approval',price_execution_key=ek,canonical_execution_key=ROOT+':execution',telegram_allowed=False)
    assert c.create(key,rec);assert receipt_changes(key,rec)
  snap=c.get('china_agent:prices:v1')or{};merged={str(g['nmID']):g for g in snap.get('rows',[])};merged.update(second);snap.update(rows=list(merged.values()),cabinet='token_3',observed_at=at,source='owner_premium23_verified',execution_key=ROOT+':execution');c.put('china_agent:prices:v1',snap)
  c.create(ROOT+':tracking',dict(status='active',items=expected,canonical_execution_key=ROOT+':execution',first_complete_msk_day='2026-12-08',first_early_review_msk_day='2026-12-09',existing_hourly_collection=True,new_monitor=False,auto_revert_authorized=False,price_test_keep_bids=True,fur_ads_must_not_resume=True))
  e.update(status='verified',after=second,verified_at=at,changed=len(selections),already_at_target=len(already),discounts_unchanged=True,advertising_writes=0);save()
  print(json.dumps({k:e[k]for k in('status','changed','already_at_target','wb_writes','verified_at','discounts_unchanged','advertising_writes','telegram_calls')}))
 except Exception as ex:
  e.update(status='needs_readback'if submitted else'blocked',reason=type(ex).__name__+': '+str(ex)[:220]);save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()

