"""Exact owner-approved37/23 additions at18minor, after published stock; no prices/budgets/TG."""
import copy,json,os,time
from datetime import datetime,timezone
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
from china_moysklad_read import read_stock
ROOT='china_agent:owner_fur37_23_add:2026-12-01:v1'
SPECS=[dict(campaign_id=40945502,nm_id=1560345288,article='37-FurManizhka-dbrown',subject_id=756,target_minor=18),dict(campaign_id=40964981,nm_id=1560345287,article='23-FurBigScarf-white',subject_id=57,target_minor=18)]
CIDS=[40945502,40964981]
def project(c):return {k:copy.deepcopy(c[k])for k in('id','status','currency','bid_type','settings')}|dict(nm_settings=sorted(copy.deepcopy(c['nm_settings']),key=lambda n:n['nm_id']))
def member(c,nm):return next((r for r in c['nm_settings']if r['nm_id']==nm),None)
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();auth=c.get(ROOT+':approval')or{}
 def authority():
  assert c.get(ROOT+':approval')==auth and auth.get('status')=='approved' and auth.get('owner_id')==5122667182 and auth.get('scope')==SPECS
  assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority();old=c.get(ROOT+':execution')
 if old:print(json.dumps(dict(status=old['status'],existing=True)));return
 validate_identity(c,WB());e=dict(status='preflight',approval_key=ROOT+':approval',items=[],steps={},created_at=stamp(),wb_writes=0,price_writes=0,budget_writes=0,stock_writes=0,telegram_calls=0);assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 permitted=None
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru'):
  nonlocal permitted
  reads=method=='GET' and ((host=='advert-api.wildberries.ru'and path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config'))or(host=='discounts-prices-api.wildberries.ru'and path=='/api/v2/list/goods/filter'))or method=='POST'and((host=='advert-api.wildberries.ru'and path in('/api/advert/v1/bids/min','/api/advert/v2/budget'))or(host=='marketplace-api.wildberries.ru'and path=='/api/v3/stocks/2126188'))
  if method=='PATCH':
   assert host=='advert-api.wildberries.ru' and permitted==(path,body);authority();permitted=None;e['wb_writes']+=1;save()
  else:assert reads,'Read scope'
  time.sleep(1)
  r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,50))
  if not r.ok:raise ValueError(path+' HTTP '+str(r.status_code))
  return r.json()if r.content else None
 def campaigns(ids):
  rows=api('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids))})['adverts'];assert {r['id']for r in rows}==set(ids);return {str(r['id']):r for r in rows}
 def quote(cid,nm):
  j=api('POST','/api/advert/v1/bids/min',dict(advert_id=cid,nm_ids=[nm],payment_type='cpc',placement_types=['recommendation']));rows=[b['value']for n in j['bids']if n['nm_id']==nm for b in n['bids']if b['type']=='recommendation'and b['currency']=='CNY'];assert len(rows)==1;return rows[0]
 def submit(label,path,body,before):
  nonlocal permitted
  key=ROOT+':step:'+label;step=dict(status='submitting',before=before,request=dict(method='PATCH',path=path,body=body),submitted_at=stamp());assert c.create(key,step),'Existing step; no replay';e['steps'][label]=key;save();permitted=(path,body)
  try:step.update(response=api('PATCH',path,body),status='accepted');c.put(key,step)
  except Exception:step['status']='uncertain';c.put(key,step);raise
  return key,step
 def membership(before,after,s):
  b,a=project(before),project(after);bn={n['nm_id']:n for n in b.pop('nm_settings')};an={n['nm_id']:n for n in a.pop('nm_settings')};nm=s['nm_id']
  return b==a and set(an)==set(bn)|{nm} and all(an[k]==v for k,v in bn.items()) and an[nm]['subject']['id']==s['subject_id'] and an[nm]['bids_kopecks']['search']==0
 try:
  cat=api('GET','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in cat.get('adverts',[])if a['status']in(9,11)for v in a.get('advert_list',[])}|set(CIDS));allc=campaigns(ids);cs={str(cid):allc[str(cid)]for cid in CIDS};e['before']=copy.deepcopy(cs)
  ps={}
  for offset in range(0,4000,1000):
   page=api('GET','/api/v2/list/goods/filter',params=dict(limit=1000,offset=offset),host='discounts-prices-api.wildberries.ru')['data']['listGoods'];ps.update({str(g['nmID']):g for g in page if g['nmID']in{s['nm_id']for s in SPECS}})
   if len(page)<1000:break
  assert len(ps)==2;e['prices_before']=ps;chars=[z['sizeID']for g in ps.values()for z in g['sizes']]
  raw=api('POST','/api/v3/stocks/2126188',{'chrtIds':chars},host='marketplace-api.wildberries.ru');pub={z['chrtId']:z['amount']for z in raw['stocks']};e['published_stock']=raw
  stock=read_stock([s['article']for s in SPECS],'msk');assert stock['coverage_complete']and stock['cost_currency']=='CNY';e['stock_preflight']=stock;sm={z['article'].casefold():z for z in stock['rows']}
  config=api('GET','/api/advert/v1/config');assert config['currency']=='CNY';e['config']=config
  cashraw=api('POST','/api/advert/v2/budget',{'advertIds':CIDS});cash={z['advertId']:z['total']for z in cashraw['adverts']};e['budgets_readonly']=cashraw
  source=c.get(ROOT+':basis');assert source
  for s in SPECS:
   item=dict(s,status='preflight');e['items'].append(item)
   try:
    cid=s['campaign_id'];nm=s['nm_id'];cp=cs[str(cid)];g=ps[str(nm)];st=sm[s['article'].casefold()];b=source[str(nm)]
    assert cp['status']==9 and cp['currency']=='CNY'and cp['bid_type']=='manual'and cp['settings']['payment_type']=='cpc'and cp['settings']['placements']==dict(search=False,recommendations=True),'Campaign route/state changed'
    assert cash[cid]>0,'No campaign balance; no funding authorized'
    assert g['vendorCode'].casefold()==s['article'].casefold()and g['currencyIsoCode4217']=='CNY'
    amount=sum(pub[z['sizeID']]for z in g['sizes']);item['published_stock']=amount
    if amount<=0:item.update(status='approved_pending_stock',reason='Остаток ещё не опубликован на WB');continue
    assert st['stock']-st['reserve']>0 and st['price']>0,'No free MSK stock/cost'
    pp={z['discountedPrice']for z in g['sizes']};assert len(pp)==1;price=next(iter(pp));assert price==b['price'],'Price changed since proposal'
    margin=b['buyout']*(price*b['net']-st['price']/100)-b['logistics']-b['reverse'];assert margin-price*.08>0,'Fresh economics cannot support8%trial'
    assert 18%config['cpcStep']==0 and 18<=config['cpcMaxBid']
    n=member(cp,nm)
    if n:assert n['bids_kopecks']['recommendations']==18;minimum=quote(cid,nm);item['status']='already_done'
    else:
     assert not any(member(v,nm)for v in allc.values()if v['status']==9),'Already present in another active RK'
     assert cp.get('restrictions',{}).get('can_change_nms')and len(cp['nm_settings'])<50
     assert {z['subject']['id']for z in cp['nm_settings']}=={s['subject_id']};peer=cp['nm_settings'][0]['nm_id'];minimum=quote(cid,peer);item.update(status='ready',peer_nm_id=peer)
    assert minimum<=18,'Minimum exceeds approved18minor'
    item.update(preadd_minimum_minor=minimum,price_cny=price,cogs_cny=st['price']/100,buyout=b['buyout'],sample=b['sample'],margin_before_ads_cny=margin,profit_at8_cny=margin-price*.08,preflight_at=stamp())
   except(AssertionError,ValueError,KeyError)as ex:item.update(status='blocked',reason=str(ex)or type(ex).__name__)
   finally:save()
  e['preflight_completed_at']=stamp();save()
  for item in e['items']:
   if item['status']!='ready':continue
   cid=item['campaign_id'];nm=item['nm_id'];before=cs[str(cid)];actual=campaigns([cid])[str(cid)];assert project(before)==project(actual),'Concurrent campaign change'
   body={'nms':[{'advert_id':cid,'nms':{'add':[nm],'delete':[]}}]};key,step=submit('add:'+str(nm),'/adv/v0/auction/nms',body,before)
   for delay in(0,3,5,8):
    if delay:time.sleep(delay)
    after=campaigns([cid])[str(cid)]
    if membership(before,after,item):break
   else:raise ValueError('Membership not verified; no repeated add')
   exact=quote(cid,nm);item['exact_minimum_minor']=exact
   if exact>18:
    k,undo=submit('undo:'+str(nm),'/adv/v0/auction/nms',{'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[nm]}}]},after);back=campaigns([cid])[str(cid)];assert project(back)==project(before);undo.update(status='verified',after=back);c.put(k,undo);cs[str(cid)]=back;item.update(status='blocked',reason='Exact minimum above18; addition reversed');save();continue
   if member(after,nm)['bids_kopecks']['recommendations']!=18:
    target=project(after);member(target,nm)['bids_kopecks']['recommendations']=18
    bk,bs=submit('bid:'+str(nm),'/api/advert/v1/bids',{'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':nm,'bid_kopecks':18,'placement':'recommendations'}]}]},after)
    for delay in(0,3,5,8):
     if delay:time.sleep(delay)
     final=campaigns([cid])[str(cid)]
     if project(final)==target:break
    else:raise ValueError('Bid not verified; no repeated write')
    bs.update(status='verified',after=final,verified_at=stamp());c.put(bk,bs);after=final
   step.update(status='verified',after=after,verified_at=stamp());c.put(key,step);cs[str(cid)]=after;item.update(status='verified',after_minor=18,verified_at=stamp());save()
  final=campaigns(CIDS);assert {k:project(v)for k,v in final.items()}=={k:project(v)for k,v in cs.items()}
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for item in e['items']:
   if item['status']not in('verified','already_done'):continue
   cid=str(item['campaign_id']);assert member(final[cid],item['nm_id'])['bids_kopecks']['recommendations']==18;item.update(status='verified',verified_at=stamp());key=ROOT+':campaign:'+cid;c.put(key,dict(status='verified',before=e['before'][cid],after=final[cid],items=[item],verified_at=stamp(),execution_key=ROOT+':execution'));reg[cid]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  e.update(status='verified'if all(i['status']=='verified'for i in e['items'])else'approved_pending_stock'if all(i['status']=='approved_pending_stock'for i in e['items'])else'partial_or_blocked',after=final,completed_at=stamp());save()
  print(json.dumps(dict(status=e['status'],items=[{k:i.get(k)for k in('article','status','reason','published_stock','after_minor')}for i in e['items']],wb_writes=e['wb_writes'],price_writes=0,budget_writes=0,telegram_calls=0)))
 except Exception as ex:e.update(status='uncertain'if e['wb_writes']else'blocked',reason=type(ex).__name__+': '+str(ex)[:220]);save();raise
if __name__=='__main__':main()

