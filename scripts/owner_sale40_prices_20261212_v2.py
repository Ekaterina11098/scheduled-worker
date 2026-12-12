"""One owner-approved exact price batch; no advertising, Telegram or scheduled work."""
import os,json,time,hashlib
from decimal import Decimal as D
from datetime import datetime,timezone
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:owner_sale40_prices:2026-12-12:v2'
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();w=WB();a=c.get(ROOT+':approval')
 assert a and a.get('status')=='approved' and a.get('execution_authorized') is True and a.get('actor_user_id')==5122667182 and a.get('source_channel')=='codex' and a.get('cabinet')=='token_3'
 assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 ss=a['selections'];assert len(ss)==34 and len({s['nm'] for s in ss})==34 and digest(ss)==os.environ['SCOPE_SHA256']
 assert not {s['article'].split('-')[0] for s in ss}.intersection({'119','253','023','133','204','80'})
 validate_identity(c,w)
 if c.get(ROOT+':execution'):print('Existing execution preserved; no replay');return
 assert c.create(ROOT+':lease',dict(started_at=stamp(),run_id=os.environ['GITHUB_RUN_ID']))
 e=dict(status='preflight',approval_key=ROOT+':approval',run_id=os.environ['GITHUB_RUN_ID'],started_at=stamp(),items=[],wb_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',e)
 def api(path,method='GET',body=None):
  assert method=='GET' or method=='POST' and path=='/api/v2/upload/task'
  time.sleep(1)
  r=requests.request(method,'https://discounts-prices-api.wildberries.ru'+path,headers={'Authorization':w.token},json=body,timeout=(10,45),allow_redirects=False)
  if not r.ok:raise RuntimeError('WB price HTTP '+str(r.status_code)+'; retry-after '+str(r.headers.get('Retry-After','')))
  j=r.json();assert not j.get('error'),'WB price error';return j['data']
 def catalogue():
  out={}
  for offset in range(0,10000,1000):
   rs=api('/api/v2/list/goods/filter?limit=1000&offset='+str(offset))['listGoods']
   for g in rs:
    assert str(g['nmID']) not in out;out[str(g['nmID'])]=g
   if len(rs)<1000:return out
  raise RuntimeError('Price catalogue incomplete')
 try:
  before=catalogue();e['prices_observed_at']=stamp()
  excluded={str(n):before[str(n)] for n in a['excluded_nm_ids']};e['excluded_before']=excluded
  msbase='https://api.moysklad.ru/api/remap/1.2'
  ms={'rows':[]};total=None
  for offset in range(0,20000,1000):
   mr=requests.get(msbase+'/report/stock/all',params={'filter':'store='+msbase+'/entity/store/'+a['warehouse_id']+';stockMode=all;quantityMode=all','limit':1000,'offset':offset},headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'},timeout=(10,50),allow_redirects=False)
   assert mr.ok,'MoySklad stock HTTP '+str(mr.status_code)
   page=mr.json();part=page.get('rows');size=page.get('meta',{}).get('size')
   assert isinstance(part,list) and type(size) is int and size>=0,'Stock page metadata incomplete'
   assert total is None or total==size,'Stock coverage changed during read'
   total=size;ms['rows']+=part
   if len(ms['rows'])==total:break
   assert part and len(part)==1000 and len(ms['rows'])<total,'Stock page incomplete'
   time.sleep(.5)
  assert len(ms['rows'])==total,'Stock coverage incomplete'
  e['stock_report_count']=total
  e['stock_observed_at']=stamp()
  for s in ss:
   g=before[str(s['nm'])];assert g['nmID']==s['nm'] and g['vendorCode']==s['article'] and g['currencyIsoCode4217']=='CNY' and g.get('editableSizePrice') is False
   zs=g['sizes'];assert zs and len({str(z['price']) for z in zs})==1 and len({str(z['discountedPrice']) for z in zs})==1
   msrows=[r for r in ms['rows'] if str(r.get('article','')).casefold()==s['article'].casefold()];assert len(msrows)==1,'Ambiguous MS stock'
   st=msrows[0];assert isinstance(st.get('stock'),(int,float)) and isinstance(st.get('reserve'),(int,float));free=st['stock']-st['reserve']
   item=dict(selection=s,before=g,stock_free=free,status='ready')
   if free<=0:item['status']='skipped_zero_free_stock';e['items'].append(item);continue
   cur=D(str(zs[0]['discountedPrice']));target=D(str(s['target']))
   if cur==target:item['status']='already_at_target';e['items'].append(item);continue
   assert cur==D(str(s['current'])) and D(str(zs[0]['price']))==D(str(s['base'])) and g['discount']==s['discount'],'Price changed since approved preview'
   assert target<cur and target>=cur*D('.849'),'Cut outside owner-moderate scope'
   assert D(s['new_base'])*D(100-s['new_discount'])/100==target
   lock=c.get('china_agent:price_write_lock:v1:'+str(s['nm'])) or {};assert lock.get('status') not in ['submitting','submitted','uncertain'],'Unresolved prior price write'
   item['request']=dict(nmID=s['nm'],price=s['new_base'],discount=s['new_discount']);e['items'].append(item)
  e['preflight_at']=stamp();save()
  body={'data':[x['request'] for x in e['items'] if x.get('request')]}
  if body['data']:
   for x in e['items']:
    if x.get('request'):c.put('china_agent:price_write_lock:v1:'+str(x['selection']['nm']),dict(execution=ROOT+':execution',status='submitting',created_at=stamp()))
   e.update(status='submitting',price_request=body,submitted_at=stamp());save()
   try:
    r=api('/api/v2/upload/task','POST',body);assert type(r.get('id')) is int
    e.update(status='submitted',upload_id=r['id'],upload_response=r,wb_writes=1);save()
   except Exception:
    e.update(status='uncertain',reason='Upload outcome uncertain; replay prohibited');save();raise
   for _ in range(12):
    state=api('/api/v2/history/tasks?uploadID='+str(e['upload_id']));assert state.get('uploadID')==e['upload_id'];e['upload_state']=state;save()
    if state.get('status') in [3,4,5,6]:break
    time.sleep(5)
   assert state.get('status') in [3,5],'Upload not successful yet; no second write'
   e['upload_goods']=api('/api/v2/history/goods/task?uploadID='+str(e['upload_id'])+'&limit=1000&offset=0');save()
  after=catalogue()
  for x in e['items']:
   if x['status']=='skipped_zero_free_stock':continue
   s=x['selection'];g=after[str(s['nm'])];good=g.get('vendorCode')==s['article'] and g.get('currencyIsoCode4217')=='CNY' and g.get('clubDiscount')==x['before'].get('clubDiscount') and g.get('sizes') and all(D(str(z['discountedPrice']))==D(str(s['target'])) for z in g['sizes'])
   if x.get('request'):good=good and g['discount']==s['new_discount'] and all(D(str(z['price']))==D(s['new_base']) for z in g['sizes'])
   x['readback']=g;x['status']='verified' if good else 'unverified'
   if x.get('request'):c.put('china_agent:price_write_lock:v1:'+str(s['nm']),dict(execution=ROOT+':execution',status='done' if good else 'uncertain',upload_id=e.get('upload_id'),readback=g))
  e['excluded_after']={n:after[n] for n in excluded};e['excluded_unchanged']=e['excluded_after']==excluded
  e['verified_count']=sum(x['status']=='verified' for x in e['items']);e['skipped_zero_count']=sum(x['status']=='skipped_zero_free_stock' for x in e['items'])
  e.update(status='prices_verified_promos_pending' if e['verified_count']+e['skipped_zero_count']==len(ss) and e['excluded_unchanged'] else 'partial',verified_at=stamp());save()
  c.put('china_agent:prices:v1',dict(cabinet='token_3',observed_at=stamp(),rows=list(after.values()),source='owner_sale40_verified_readback',execution_key=ROOT+':execution'))
  c.put('china_agent:price_execution:v1:'+ROOT,dict(status='done' if e['status']=='prices_verified_promos_pending' else 'uncertain',approval_key=ROOT+':approval',created_at=e['started_at'],completed_at=stamp(),items=e['items'],upload_id=e.get('upload_id'),source='owner_codex_sale40'))
  print(json.dumps({k:e.get(k) for k in ['status','verified_count','skipped_zero_count','excluded_unchanged','wb_writes','telegram_calls']}))
 except Exception as ex:
  e['error']=str(ex)[:250] if isinstance(ex,(AssertionError,RuntimeError,KeyError)) else type(ex).__name__;e['failed_at']=stamp()
  if e['status']=='preflight':e['status']='blocked_before_write'
  save();print(json.dumps(dict(status=e['status'],error=e['error'],wb_writes=e['wb_writes'])));raise SystemExit(1)
if __name__=='__main__':main()

