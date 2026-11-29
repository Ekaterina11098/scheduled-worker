"""Owner-authorized29Nov revision of two existing Telegram reports; zero WB writes."""
import os,json,copy,base64,hashlib,requests
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
_native=requests.sessions.Session.request
def guard(session,method,url,*a,**kw):
 u=urlparse(url);m=method.upper();host=u.hostname or ''
 if 'wildberries.ru'in host:
  if m in('PUT','PATCH','DELETE'):raise PermissionError('No WB writes')
  if host=='advert-api.wildberries.ru':
   if m=='GET'and u.path in('/adv/v0/start','/adv/v0/pause','/adv/v0/stop'):raise PermissionError('No lifecycle writes')
   if m=='POST'and u.path not in('/api/advert/v2/budget','/api/advert/v1/bids/min'):raise PermissionError('No advertising writes')
  if host=='discounts-prices-api.wildberries.ru'and m!='GET':raise PermissionError('No price writes')
 if host=='api.moysklad.ru'and m!='GET':raise PermissionError('No stock writes')
 if host=='api.telegram.org'and not any(u.path.endswith('/'+x)for x in('getMe','editMessageMedia')):raise PermissionError('Only authorized report edits')
 return _native(session,method,url,*a,**kw)
requests.sessions.Session.request=guard
from china_advertising_state import AdvertisingIO
from china_advertising_v2 import http,build,history
from china_morning_readiness import current_prices,published_stock
from china_moysklad_read import read_stock
from china_advertising_economic_review import model_rows
from china_advertising_full_growth import addition_actions
from china_advertising_directions import attach
from china_advertising_decision_contract import apply_owner_unchanged
from china_budget_page_actions import owner_policy
from china_addition_minimum import read_quote
from china_growth_placements import addition_key
from china_report_preflight import freeze_contracts
from china_advertising_reserve import filter_bundle
from china_advertising_v2_png import render
from china_daily_ad_actions import plan,bind,BIND
from china_report_buttons import prepare
from china_loss_control import PLAN
io=AdvertisingIO();DAY='2026-11-29'
assert str(datetime.now(ZoneInfo('Europe/Moscow')).date())==DAY
ROOT='china_agent:owner_report_revision29:v1';ART=ROOT+':artifacts'
def stamp():return datetime.now(timezone.utc).isoformat()
def save(k,v):
 io.put(k,v)if io.get(k)is not None else io.create(k,v)
if (io.get(ROOT+':delivery')or{}).get('status')=='delivered':
 print('Revision already delivered; no repeated edits');raise SystemExit()
for pid in('daily-2026-11-29-drr-0','daily-2026-11-29-budgets-1'):
 if (io.get('china_agent:daily_action_claim:v1:'+pid)or{}).get('domains'):
  raise ValueError('Original report has an execution claim; reconcile executor first')
saved=io.get(ART)
if saved is None:
 audit=io.get('china_agent:owner_recommendations_audit29:v1')
 verdict=io.get('china_agent:owner_recommendations_audit29:verdict:v1')
 proposals=io.get('china_agent:owner_addition_proposals29:v1')
 assert audit['status']=='verified_readonly'and verdict['ready_proposal_count']==26 and len(proposals['rows'])==5
 original=io.get('china_agent:advertising_artifacts:'+DAY+':v2')['bundle']
 s=copy.deepcopy(io.get('china_agent:advertising_source:'+DAY+':v2'))
 v=s['full_growth_inputs'];labels={r['nmID']:r['vendorCode']for r in s['catalogue']['rows']}
 excludes={40933588:{'144','238','534'},40945478:{'4'},41270309:{'253'},41967612:{'587'}}
 selected=[]
 for cp in original['campaigns']:
  for row in cp.get('focus',[]):
   a=row.get('action')or{};number=row.get('article','').split('-')[0]
   if a.get('kind')=='ad_set_bid'or a.get('kind')=='ad_exclude_sku'and number in excludes.get(cp['id'],set()):
    selected.append((cp['id'],copy.deepcopy(row)))
 assert len(selected)==21
 ids=sorted(s['ids']);states=[]
 for start in range(0,len(ids),50):states+=http(io,'/api/advert/v2/adverts?ids='+','.join(map(str,ids[start:start+50])))['adverts']
 assert {c['id']for c in states}==set(ids)
 bycid={c['id']:c for c in states}
 cash=http(io,'/api/advert/v2/budget','POST',dict(advertIds=[c['id']for c in states if c['status']in(9,11)]))
 now=stamp()
 for batch in s['batches'].values():
  batch['campaigns']['adverts']=[bycid[c['id']]for c in batch['campaigns']['adverts']]
  batch['budgets']=cash
 s.update(observed_at=now,budget_balance_observed_at_iso=now)
 v.update(campaigns=states,budgets=cash,budgets_observed_at=now)
 wanted=sorted({r['nm']for _,r in selected}|{r['nm_id']for r in proposals['rows']})
 prices=current_prices(io,wanted)
 assert {r['nm_id']for r in prices['rows']}==set(wanted)
 prices_by={r['nm_id']:r for r in prices['rows']}
 old_prices={r['nm_id']:r for r in v['prices']['rows']}
 for nm in wanted:
  if abs(prices_by[nm]['seller_price']-old_prices[nm]['seller_price'])>.011:raise ValueError('Price changed since owner review: '+labels[nm])
 stock=read_stock([prices_by[nm]['article']for nm in wanted])
 pub=published_stock(io,prices,wanted)
 models=model_rows(dict(products=v['own'],prices=prices,stock=stock,fx=v['fx']),io.get('china_agent:new_ad_economics_policy:v1'),io.get('china_agent:expected_profit_delivery_model:v1'))
 for nm,e in models['rows'].items():
  e.update(published_stock=pub['amounts'].get(nm),published_stock_observed_at=pub['observed_at'],fx_rub_per_cny=float(v['fx']['rub_per_cny']),fx_date=DAY)
 v['economics']['rows'].update(models['rows']);s['economics']['rows'].update(models['rows'])
 v['prices']['rows']=[prices_by.get(p['nm_id'],p)for p in v['prices']['rows']]
 v['prices']['observed_at']=prices['observed_at'];v['observed_at']=stamp()
 # Actual minimums for exactly the existing selected SKUs.
 minima={}
 for cid in sorted({cid for cid,_ in selected}):
  cp=bycid[cid];zone='search'if cp['settings']['placements'].get('search')else'recommendations';typ='search'if zone=='search'else'recommendation'
  nms=sorted(r['nm']for c,r in selected if c==cid)
  q=http(io,'/api/advert/v1/bids/min','POST',dict(advert_id=cid,nm_ids=nms,payment_type='cpc',placement_types=[typ]))
  for row in q.get('bids',[]):
   vals=[b['value']for b in row['bids']if b['type']==typ and b['currency']=='CNY']
   if len(vals)==1:minima[(cid,row['nm_id'])]=vals[0]
 for cid,row in selected:
  a=row['action'];cp=bycid[cid];nm=row['nm'];member=next((n for n in cp['nm_settings']if n['nm_id']==nm),None)
  if cp['status']!=9 or cp['currency']!='CNY'or not member:raise ValueError('Reviewed campaign membership/status changed')
  old=member['bids_kopecks'][a['placement']]
  if old!=a['old_minor']:raise ValueError('Reviewed bid changed or already done: '+row['article'])
  if type(minima.get((cid,nm)))is not int:raise ValueError('Current minimum missing')
  if a['kind']=='ad_set_bid'and a['target_minor']<minima[(cid,nm)]:raise ValueError('Target below current minimum')
  if a['kind']=='ad_exclude_sku'and a['article'].startswith('4-FurPanama'):
   if pub['amounts'].get(str(nm))!=0:raise ValueError('White panama stock restored; exclusion withdrawn')
  e=models['rows'].get(str(nm),{})
  if a['kind']=='ad_set_bid'and a['target_minor']>old:
   if e.get('stock_free',0)<=0 or e.get('published_stock',0)<=0:raise ValueError('Raise availability changed')
   ev=a['growth_evidence'];cpa=ev['modeled_cpa_same_cr']
   if e['expected_margin_before_ads_cny']<=cpa:raise ValueError('Raise economics changed')
   a['growth_evidence'].update(e,price_cny=e['seller_price_cny'],observed_at=stamp(),prices_observed_at=prices['observed_at'])
 # Construct the five standard, quoted test actions; no automatic campaign changes.
 v['addition_candidates']=[dict(nm_id=r['nm_id'],campaign_id=r['campaign_id'],placement=r['placement'],subject_id=50)for r in proposals['rows']]
 s['addition_bid_quotes']={}
 for item in v['addition_candidates']:
  cp=bycid[item['campaign_id']]
  assert cp['status']==9 and not any(n['nm_id']==item['nm_id']for n in cp['nm_settings'])
  e=models['rows'].get(str(item['nm_id']),{})
  assert e.get('stock_free',0)>0 and e.get('published_stock',0)>0 and e['expected_margin_before_ads_cny']-.08*e['seller_price_cny']>0
  q=read_quote(io,v,item);typ='search'if item['placement']=='search'else'recommendation'
  vals=[b['value']for r in q['bids']if r['nm_id']==item['nm_id']for b in r['bids']if b['type']==typ and b['currency']=='CNY']
  assert vals==[28]
  s['addition_bid_quotes'][addition_key(item)]=dict(campaign_id=item['campaign_id'],placement=item['placement'],target_minor=28,bid_verified=True,quote_campaign_id=q.get('quote_campaign_id',item['campaign_id']),quote_nm_id=q.get('quote_nm_id',item['nm_id']),quote_subject_id=q.get('quote_subject_id',50),quote_basis=q.get('quote_basis'),observed_at=stamp())
 s['full_growth_inputs']=v
 raises=[r['action']for _,r in selected if r['action'].get('direction')=='raise']
 adds=addition_actions(s,raises);assert len(adds)==5
 for a in adds:a['growth_evidence']['manual_reconsideration_ref']='china_agent:owner_addition_proposals29:v1'
 # Budgets use fresh balances and the standard completed-day reserve/economics.
 s['observed_at']=stamp()
 bundle=build(s);bundle.update(target_drr_pct=8.0,source_observed_at=datetime.now(ZoneInfo('Europe/Moscow')).strftime('%d.%m.%Y %H:%M МСК'))
 for cp in bundle['campaigns']:
  cp.update(focus=[],attention=[])
  cp.pop('financial_action',None);cp.pop('financial_recommendation',None)
  if cp['id']in(41055480,41332083,42068228):cp['owner_risk_summary']=['Пока без изменений.']
 for cid,row in selected:
  cp=next(c for c in bundle['campaigns']if c['id']==cid);cp['focus'].append(row);cp['attention'].append(copy.deepcopy(row))
 for a in adds:
  cp=next(c for c in bundle['campaigns']if c['id']==a['campaign_id'])
  row=dict(nm=a['nm_id'],article=a['article'],action=a,decision='Тест: добавить по 0,28 CNY.',reason='',growth=True,economics=a['growth_evidence'],period=None,daily=[])
  cp['focus'].append(row);cp['attention'].append(copy.deepcopy(row))
 s['addition_scan']=dict(status='complete',period_from=v['own']['period_from'],period_to=s['period_to'],candidate_ids=[a['nm_id']for a in adds])
 bundle=apply_owner_unchanged(owner_policy(io,attach(bundle,s)))
 bundle['growth_review']=dict(status='complete')
 bundle['economic_review_complete']=False
 bundle['owner_review_revision']=dict(source='china_agent:owner_recommendations_audit29:verdict:v1',advertising_actions=26,execution_authorized=False)
 bundle,rv=filter_bundle(io,bundle,'send')
 assert not bundle['reserve_preflight']['blocked_action_ids']
 pages=render(bundle);assert {f['family']for f in pages}=={'drr','budgets'}and len(pages)==2
 assert sum(len(f['actions'])for f in pages if f['family']=='drr')==26
 freeze_contracts(io,pages)
 files=[]
 for index,f in enumerate(pages):
  p=plan(io,DAY,f,index,slot='owner-audit-r1')
  files.append(dict(kind=f['kind'],family=f['family'],plan_id=p['plan_id'],plan_sha256=p['plan_sha256'],action_count=len(p['items']),png_sha256=hashlib.sha256(f['bytes']).hexdigest(),b64=base64.b64encode(f['bytes']).decode(),message_id=1179 if f['family']=='drr'else 1180))
 saved=dict(status='frozen',day=DAY,bundle=bundle,files=files,fresh_price_check=prices['observed_at'],fresh_budget_check=now,wb_writes=0)
 assert io.create(ART,saved)

# Recover only the not-yet-edited budget page if the preflight clock preceded fresh inputs.
if saved is not None and any(f['family']=='budgets'and f['action_count']==0 for f in saved['files']):
 existing_journal=io.get(ROOT+':delivery')or{}
 assert not any(p['family']=='budgets'for p in existing_journal.get('parts',[]))
 s=copy.deepcopy(io.get('china_agent:advertising_source:'+DAY+':v2'))
 bundle=copy.deepcopy(saved['bundle'])
 states=http(io,'/api/advert/v2/adverts?ids='+','.join(map(str,s['ids'])))['adverts'];bycid={p['id']:p for p in states}
 cash=http(io,'/api/advert/v2/budget','POST',dict(advertIds=[p['id']for p in states if p['status']in(9,11)]));cashby={r['advertId']:r for r in cash['adverts']}
 for batch in s['batches'].values():
  batch['campaigns']['adverts']=[bycid[p['id']]for p in batch['campaigns']['adverts']]
  batch['budgets']=cash
 for cp in bundle['campaigns']:
  for member in cp.get('budget_members',[]):
   e=member.get('economics')or{}
   if e.get('price_observed_at')and e.get('stock_observed_at'):s['economics']['rows'][str(member['nm'])]=e
 s.update(observed_at=stamp(),budget_balance_observed_at_iso=stamp())
 fresh=owner_policy(io,build(s));freshby={p['id']:p for p in fresh['campaigns']}
 for cp in bundle['campaigns']:
  new=freshby[cp['id']]
  for key,value in new.items():
   if key.startswith('budget_')or key in('balance','coverage','forecast','status','owner_budget_refused'):cp[key]=copy.deepcopy(value)
 bundle['source_observed_at']=datetime.now(ZoneInfo('Europe/Moscow')).strftime('%d.%m.%Y %H:%M МСК')
 save(ROOT+':budget-diagnostics',dict(status='assessed',observed_at=stamp(),budget_observed_at=fresh.get('budget_observed_at'),source_observed_at=s['observed_at'],campaigns=[{k:p.get(k)for k in('id','balance','budget_audit_state','budget_action','budget_short_note','campaign_budget_economics')}for p in fresh['campaigns']if p['status']==9],wb_writes=0))
 budget_bundle=copy.deepcopy(fresh)
 budget_bundle.update(target_drr_pct=8.0,source_observed_at=bundle['source_observed_at'],economic_review_complete=False)
 pages=[p for p in render(budget_bundle)if p['family']=='budgets'];assert len(pages)==1
 f=pages[0];assert f['actions'],'Budget review still has no ready action; inspect evidence before publication'
 freeze_contracts(io,pages);p=plan(io,DAY,f,1,slot='owner-audit-r2')
 newfile=dict(kind=f['kind'],family='budgets',plan_id=p['plan_id'],plan_sha256=p['plan_sha256'],action_count=len(p['items']),png_sha256=hashlib.sha256(f['bytes']).hexdigest(),b64=base64.b64encode(f['bytes']).decode(),message_id=1180)
 if io.get(ROOT+':pre-budget-clock-fix')is None:io.create(ROOT+':pre-budget-clock-fix',saved)
 saved=dict(saved,bundle=bundle,budget_bundle=budget_bundle,files=[x if x['family']!='budgets'else newfile for x in saved['files']],fresh_budget_check=s['budget_balance_observed_at_iso'])
 io.put(ART,saved)

# Replacement is reviewed and frozen; retire old plans without erasing their audit.
for pid in('daily-2026-11-29-drr-0','daily-2026-11-29-budgets-1'):
 p=io.get(PLAN+pid)
 if not p.get('invalidated_at'):
  p.update(invalidated_at=stamp(),invalidation_reason='Owner authorized corrected29Nov report replacement',superseded_by_revision=ROOT)
  io.put(PLAN+pid,p)
assert io.tg('getMe',{})['id']==8780468043
journal=io.get(ROOT+':delivery')or dict(status='ready',day=DAY,parts=[],wb_writes=0)
save(ROOT+':delivery',journal)
for f in saved['files']:
 part=next((p for p in journal['parts']if p['family']==f['family']),None)
 if part and part.get('status')=='sent'and part.get('binding_verified'):continue
 if part and part['status']in('sending','uncertain'):raise ValueError('Uncertain edit; no blind repeat')
 if not part:
  part=dict(family=f['family'],message_id=f['message_id'],status='ready');journal['parts'].append(part)
 if part['status']!='sent':
  p=io.get(PLAN+f['plan_id']);markup=prepare(io,p,f['family'])
  assert markup and markup['inline_keyboard']
  caption='Китай · '+('реклама'if f['family']=='drr'else'бюджеты')+' · 29.11.2026 · исправлено. Новых действий: '+str(f['action_count'])+'. Выберите действия кнопками и подтвердите выбранное.'
  media=dict(type='photo',media='attach://photo',caption=caption)
  part['status']='sending';journal['status']='sending';save(ROOT+':delivery',journal)
  response=requests.post('https://api.telegram.org/bot'+io.bot+'/editMessageMedia',data={'chat_id':'-1004342917488','message_id':str(f['message_id']),'media':json.dumps(media,ensure_ascii=False),'reply_markup':json.dumps(markup,ensure_ascii=False)},files={'photo':('corrected.png',base64.b64decode(f['b64']),'image/png')},timeout=60)
  data=response.json()
  if not response.ok or not data.get('ok'):
   part['status']='uncertain';save(ROOT+':delivery',journal);raise RuntimeError('Report edit not verified')
  receipt=data['result'];assert receipt['message_id']==f['message_id']and receipt['chat']['id']==-1004342917488
  assert receipt.get('reply_markup',{}).get('inline_keyboard')==markup['inline_keyboard']
  part.update(status='sent',receipt=receipt,delivery_method='editMessageMedia',plan_id=f['plan_id'],plan_sha256=f['plan_sha256'],sent_at=stamp())
  save(ROOT+':delivery',journal)
 receipt=part['receipt'];mid=receipt['message_id'];p=io.get(PLAN+f['plan_id'])
 # Preserve previous bindings, then bind the verified edited message to its new plan.
 keys=[BIND+str(mid),'china_agent:report_buttons:v1:message:'+str(mid)]
 old={k:io.get(k)for k in keys}
 archive=ROOT+':previous-bindings:'+str(mid)
 if io.get(archive)is None:io.create(archive,dict(bindings=old,archived_at=stamp()))
 normal=dict(plan_id=p['plan_id'],plan_sha256=p['plan_sha256'],chat_id=-1004342917488,family=f['family'])
 io.put(keys[0],normal)
 keyboard=prepare(io,p,f['family']);token=keyboard['inline_keyboard'][0][0]['callback_data'].split(':')[1]
 binding=dict(status='sent',token=token,plan_id=p['plan_id'],plan_sha256=p['plan_sha256'],family=f['family'],chat_id=-1004342917488,bot_id=8780468043,message_id=mid,receipt=receipt)
 io.put(keys[1],binding)
 bind(io,f,receipt)
 normalized=dict(status='sent',message_id=mid,chat_id=-1004342917488,receipt=receipt,delivery_method='editMessageMedia',revision_source_key=ROOT+':delivery',plan_id=p['plan_id'],plan_sha256=p['plan_sha256'])
 save(ROOT+':normalized-receipt:'+str(mid),normalized)
 part['binding_verified']=True;save(ROOT+':delivery',journal)
journal.update(status='delivered',completed_at=stamp())
save(ROOT+':delivery',journal)
canonical=io.get('china_agent:advertising_delivery:'+DAY+':v1');canonical['superseded_by_revision']=ROOT+':delivery';io.put('china_agent:advertising_delivery:'+DAY+':v1',canonical)
print(json.dumps(dict(status='delivered',message_ids=[p['message_id']for p in journal['parts']],actions=[dict(family=f['family'],count=f['action_count'])for f in saved['files']],wb_writes=0)))
