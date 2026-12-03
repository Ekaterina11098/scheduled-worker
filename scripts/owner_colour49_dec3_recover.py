"""Apply one explicit private owner package, exact journals/readback; no Telegram messages."""
import copy,json,math,os,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp,projection
from china_moysklad_read import read_stock
ROOT='china_agent:owner_colour49:2026-12-03:v2'
def member(c,nm):return next((x for x in c['nm_settings']if x['nm_id']==nm),None)
def equal(a,b):return {k:projection(v)for k,v in a.items()}=={k:projection(v)for k,v in b.items()}

def main():
 c=Cache();auth=c.get(ROOT+':approval')
 def authority():
  assert auth and c.get(ROOT+':approval')==auth and auth['execution_authorized'] and auth['owner_id']==5122667182
  assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 authority()
 previous=c.get('china_agent:owner_colour49:2026-12-03:v1:execution')
 assert previous and previous['status']=='blocked' and previous['wb_writes']==0 and not previous.get('steps'),'Prior write needs reconciliation'
 time.sleep(30)
 if c.get(ROOT+':execution'):print('Existing execution; no replay');return
 e=dict(status='preflight',created_at=stamp(),wb_writes=0,telegram_edits=0,telegram_sends=0,price_writes=0,stock_writes=0,moysklad_writes=0,items=[],steps={},funding=[])
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',json.loads(json.dumps(e)))
 original=requests.sessions.Session.request;permitted=None;lastquote=0
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper();private=url.startswith(c.url.rsplit('/',1)[0]+'/') and (m=='GET' or u.path.endswith('/telegram_api_cache')and m=='POST')
  ms=u.hostname=='api.moysklad.ru'and m=='GET'
  read=(u.hostname=='advert-api.wildberries.ru'and(m=='GET'and u.path in('/adv/v1/promotion/count','/api/advert/v2/adverts','/api/advert/v1/config','/adv/v1/balance','/adv/v3/fullstats')or m=='POST'and u.path in('/api/advert/v2/budget','/api/advert/v1/bids/min'))or u.hostname=='discounts-prices-api.wildberries.ru'and m=='GET'and u.path=='/api/v2/list/goods/filter'or u.hostname=='marketplace-api.wildberries.ru'and(m=='GET'and u.path=='/api/v3/warehouses'or m=='POST'and u.path.startswith('/api/v3/stocks/')))
  write=u.hostname=='advert-api.wildberries.ru'and permitted==(m,u.path,kw.get('json'),kw.get('params'))
  tg=u.hostname=='api.telegram.org'and(u.path.endswith('/getMe')and m=='GET'or u.path.endswith('/editMessageReplyMarkup')and m=='POST'and kw.get('json')in auth['telegram_edits'])
  assert private or ms or read or write or tg,'Endpoint outside approved package'
  return original(session,m,url,*args,**kw)
 requests.sessions.Session.request=guard
 def api(method,path,body=None,params=None,host='advert-api.wildberries.ru',write=False):
  nonlocal lastquote
  if write:authority();assert permitted==(method,path,body,params);e['wb_writes']+=1;save()
  for attempt in range(1 if write else 3):
   delay=13-(time.monotonic()-lastquote)if path=='/api/advert/v1/bids/min'else .8
   if delay>0:time.sleep(delay)
   if path=='/api/advert/v1/bids/min':lastquote=time.monotonic()
   try:r=requests.request(method,'https://'+host+path,json=body,params=params,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,55))
   except requests.RequestException:raise ValueError('WB transport uncertain'if write else'WB read failed')from None
   if r.status_code==429 and not write and attempt<2:time.sleep(30);continue
   assert r.ok,path+' HTTP '+str(r.status_code)
   return r.json()if r.content else None
 def states(ids):
  out={}
  for start in range(0,len(ids),50):out.update({str(x['id']):x for x in api('GET','/api/advert/v2/adverts',params={'ids':','.join(map(str,ids[start:start+50]))})['adverts']})
  assert set(out)==set(map(str,ids));return out
 def cash(ids):
  rows=api('POST','/api/advert/v2/budget',{'advertIds':ids})['adverts'];assert {x['advertId']for x in rows}==set(ids)and all(x['currency']=='CNY'for x in rows)
  return {str(x['advertId']):x['total']for x in rows}
 def goods():
  result={};wanted=set(auth['nm_ids'])
  for off in range(0,10000,1000):
   rows=api('GET','/api/v2/list/goods/filter',params={'limit':1000,'offset':off},host='discounts-prices-api.wildberries.ru')['data']['listGoods']
   result.update({str(x['nmID']):x for x in rows if x['nmID']in wanted})
   if len(rows)<1000:break
  assert set(result)==set(map(str,wanted)),'Price scope incomplete';return result
 def published(whs,pr):
  chars=sorted({s['sizeID']for g in pr.values()for s in g['sizes']});out={}
  for wh in whs:out[str(wh['id'])]=api('POST','/api/v3/stocks/'+str(wh['id']),{'chrtIds':chars},host='marketplace-api.wildberries.ru')['stocks']
  return out
 def available(g,pub):return sum(x['amount']for rows in pub.values()for x in rows if x['chrtId']in {s['sizeID']for s in g['sizes']})
 def explicit_zero(g,pub):
  chars={s['sizeID']for s in g['sizes']}
  return all({x['chrtId']for x in rows if x['chrtId']in chars}==chars and all(x['amount']==0 for x in rows if x['chrtId']in chars)for rows in pub.values())
 def quote(cid,nms,zone):
  typ='recommendation'if zone=='recommendations'else'search';q=api('POST','/api/advert/v1/bids/min',{'advert_id':cid,'nm_ids':nms,'payment_type':'cpc','placement_types':[typ]})
  out={r['nm_id']:next(v['value']for v in r['bids']if v['type']==typ and v['currency']=='CNY')for r in q['bids']};assert set(out)==set(nms);return out
 def transact(label,method,path,body=None,params=None):
  nonlocal permitted
  authority();key=ROOT+':step:'+label;step=dict(status='submitting',method=method,path=path,body=body,params=params,submitted_at=stamp())
  assert c.create(key,step),'Never replay an existing write';e['steps'][label]=key;save();permitted=(method,path,body,params)
  try:step.update(response=api(method,path,body,params,write=True),status='accepted');c.put(key,step)
  except Exception as ex:step.update(status='uncertain',reason=str(ex)[:200]);c.put(key,step);raise
  finally:permitted=None
  return key,step
 def verify(expected):
  for delay in (0,2,4,8):
   if delay:time.sleep(delay)
   got=states(ids)
   if equal(got,expected):return got
  raise ValueError('Campaign readback mismatch; no repeated write')
 def done(key,step,after):step.update(status='verified',after=after,verified_at=stamp());c.put(key,step)
 try:
  validate_identity(c,WB());cfg=api('GET','/api/advert/v1/config');assert cfg['currency']=='CNY'
  # Invalidate old approval surfaces before any marketplace action, preserving audit.
  for edit in auth['telegram_edits']:
   mid=edit['message_id'];binding=c.get('china_agent:report_buttons:v1:message:'+str(mid));assert binding and binding['chat_id']==edit['chat_id']and binding['bot_id']==8780468043
   keys=['china_agent:report_buttons:v1:message:'+str(mid),'china_agent:report_buttons:v1:plan:'+binding['token'],'china_agent:loss_plan:v1:'+binding['plan_id']]
   for key in keys:
    value=c.get(key);assert value;c.create(ROOT+':backup:'+key,value);value.update(status='superseded',expires_at=stamp(),superseded_by=ROOT+':approval',disabled_by_owner_at=stamp());c.put(key,value)
   root='https://api.telegram.org/bot'+os.environ['CHINA_TELEGRAM_BOT_TOKEN']
   try:
    me=requests.get(root+'/getMe',timeout=30).json();assert me.get('ok')and me['result']['id']==8780468043
    result=requests.post(root+'/editMessageReplyMarkup',json=edit,timeout=35).json()
   except Exception:raise ValueError('Telegram markup edit transport failed; no message sent')from None
   assert result.get('ok')and result['result']['message_id']==mid and not result['result'].get('reply_markup',{}).get('inline_keyboard'),'Telegram old button removal not confirmed'
   c.put(ROOT+':telegram:'+str(mid),dict(status='verified',request=edit,response=result,verified_at=stamp(),telegram_sends=0));e['telegram_edits']+=1;save()
  count=api('GET','/adv/v1/promotion/count');ids=sorted({v['advertId']for a in count['adverts']if a['status']in(9,11)for v in a['advert_list']}|set(auth['campaign_ids']))
  cs=states(ids);before=copy.deepcopy(cs);pr=goods();whs=api('GET','/api/v3/warehouses',host='marketplace-api.wildberries.ru');whs=[w for w in whs if w['id']==2126188];assert len(whs)==1;pub=published(whs,pr)
  stock={};arts=[s['article']for s in auth['items']if s['kind']in('bid','add','resume')]
  for role in ('msk','guangzhou'):
   st=read_stock(list(dict.fromkeys(arts)),role);assert st['cost_currency']=='CNY'and st['coverage_complete'];stock[role]={x['article']:x for x in st['rows']}
  e.update(before=before,prices_before=pr,published_before=pub,warehouses=whs,stock_before=stock,budgets_before=cash(auth['campaign_ids']));save()
  for spec in auth['items']:
   i=dict(spec,status='ready');e['items'].append(i)
   try:
    cid=str(i['campaign_id']);cp=cs[cid];nm=i['nm_id'];g=pr[str(nm)];n=member(cp,nm)
    assert cp['currency']=='CNY'and cp['status']in(9,11)and cp['bid_type']=='manual'and cp['settings']['payment_type']=='cpc'
    assert g['vendorCode']==i['article']and g['currencyIsoCode4217']=='CNY'
    price={s['discountedPrice']for s in g['sizes']};assert len(price)==1;price=next(iter(price));assert price>0
    if i['kind']=='exclude':
     if not n:i['status']='already_done';continue
     if i.get('zero_stock_only')and not explicit_zero(g,pub):i.update(status='held',reason='Zero on every warehouse not explicitly confirmed');continue
     assert n['bids_kopecks'][i['placement']]==i['old_minor']and cp['restrictions']['can_change_nms']
    elif i['kind']=='resume':
     assert len(cp['nm_settings'])==1 and n and n['bids_kopecks'][i['placement']]==i['target_minor']and available(g,pub)>0
     if cp['status']==9:i['status']='already_done'
    else:
     assert cp['status']==9 and cp['settings']['placements'][i['placement']]
     st=stock[i['role']][i['article']];assert st['price']>0 and st['stock']-st['reserve']>0 and available(g,pub)>0,'No published/free stock'
     if i['kind']=='bid':
      assert n;current=n['bids_kopecks'][i['placement']]
      if current==i['target_minor']:i['status']='already_done';continue
      assert current==i['old_minor'],'Bid differs from agreed baseline'
     else:
      if n:
       assert n['bids_kopecks'][i['placement']]==i['target_minor'];i['status']='already_done';continue
      assert cp['restrictions']['can_change_nms']and len(cp['nm_settings'])<50
     m=auth['models'].get(str(nm))
     if m:
      margin=m['buyout']*(price*(1-(m.get('commission_pct',20)+m.get('tax_pct',5)+m.get('payment_reserve_pct',3))/100)-st['price']/100)-m['logistics_cny']-m.get('reverse_cny',0)
      assert margin>price*.05,'Current economics cannot support5%'
      i['fresh_margin_before_ads']=margin
     if i.get('owner_colour_discovery_test'):
      assert auth.get('colour_discovery_test_authorized') and i['kind']=='bid' and i['old_minor']==28 and i['target_minor']==30
      i['economics_status']='Positive preliminary unit model; zero paid clicks, paid conversion and posttest DRR unknown'
     elif i['kind']=='bid'and i['target_minor']>i['old_minor']:
      metrics=i['decision_metrics'];scenario=i['target_minor']/100*metrics['clicks']/metrics['amount']*100
      assert scenario<=5 and i['fresh_margin_before_ads']>i['target_minor']/100*metrics['clicks']/metrics['orders'];i['same_conversion_drr']=scenario
    if i['kind']in('bid','add'):assert i['target_minor']%cfg['cpcStep']==0
   except (AssertionError,KeyError,ValueError,TypeError)as ex:i.update(status='blocked',reason=str(ex)or type(ex).__name__)
  save()
  for cid in sorted({i['campaign_id']for i in e['items']if i['kind']=='bid'and i['status']=='ready'}):
   selected=[i for i in e['items']if i['campaign_id']==cid and i['kind']=='bid'and i['status']=='ready'];q=quote(cid,[i['nm_id']for i in selected],selected[0]['placement'])
   for i in selected:
    i['minimum_minor']=q[i['nm_id']]
    if q[i['nm_id']]>i['target_minor']:i.update(status='blocked',reason='Minimum exceeds target')
  assert equal(states(ids),cs),'Concurrent campaign change';assert goods()==pr,'Concurrent price change';e['preflight_completed_at']=stamp();save()
  selected=[i for i in e['items']if i['kind']=='exclude'and i['status']=='ready']
  if selected:
   pub2=published(whs,pr)
   for i in selected:
    if i.get('zero_stock_only')and not explicit_zero(pr[str(i['nm_id'])],pub2):i.update(status='held',reason='Stock check changed')
   selected=[i for i in selected if i['status']=='ready']
  if selected:
   expected=copy.deepcopy(cs)
   for i in selected:expected[str(i['campaign_id'])]['nm_settings']=[n for n in expected[str(i['campaign_id'])]['nm_settings']if n['nm_id']!=i['nm_id']]
   body={'nms':[{'advert_id':cid,'nms':{'add':[],'delete':[i['nm_id']for i in selected if i['campaign_id']==cid]}}for cid in sorted({i['campaign_id']for i in selected})]}
   key,step=transact('exclusions','PATCH','/adv/v0/auction/nms',body);cs=verify(expected);done(key,step,cs)
   for i in selected:i.update(status='verified',verified_at=stamp())
   save()
  selected=[i for i in e['items']if i['kind']=='bid'and i['status']=='ready']
  if selected:
   expected=copy.deepcopy(cs)
   for i in selected:member(expected[str(i['campaign_id'])],i['nm_id'])['bids_kopecks'][i['placement']]=i['target_minor']
   body={'bids':[{'advert_id':cid,'nm_bids':[{'nm_id':i['nm_id'],'bid_kopecks':i['target_minor'],'placement':i['placement']}for i in selected if i['campaign_id']==cid]}for cid in sorted({i['campaign_id']for i in selected})]}
   key,step=transact('bids','PATCH','/api/advert/v1/bids',body);cs=verify(expected);done(key,step,cs)
   for i in selected:i.update(status='verified',verified_at=stamp())
   save()
  for i in e['items']:
   if i['kind']!='add'or i['status']!='ready':continue
   cid=str(i['campaign_id']);nm=i['nm_id'];baseline=copy.deepcopy(cs);assert equal(states(ids),cs)
   peers=[n for n in cs[cid]['nm_settings']if n['subject']['id']==i['subject_id']];assert peers
   assert quote(i['campaign_id'],[peers[0]['nm_id']],i['placement'])[peers[0]['nm_id']]<=i['target_minor']
   key,step=transact('add:'+str(nm),'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':i['campaign_id'],'nms':{'add':[nm],'delete':[]}}]})
   for delay in (0,2,4,8):
    if delay:time.sleep(delay)
    after=states(ids)
    if member(after[cid],nm):break
   else:raise ValueError('New member readback uncertain; no repeated addition')
   stripped=copy.deepcopy(after);stripped[cid]['nm_settings']=[n for n in stripped[cid]['nm_settings']if n['nm_id']!=nm];assert equal(stripped,baseline),'Unrelated changes during addition'
   cs=after;done(key,step,cs)
   try:
    if member(cs[cid],nm)['bids_kopecks'][i['placement']]!=i['target_minor']:
     expected=copy.deepcopy(cs);member(expected[cid],nm)['bids_kopecks'][i['placement']]=i['target_minor']
     key,step=transact('new-bid:'+str(nm),'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':i['campaign_id'],'nm_bids':[{'nm_id':nm,'bid_kopecks':i['target_minor'],'placement':i['placement']}]}]});cs=verify(expected);done(key,step,cs)
    exact=quote(i['campaign_id'],[nm],i['placement'])[nm];assert exact==i['target_minor'],'New minimum differs from approved minimum'
    i.update(status='verified',verified_at=stamp(),exact_minimum_minor=exact)
   except Exception:
    expected=copy.deepcopy(cs);expected[cid]['nm_settings']=[n for n in expected[cid]['nm_settings']if n['nm_id']!=nm]
    key,step=transact('rollback-new:'+str(nm),'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':i['campaign_id'],'nms':{'add':[],'delete':[nm]}}]});cs=verify(expected);done(key,step,cs);i.update(status='blocked',reason='Only new addition reverted: exact minimum/bid not verified')
   save()
  for i in e['items']:
   if i['kind']!='resume'or i['status']!='ready':continue
   assert equal(states(ids),cs);expected=copy.deepcopy(cs);expected[str(i['campaign_id'])]['status']=9
   key,step=transact('resume:'+str(i['campaign_id']),'GET','/adv/v0/start',params={'id':i['campaign_id']});cs=verify(expected);done(key,step,cs);i.update(status='verified',verified_at=stamp());save()
  for spec in auth['funding']:
   cid=spec['campaign_id'];authority();cp=states(ids);assert equal(cp,cs);balance=cash([cid])[str(cid)]
   if balance>=spec['reserve_cny']:e['funding'].append(dict(campaign_id=cid,status='not_needed',balance=balance));save();continue
   assert cs[str(cid)]['status']==9;assert balance<=spec['balance_before']+2,'Possible intervening funding; avoid duplicate'
   amount=min(spec['max_cny'],max(100,50*math.ceil((spec['reserve_cny']-balance)/50)));assert cfg['minTopUp']<=amount*100
   wallet=api('GET','/adv/v1/balance');assert wallet['currency']=='CNY';source=0 if wallet.get('balance',0)>=amount else 1 if wallet.get('net',0)>=amount else None
   assert source is not None,'Insufficient available advertising funds'
   key,step=transact('deposit:'+str(cid),'POST','/adv/v1/budget/deposit',{'sum':amount,'type':source},{'id':cid});step.update(campaign_id=cid,amount_cny=amount,before_budget=balance);c.put(key,step)
   for delay in (0,2,4,8):
    if delay:time.sleep(delay)
    after=cash([cid])[str(cid)]
    if balance+amount-3<=after<=balance+amount:break
   else:raise ValueError('Budget readback uncertain; never repeat deposit')
   step['after_budget']=after;done(key,step,cs[str(cid)]);e['funding'].append(dict(status='verified',campaign_id=cid,amount_cny=amount,before_budget=balance,after_budget=after,receipt_key=key));save()
  final=states(ids);assert equal(final,cs);e.update(after=final,prices_after=goods(),budgets_after=cash(auth['campaign_ids']),verified_at=stamp())
  e['prices_unchanged']=e['prices_after']==pr;e['other_campaigns_unchanged']=all(projection(v)==projection(final[k])for k,v in before.items()if int(k)not in{a['campaign_id']for a in auth['items']})
  e.update(status='verified'if all(i['status']in('verified','already_done','held')for i in e['items'])else'partial',total_funded_cny=sum(i.get('amount_cny',0)for i in e['funding']),completed_at=stamp());save()
  reg=c.get('china_agent:verified_campaign_state:v1')or{}
  for cid in {i['campaign_id']for i in e['items']}:
   key=ROOT+':campaign:'+str(cid);c.put(key,dict(status='verified',before=before[str(cid)],after=final[str(cid)],verified_at=e['verified_at'],execution_key=ROOT+':execution'));reg[str(cid)]=key
  c.put('china_agent:verified_campaign_state:v1',reg)
  print(json.dumps({k:e[k]for k in('status','wb_writes','telegram_edits','telegram_sends','total_funded_cny','prices_unchanged','other_campaigns_unchanged')}))
 except Exception as ex:
  e.update(status='uncertain'if any((c.get(k)or{}).get('status')in('submitting','accepted','uncertain')for k in e['steps'].values())else'partial'if e['wb_writes']else'blocked',reason=str(ex)[:300],completed_at=stamp());save();raise

if __name__=='__main__':main()

