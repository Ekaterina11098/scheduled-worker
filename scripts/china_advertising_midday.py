"""15:00 MSK current-day-only report; read-only collection, explicit page approvals."""
import os,json,base64,hashlib,io as bio
from datetime import datetime,timezone,timedelta,date
from PIL import Image,ImageDraw
from china_advertising_v2 import collect,build,http,price_map,history,daily_metrics,sums,ratio,MSK,never_started_draft,event_time
from china_advertising_v2_png import font,money,pct,color
ZERO=dict(spend=0,amount=0,orders=0,views=0,clicks=0)

def post_change_pending(changes,cid,nm,day,campaign=None):
 # SKU changes apply across placements; explicit campaign launch protects every member.
 cutoff=date.fromisoformat(day)
 def pending(at):
  changed=event_time(at)
  if changed.tzinfo is None:raise ValueError('Change timestamp has no timezone')
  return cutoff<=changed.astimezone(MSK).date()+timedelta(days=1)
 started=(campaign or {}).get('timestamps',{}).get('started')
 if started and pending(started):return True
 return any(x.get('nm')==nm and x.get('kind') in ['bid','added','price','returned','relaunch']
            and pending(x['at']) for x in changes)

def revise_midday_bundle(bundle,source,records):
 # Owner correction of a frozen report: filter only; never collect or invent new actions.
 import copy
 out=copy.deepcopy(bundle);changes=history(records)
 campaigns={c['id']:c for batch in source['batches'].values()
            for c in batch['campaigns'].get('adverts',[])}
 removed=[]
 for row in out['campaigns']:
  campaign=campaigns.get(row['id'])
  if campaign is None:raise ValueError('Frozen campaign is missing')
  kept=[]
  for item in row['attention']:
   action=item['action']
   if post_change_pending(changes,row['id'],action['nm_id'],out['day'],campaign):
    removed.append(action);continue
   kept.append(item)
  row['attention']=kept
  if removed and any(x['campaign_id']==row['id'] for x in removed):
   blocked=[x for x in removed if x['campaign_id']==row['id']]
   notes=[]
   for action in blocked:
    dates=[event_time(x['at']).astimezone(MSK).date() for x in changes if x.get('nm')==action['nm_id'] and x.get('kind') in ['bid','added','price','returned','relaunch']]
    started=campaign.get('timestamps',{}).get('started')
    if started:dates.append(event_time(started).astimezone(MSK).date())
    review=max(dates)+timedelta(days=2)
    notes.append(action['article']+': сохраняем до завершения полного дня; оценка '+review.strftime('%d.%m')+'.')
   row['post_change_note']=' '.join(notes)
 out['correction']=dict(rule='full_following_msk_day_v2',removed_actions=removed)
 return out

def current_report_context(io,source,day):
 # Read the canonical journal even when a resumable source froze its older history.
 records=list(source.get('executions',[]));seen={r.get('cache_key') for r in records}
 registry=io.get('china_agent:verified_campaign_state:v1') or {}
 if not isinstance(registry,dict):raise ValueError('Campaign registry malformed')
 pointers={}
 for cid,key in registry.items():
  if not isinstance(key,str):continue
  receipt=io.get(key) or {};after=receipt.get('after')
  if receipt.get('status')!='verified' or not isinstance(after,dict) or str(after.get('id'))!=str(cid):raise ValueError('Canonical campaign receipt not verified: '+str(cid))
  pointers[str(cid)]=key
  if key not in seen:records.append(dict(cache_key=key,payload=receipt));seen.add(key)
 from china_budget_context import read_context
 manual=read_context(io.get,datetime.now(timezone.utc))
 events=sorted(json.dumps(x,sort_keys=True,ensure_ascii=False)for x in history(records))
 return records,dict(verified_registry=pointers,history_sha256=hashlib.sha256(json.dumps(events,ensure_ascii=False).encode()).hexdigest(),manual_funding=manual,wb_writes=0)

def prepare_midday(io,day,source=None):
 source=collect(io,day,current=True) if source is None else source
 records,context=current_report_context(io,source,day)
 labels=price_map(source['catalogue']);changes=history(records);out=[]
 for batch in source['batches'].values():
  raw={r['advertId']:r for r in batch['stats']}
  for c in batch['campaigns'].get('adverts',[]):
   if never_started_draft(c):continue
   draft=False
   rec=raw.get(c['id']);d=next((x for x in (rec or {}).get('days',[]) if x['date'][:10]==day),None)
   metric=daily_metrics(d) if d else dict(ZERO) if rec else None
   if c['status']in[7,8,-1]and metric is not None and not any(metric.values()):continue
   skus={}
   for app in (d or {}).get('apps',[]):
    for n in app.get('nms',[]):
     v=skus.setdefault(n['nmId'],dict(ZERO))
     for k,x in daily_metrics(n).items():v[k]+=x
   attention=[];protected=False;placement='search' if c['settings']['placements'].get('search') else 'recommendations'
   # Only direct current SKU evidence; no 3-day actions carried into an intraday PNG.
   for n in c.get('nm_settings',[]):
    nm=n['nm_id'];p=skus.get(nm);label=labels.get(nm,{});price=label.get('price');old=n.get('bids_kopecks',{}).get(placement)
    if c['status']!=9 or not p or not isinstance(price,(int,float)) or price<=0 or type(old)is not int:continue
    # A bid change/addition today invalidates whole-day spend as a post-change exposure.
    if post_change_pending(changes,c['id'],nm,day,c):
     protected=True;continue
    if p['orders']!=0 or p['spend']<price*.05 or p['clicks']<30:continue
    article=label.get('article','')
    if not article or article.startswith('WB '):continue
    # Current-day zero orders are diagnostics only. Completed-day review below
    # supplies executable actions and its own exact current minimum checks.
    # Do not make a discarded intraday action depend on another WB minimum read.
    continue
   # Do not propose to empty a campaign via individual approvals.
   if len(attention)==len(c.get('nm_settings',[])):attention=[]
   out.append(dict(id=c['id'],name=c['settings']['name'],status=c['status'],archived_at=(c.get('timestamps')or{}).get('deleted'),draft=draft,today=metric,attention=attention,post_change_note=('По товарам после запуска/изменений полный следующий день МСК ещё не завершён; повторных действий по ним нет.' if protected else None)))
 if not out:raise ValueError('Empty midday catalogue')
 return dict(day=day,observed_at=source.get('completed_at',source['observed_at']),campaigns=out,presentation='midday_green_current_day_v1',review_context=context)
def only_completed_day_actions(bundle):
 """Intraday counters alone cannot authorize a ready SKU change."""
 import copy
 out=copy.deepcopy(bundle)
 for campaign in out['campaigns']:
  kept=[]
  for row in campaign.get('attention',[]):
   evidence=row.get('closed_day_evidence') or {}
   end=evidence.get('period_to')
   if not isinstance(end,str):continue
   try:
    closed=date.fromisoformat(end)<date.fromisoformat(out['day'])
   except ValueError:continue
   if closed and evidence.get('verified') is True and evidence.get('source_ref') and evidence.get('postclick_reviewed') is True:
    kept.append(row)
  campaign['attention']=kept
 out['recommendation_basis']='verified_completed_days_only;intraday_metrics_observational'
 return out

def completed_recommendation(r):
 return r['article']+': '+r['decision']

def recommendations(c):
 if c.get('owner_unchanged'):return ['Ничего не менять.']
 # The approved PNG contains actionable SKU instructions only. Keep waiting,
 # missing-data and unready-candidate diagnostics in the private review.
 rows=[completed_recommendation(r)for r in c.get('attention',[])if r.get('action')]
 return rows or ['Без изменений.']
def covered_totals(campaigns):
 known=[c['today'] for c in campaigns if c.get('today') is not None]
 missing=[c['id'] for c in campaigns if c.get('today') is None and not c.get('draft')]
 return dict(total=sums(known) if known else None,missing=missing,covered=len(known),campaigns=len(campaigns))

def direction_count(section,key):
 if not section or section.get('status')=='unavailable':return 'нет готовых (неполные данные)'
 ready=section.get('ready_count',section.get('count',0));pending=section.get('unready_count',0)
 return str(ready)+(' (проверяются: '+str(pending)+')'if pending else '')

def render_midday(b):
 from china_archived_report_window import midday_view
 b=midday_view(b)
 b=dict(b,campaigns=[c for c in b['campaigns'] if not c.get('draft')])
 from china_advertising_target import target_pct
 target=target_pct(b)
 def target_color(p):
  return '#111111'if not p or not p.get('amount')else '#168447'if p['spend']/p['amount']*100<=target else '#bd303e'
 W=2400;H=6500;xs=[44,480,780,1050,1650,2356];files=[];green='#196b44'
 def wrap(d,s,w,n=27):
  out=[]
  for par in str(s).split('\n'):
   line=''
   for word in par.split():
    t=(line+' '+word).strip()
    if line and d.textlength(t,font=font(n))>w:out.append(line);line=word
    else:line=t
   out.append(line)
  return out
 def canvas():
  im=Image.new('RGB',(W,H),'#edf7f0');d=ImageDraw.Draw(im);d.rectangle((0,0,W,205),fill=green)
  d.text((44,28),'Китай · промежуточный отчёт · 15:00',font=font(48,True),fill='white')
  d.text((44,100),'Текущий день: '+b['day']+' · с 00:00 МСК · цель ДРР '+format(target,'g')+'%',font=font(29,True),fill='white')
  obs=datetime.fromisoformat(b['observed_at'].replace('Z','+00:00')).astimezone(MSK).strftime('%d.%m.%Y %H:%M МСК')
  if b.get('observation_from'):obs=datetime.fromisoformat(b['observation_from']).astimezone(MSK).strftime('%d.%m.%Y %H:%M')+'–'+datetime.fromisoformat(b['observed_at']).astimezone(MSK).strftime('%H:%M МСК')
  d.text((44,150),'Фактический срез: '+obs,font=font(24),fill='white')
  sections=b.get('recommendation_directions',{})
  labels={'raise':'Повысить','add':'Добавить','reduce':'Снизить','exclude':'Исключить'}
  coverage=[]
  for key,label in labels.items():
   section=sections.get(key,{})
   state=direction_count(section,key)
   coverage.append(label+': '+state)
  d.text((44,205),' · '.join(coverage),font=font(24),fill=green)
  for i,label in enumerate(['Кампания WB','Расход, CNY','ДРР сегодня','Результат сегодня','Рекомендации']):
   for j,line in enumerate(wrap(d,label,xs[i+1]-xs[i]-30,29)):d.text((xs[i],280+j*35),line,font=font(29,True),fill=green)
  return im,d
 def finish(im,y,acts):
  f=bio.BytesIO();im.crop((0,0,W,min(H,y+30))).save(f,format='PNG');files.append(dict(family='drr',bytes=f.getvalue(),actions=acts))
 im,d=canvas();y=390;acts=[]
 for c in b['campaigns']:
  p=c['today'];draft=c['draft']
  result='Не запускалась' if draft else 'Нет данных' if p is None else 'Рекламные заказы: '+str(int(p['orders']))+'\nСумма: '+money(p['amount'])+' ¥\nКлики: '+str(int(p['clicks']))
  cells=[str(c['id'])+'\n'+c['name'],'Не запускалась' if draft else money(p['spend'] if p else None)+' ¥','Не применима' if draft else pct(p),result,'\n'.join(recommendations(c))]
  ls=[wrap(d,s,xs[i+1]-xs[i]-36) for i,s in enumerate(cells)];h=max(145,max(map(len,ls))*35+36)
  if h>4800:raise ValueError('Midday row too long')
  if y+h>5500:finish(im,y,acts);im,d=canvas();y=390;acts=[]
  d.rounded_rectangle((24,y,W-24,y+h),18,fill='white')
  for i,lines in enumerate(ls):
   for j,line in enumerate(lines):d.text((xs[i],y+18+j*35),line,font=font(27),fill=target_color(p) if i==2 else '#111111')
  acts.extend(r['action'] for r in c['attention']);y+=h+12
 coverage=covered_totals([c for c in b.get('presentation_totals_campaigns',b['campaigns'])if not c.get('draft')]);total=coverage['total']
 d.rounded_rectangle((24,y+10,W-24,y+215),18,fill=green)
 d.text((44,y+30),('ИТОГО · известная часть · текущий день' if coverage['missing'] else 'ИТОГО · Китай · только текущий день'),font=font(29,True),fill='white')
 d.text((44,y+85),'Расход: '+money(total['spend'] if total else None)+' ¥   |   ДРР: '+pct(total)+'   |   Рекламных заказов: '+str(int(total['orders']) if total else 'нет данных'),font=font(29,True),fill='white')
 if coverage['missing']:
  d.text((44,y+145),'Покрытие: '+str(coverage['covered'])+' из '+str(coverage['campaigns'])+' РК. Нет данных: '+', '.join(map(str,coverage['missing']))+'.',font=font(25),fill='white')
 foot='День не завершён; возможна поздняя атрибуция. ДРР = сумма расходов / сумму рекламных заказов до скидок WB. Нет заказов — ДРР не вычисляется. Атрибуция не равна выкупам и прибыли. Только новые действия этого PNG исполняются после отдельного ответа «Сделай всё»; автоматических изменений нет.'
 for j,line in enumerate(wrap(d,foot,W-88,24)):d.text((44,y+240+j*31),line,font=font(24),fill='#536b79')
 finish(im,y+272+len(wrap(d,foot,W-88,24))*31,acts)
 for i,f in enumerate(files,1):f.update(kind='drr:'+str(i).zfill(3),page=i,total=len(files))
 return files
def run():
 if os.environ.get('GITHUB_REPOSITORY')!='Ekaterina11098/scheduled-worker' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise ValueError('Public main only')
 from china_advertising_state import AdvertisingIO as IO
 from china_advertising_delivery import deliver,telegram_sender
 from china_daily_ad_actions import plan,bind
 io=IO();day=datetime.now(MSK).date().isoformat();key='china_agent:advertising_midday_delivery:'+day+':ready-v2'
 if (io.get('china_agent:advertising_midday_delivery:'+day+':v1')or{}).get('status')=='skipped_by_owner':print('skipped_by_owner');return
 delivery_status=(io.get(key) or {}).get('status')
 if delivery_status=='skipped_by_owner':print('skipped_by_owner');return
 if delivery_status=='delivered':print('already_delivered');return
 from china_midday_owner_snapshot import publish as publish_owner_snapshot
 if publish_owner_snapshot(io,day)is not None:return
 if datetime.now(MSK).hour<15:
  from china_midday_completed_review import attach,include_closed
  current=include_closed(io,collect(io,day,current=True),day)
  prepared=attach(io,prepare_midday(io,day,current),day)
  if prepared.get('economic_review_complete')is not True:raise ValueError('Preparation requires full verification')
  print(json.dumps(dict(status='fully_prepared_no_delivery',day=day,wb_writes=0,telegram_calls=0)));return
 art='china_agent:advertising_midday_artifacts:'+day+':ready-v2';saved=io.get(art)
 if not saved:
  from china_midday_completed_review import attach,include_closed,merge_completed
  current=include_closed(io,collect(io,day,current=True),day)
  completed_key='china_agent:advertising_midday_completed:'+day+':v1'
  done=io.get(completed_key)or{}
  review=done.get('review')or{}
  resume=io.get('china_agent:advertising_midday_resume:'+day+':v1')or{}
  def facts(v):return {k:x for k,x in (v or{}).items()if k!='observed_at'}
  exact_recovery=resume.get('enabled')and facts(done.get('source',{}).get('full_growth_inputs'))==facts(resume.get('full_input'))and facts(io.get(resume['source_key']))==facts(resume.get('full_input'))
  def states(source):
   return {str(c['id']):{k:c.get(k)for k in ('status','currency','bid_type','settings','nm_settings')}for batch in source.get('batches',{}).values()for c in batch.get('campaigns',{}).get('adverts',[])}
  same_campaign_state=states(current)==(done.get('campaign_states')or states(done.get('source',{})))
  from china_midday_rules_review import enabled as no_model_enabled
  checked_review=review.get('midday_review',{}).get('validation_revision')=='ready_candidates_v2'and (review.get('codex_analysis',{}).get('transport')=='responses_bounded_advertising_v3_full_scope'or (no_model_enabled(io)and review.get('midday_review',{}).get('backend')=='owner_selected_full_checks_no_model'))
  reusable=done.get('status')=='complete'and review.get('economic_review_complete')is True and checked_review and same_campaign_state and (exact_recovery or (datetime.now(timezone.utc)-datetime.fromisoformat(done['observed_at'].replace('Z','+00:00'))).total_seconds()<1200)
  prepared=prepare_midday(io,day,current)
  reusable=reusable and prepared.get('review_context',{}).get('history_sha256')==done.get('input_review_context',{}).get('history_sha256')
  b=only_completed_day_actions(merge_completed(prepared,review,completed_key)if reusable else attach(io,prepared,day));files=[]
  for i,f in enumerate(render_midday(b)):
   p=plan(io,day,f,i,slot='midday-ready-v2')
   files.append(dict(kind=f['kind'],family=f['family'],page=f['page'],total=f['total'],plan_id=p['plan_id'],plan_sha256=p['plan_sha256'],action_count=len(p['items']),b64=base64.b64encode(f['bytes']).decode()))
  saved=dict(day=day,status='frozen',bundle=b,files=files,validation_revision='full_scope_closed_costs_v3')
  if not io.create(art,saved):saved=io.get(art)
 if saved.get('validation_revision')!='full_scope_closed_costs_v3':raise ValueError('Superseded report validation revision')
 if saved.get('day')!=day or saved.get('status')!='frozen':raise ValueError('Midday artifact scope mismatch')
 if saved.get('bundle',{}).get('economic_review_complete')is not True:raise ValueError('Full economic validation required before Telegram')
 from china_midday_rules_review import enabled as no_model_enabled
 rules_checked=no_model_enabled(io)and saved['bundle'].get('midday_review',{}).get('backend')=='owner_selected_full_checks_no_model'
 if saved['bundle'].get('codex_analysis',{}).get('transport')!='responses_bounded_advertising_v3_full_scope'and not rules_checked:raise ValueError('Complete catalogue checks required before Telegram')
 if covered_totals(saved['bundle']['campaigns'])['missing']and not(rules_checked and (io.get('china_agent:advertising_midday_review_policy:v1')or{}).get('show_unavailable_statistics')is True):raise ValueError('Incomplete current campaign coverage; no partial report')
 files=[]
 for f in saved['files']:
  cap='Китай · промежуточный отчёт · '+day+' · '+str(f['page'])+'/'+str(f['total'])+'. '
  if (io.get('china_agent:advertising_midday_delivery:'+day+':v1')or{}).get('status')=='delivered':cap+='Уточнённые готовые рекомендации. '
  cap+=('Ответьте «Сделай всё» для '+str(f['action_count'])+' новых действий только этого PNG.' if f['action_count'] else 'Новых действий для исполнения нет.')
  files.append(dict(f,bytes=base64.b64decode(f['b64'],validate=True),caption=cap))
 r=deliver(io,day,files,telegram_sender(io),binder=lambda f,r:bind(io,f,r),delivery_key=key,expected_families={'drr'})
 print(json.dumps(dict(status=r['status'],day=day,wb_writes=0)))
if __name__=='__main__':
 try:run()
 except ValueError as error:
  conflict=getattr(error,'decision_conflict',None)
  if conflict:
   from china_advertising_state import AdvertisingIO
   io=AdvertisingIO();row=conflict['candidate']
   key='china_agent:decision_conflict:v1:'+datetime.now(MSK).date().isoformat()+':'+str(row['campaign_id'])+':'+str(row['nm_id'])+':'+row['facts_sha256']
   if io.get(key)is None:io.create(key,conflict)
  raise
