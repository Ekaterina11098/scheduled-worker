"""OOO report-only worker. No model credentials or mutation endpoints."""
import os,json,datetime,re,runpy,tempfile,base64,hashlib,time
from pathlib import Path
from china_codex_cloud import DB as RawDB,stamp
from urllib.error import HTTPError,URLError
from ooo_daily_review import review
from ooo_composition_review import context as composition_context
from ooo_report_executor import Executor,validate
MSK=datetime.timezone(datetime.timedelta(hours=3))
class ReadRetryDB:
 def __init__(self,db):self.db=db
 def __getattr__(self,name):return getattr(self.db,name)
 def read(self,fn):
  for attempt in range(3):
   try:return fn()
   except (HTTPError,URLError,TimeoutError,ConnectionError)as error:
    if isinstance(error,HTTPError)and error.code!=429 and not 500<=error.code<=599:raise
    if attempt==2:raise
    time.sleep(2*(attempt+1))
 def get(self,key):return self.read(lambda:self.db.get(key))
 def api(self,method,*args,**kw):
  if method=='GET':return self.read(lambda:self.db.api(method,*args,**kw))
  return self.db.api(method,*args,**kw)
def DB():return ReadRetryDB(RawDB())
def execute(code,path):
 path.write_text(code,encoding='utf-8');return runpy.run_path(str(path),run_name='__main__')
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'))

class ReportNotReady(RuntimeError):pass
def preflight_proposal_plan(z,a):
 """Use the executor's pure preparation before rendering/binding a new report."""
 manifest={'cabinet':'token_1','currency':'KGS','actions':[{k:v for k,v in x.items()if k!='article'}for x in z['actions']],'topups':z['funding'],'other_changes':[]}
 if not manifest['actions']and not manifest['topups']:return
 validate(manifest)
 ids={x['cid']for x in manifest['actions']}|{x['cid']for x in manifest['topups']}
 before={str(cid):a['configurations'][str(cid)]for cid in ids}
 Executor(db=object(),token='unused-pure-preflight',request=lambda *args,**kwargs:None).prepare(manifest,before)

def pause_rendering(renderer):
 """Show campaign pauses explicitly; no invented SKU or hidden action."""
 renderer=renderer.replace("for x in z['actions']:\n key=","for x in z['actions']:\n if x['kind']=='pause_campaign':continue\n key=",1)
 renderer=renderer.replace("  label=v['article']","  if v['kind']=='pause_campaign':rows.append('Приостановить РК.');continue\n  label=v['article']",1)
 return renderer
REQUIRED_CAMPAIGNS={39605581,39605579,40385586,41515989,41516310,41516903,41517233,41517533,39605582}
def require_complete_statistics(rows,days,configurations=None):
 by_id={r['advertId']:r for r in rows}
 missing=[]
 required=REQUIRED_CAMPAIGNS if configurations is None else {int(cid)for cid,cfg in configurations.items()if cfg.get('status')!=7}
 for cid in sorted(required):
  campaign=by_id.get(cid,{})
  dated={r.get('date','')[:10]:r for r in campaign.get('days',[])}
  for day in days:
   created=(configurations or{}).get(str(cid),{}).get('timestamps',{}).get('created','')[:10]
   if created and day<created:continue # Not created yet is not a missing observation.
   row=dated.get(day)
   if campaign.get('currency')!='KGS'or row is None or any(type(row.get(k))not in(int,float)or row[k]<0 for k in ('sum','sum_price','orders','clicks','views')):
    missing.append([cid,day])
 if missing:raise ReportNotReady('Report blocked: required campaign/day statistics incomplete; no delivery')
 return {'status':'passed','campaign_ids':sorted(required),'policy':'nonarchived_rows_v2','days':days}

def worker(slot,day=None,verify=False,prepare_only=False):
 db=DB();day=day or datetime.datetime.now(MSK).date().isoformat();date=datetime.date.fromisoformat(day)
 root='ooo_agent:'+('morning:'+day if slot=='morning' else 'midday:'+day+':1500')
 delivery=db.get(root+':telegram:execution')or{}
 if delivery and not verify:
  if delivery.get('status')=='verified':return {'status':'already_verified','root':root}
 policy=db.get('ooo_agent:daily_reports:v1:policy')or{}
 if policy.get('enabled')is not True:raise PermissionError('Report delivery policy disabled')
 assets=json.loads((Path(__file__).parent/'ooo_report_templates.json').read_text(encoding='utf-8'))
 # Reuse immutable ready artifacts; do not recollect or rerender after preflight failures.
 if not verify and (db.get(root+':report')or{}).get('status')=='ready':
  if(db.get(root+':report').get('delivery_quality')or{}).get('status')!='passed':raise RuntimeError('Report blocked: prepared artifact has no complete-data approval')
  if prepare_only:return {'status':'already_prepared'}
  with tempfile.TemporaryDirectory()as temp:
   execute(assets['sender'if slot=='morning'else'midsender'].replace('2026-11-11',day),Path(temp)/'send.py')
  final=db.get(root+':telegram:execution')or{}
  if final.get('status')!='verified':raise RuntimeError('Delivery pending; immutable receipts retained')
  return {'status':'verified','receipts':final.get('receipts')}
 with tempfile.TemporaryDirectory()as temp:
  R=Path(temp);(R/'work/china_logic_review').mkdir(parents=True);(R/'outputs').mkdir()
  for name in ['china_advertising_v2_png.py','china_advertising_directions.py','china_advertising_midday.py']:(R/'work/china_logic_review'/name).write_text(assets[name],encoding='utf-8')
  def dated(code,base,offsets):
   mapping={k:(date+datetime.timedelta(days=v)).isoformat()for k,v in offsets.items()}
   return re.sub('|'.join(map(re.escape,mapping)),lambda m:mapping[m.group()],code)
  collector=dated(assets['collector'],'2026-11-12',{'2026-11-12':0,'2026-11-11':-1,'2026-11-09':-3,'2026-10-29':-14,'2026-10-15':-28,'2026-10-28':-15})
  # Resume only unfinished read stages; returned evidence and completed stages are immutable.
  collector=collector.replace("if db.get(KEY):print('Existing dated collector/evidence retained');return","prior_state=db.get(KEY)\n if prior_state and prior_state.get('status')=='finished' and all(v.get('status')=='complete' for v in prior_state.get('sources',{}).values()):return")
  collector=collector.replace("db.once(KEY,state)","state=prior_state or state\n if not prior_state:db.once(KEY,state)")
  collector=collector.replace("def read(label,fn):\n  try:","def read(label,fn):\n  if state['sources'].get(label,{}).get('status')=='complete':return\n  try:")
  collector=collector.replace("not set(IDS)<={r['advertId']for r in rows}or ","")
  key='ooo_agent:morning:'+day+':evidence'
  if not verify:execute(collector,R/'work/collector.py')
  evidence=db.get(key)or{}
  if evidence.get('status')!='finished' or any(v.get('status')!='complete'for v in evidence.get('sources',{}).values()):
   if verify:return {'status':'verification_deferred_incomplete_sources'}
   raise RuntimeError('Incomplete morning sources; retained for same worker recovery')
  (R/'work/ooo_morning_20261111.json').write_text(json.dumps(evidence),encoding='utf-8')
  model=db.get('ooo_agent:daily_reports:v1:model')or{}
  reference=db.get('ooo_agent:daily_reports:v1:rub_cost_reference')or{}
  (R/'work/ooo_rub_cost_reference.json').write_text(json.dumps(reference),encoding='utf-8')
  (R/'work/ooo_full_plan_model.json').write_text(json.dumps(model),encoding='utf-8')
  analyzer=dated(assets['analyzer'],'2026-11-11',{'2026-11-11':0,'2026-11-10':-1,'2026-11-08':-3})
  execute(analyzer,R/'work/analyzer.py');a=json.loads((R/'work/ooo_morning11_analysis.json').read_text(encoding='utf-8'))
  a['verified_bid_changes']=[]
  approvals=db.api('GET','telegram_api_cache',{'cache_key':'like.ooo_agent:sol_dialog:v1:approved_report:*','payload->>status':'eq.verified','select':'payload','limit':1000})
  for row in approvals:
   approval=row['payload'];verified=approval.get('execution',{}).get('verified_at')
   if verified:
    for action in approval.get('manifest',{}).get('actions',[]):
     if action.get('nm')is not None:a['verified_bid_changes'].append({'cid':action['cid'],'nm':action['nm'],'at':verified})
  for cid in a['configurations']:a['campaigns'].setdefault(cid,{p:{}for p in ['day','three','fourteen','today']})
  a['composition_context']=composition_context(db,a['configurations'],evidence['sources']['configurations']['observed_at'],evidence,day,persist=not verify)
  z=review(a,evidence,day)
  preflight_proposal_plan(z,a)
  quality=None
  if slot=='morning':quality=require_complete_statistics(evidence['sources']['advertising14']['data'],[(date-datetime.timedelta(days=i)).isoformat()for i in (3,2,1)],a['configurations'])
  (R/'work/ooo_morning12_analysis.json').write_text(json.dumps(a),encoding='utf-8');(R/'work/ooo_morning12_review.json').write_text(json.dumps(z),encoding='utf-8')
  if slot=='morning':
   renderer=assets['renderer'].replace('def native(p):return {','def native(p):return None if not p else {');period=[(date-datetime.timedelta(days=i)).isoformat()for i in(3,2,1)]
   renderer=renderer.replace("['2026-11-09','2026-11-10','2026-11-11']",repr(period)).replace('2026-11-12_actions',day+'_actions')
   caption=datetime.datetime.fromisoformat(evidence['finished_at']).astimezone(MSK).strftime('%d.%m.%Y %H:%M МСК')+' · когорта06.11 · KGS'
   renderer=renderer.replace('12.11.2026 · 09–11.11 свежие · когорта 06.11 · KGS',caption)
   renderer=renderer.replace('cid in [41516903,41517233]','str(cid) in z["internal_analysis"]["missing_required_day"]')
   renderer=renderer.replace("if c['id']==39605581:","if any(f['cid']==c['id'] for f in z['funding']):")
   renderer=renderer.replace('budget_reserve_amount=1200','budget_reserve_amount=next(f["amount_kgs"] for f in z["funding"]if f["cid"]==c["id"])')
   renderer=pause_rendering(renderer)
   renderer=renderer.replace("==0\n# No China", "+sum(v['kind']=='pause_campaign'for v in z['actions'])==len(z['actions'])\n# No China")
   renderer=renderer.replace("'action_count':0","'action_count':len(z['actions'])")
   renderer=renderer.replace("'Исключить из РК.'if v['kind']=='exclude_sku'else('Рекомендации'if v['placement']=='recommendations'else'Поиск')+': снизить 3,60 → 3,25 KGS.'","'Исключить из РК.'if v['kind']=='exclude_sku'else('Рекомендации'if v['placement']=='recommendations'else'Поиск')+': снизить '+format(v['from_minor']/100,'.2f').replace('.',',')+' → '+format(v['to_minor']/100,'.2f').replace('.',',')+' KGS.'")
   missing=z['internal_analysis']['missing_required_day'];renderer=renderer.replace('Нет полной строки WB у РК 41516903 и 41517233','Пропуски WB: '+(', '.join(missing)if missing else 'нет'))
   execute(renderer,R/'work/render.py');kinds=['advertising','budgets'];files=[R/'outputs'/('VESCHI_OOO_'+k+'_'+day+'_actions_only.png')for k in kinds]
  else:
   ids=sorted(map(int,a['configurations']))
   request={'read_only':True,'cabinet':'token_1','day':day,'campaign_ids':ids}
   if not verify and not db.get(root+':request'):db.once(root+':request',request)
   reader=assets['midreader'].replace('2026-11-11',day)
   if not verify:execute(reader,R/'work/readmid.py')
   s=db.get(root+':read')or{}
   if not s.get('data')or not s.get('steps'):raise RuntimeError('Current-day source unavailable')
   a['configurations'].update(s.get('current_configurations',{}))
   current_context=composition_context(db,s.get('current_configurations',{}),s.get('configurations_observed_at',s.get('observed_at',stamp())),evidence,day,persist=not verify)
   z['internal_analysis']['intraday_composition_context']=current_context
   for cid,cfg in s.get('current_statuses',{}).items():a['configurations'].setdefault(cid,cfg)
   quality=require_complete_statistics(s['data'],[day],s.get('current_statuses')or a['configurations'])
   s.update(day=day,observed_at=s['steps']['0']['observed_at'],status='partial',missing_ids=sorted(set(s['steps']['0']['requested_ids'])-{c['advertId']for c in s['data']}))
   (R/'work/ooo_midday11_current.json').write_text(json.dumps(s),encoding='utf-8');(R/'work/ooo_morning11_review.json').write_text(json.dumps({'actions':[],'funding':[]}),encoding='utf-8')
   (R/'work/ooo_morning11_analysis.json').write_text(json.dumps(a),encoding='utf-8')
   renderer=assets['midrenderer'].replace("source['day']=='2026-11-11'","source['day']=="+repr(day)).replace('VESCHI_OOO_midday_2026-11-11.png','VESCHI_OOO_midday_'+day+'.png')
   execute(renderer,R/'work/rendermid.py');kinds=['midday'];files=[R/'outputs'/('VESCHI_OOO_midday_'+day+'.png')];z['actions']=[];z['funding']=[]
  if verify:
   return {'status':'render_verified','images':len(files),'sizes':[p.stat().st_size for p in files],'actions':len(z['actions']),'funding':z['funding'],'catalogue':len(a['rows'])}
  def once(k,v):
   if not db.get(k):db.once(k,v)
  images=[]
  for kind,path in zip(kinds,files):
   raw=path.read_bytes();encoded=base64.b64encode(raw).decode();keys=[]
   for i in range(0,len(encoded),40000):
    k=root+':artifact:'+kind+':'+str(i//40000);keys.append(k);once(k,{'data':encoded[i:i+40000]})
   images.append({'kind':kind,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'chunk_keys':keys})
  raw=canonical(z).encode();encoded=base64.b64encode(raw).decode();keys=[]
  for i in range(0,len(encoded),40000):
   k=root+':analysis:'+str(i//40000);keys.append(k);once(k,{'data':encoded[i:i+40000]})
  manifest={'cabinet':'token_1','currency':'KGS','actions':[{k:v for k,v in x.items()if k!='article'}for x in z['actions']],'topups':z['funding'],'other_changes':[]}
  plan=('morning-'+day)if slot=='morning'else('midday-'+day+'-1500')
  report={'status':'ready','delivery_quality':quality,'analysis':{'full_analysis':{'encoding':'base64-json-utf8','sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'chunk_keys':keys}},'wb_writes':0,'model_calls':0}
  once(root+':report',report);once(root+':telegram:input',{'owner_approved':True,'chat_id':-1003987998401,'kinds':kinds,'images':images})
  once('ooo_agent:sol_dialog:v1:publication:'+plan,{'status':'prepared','plan_id':plan,'chat_id':-1003987998401,'manifest':manifest,'manifest_sha256':hashlib.sha256(canonical(manifest).encode()).hexdigest(),'expires_at':(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=17)).isoformat(),'artifact_sha256':[x['sha256']for x in images],'receipt_keys':[root+':telegram:delivery:'+k for k in kinds]})
  if prepare_only:return {'status':'prepared','images':len(images)}
  sender=assets['sender'if slot=='morning'else'midsender'].replace('2026-11-11',day);execute(sender,R/'work/send.py')
  final=db.get(root+':telegram:execution')or{}
  if final.get('status')!='verified':raise RuntimeError('Delivery requires attention; never replay unknown attempt')
  return {'status':'verified','receipts':final.get('receipts')}
def warm_midday(day):
 db=DB();root='ooo_agent:midday:'+day+':1500'
 if (db.get(root+':read')or{}).get('warm_completed_at'):return {'status':'configurations_already_prepared'}
 policy=db.get('ooo_agent:daily_reports:v1:policy')or{}
 if policy.get('enabled')is not True:raise PermissionError('Report policy disabled')
 evidence=db.get('ooo_agent:morning:'+day+':evidence')or{}
 configs=evidence.get('sources',{}).get('configurations',{}).get('data',{})
 ids=sorted(map(int,configs))
 if not ids:raise ReportNotReady('Morning campaign discovery not ready for configuration preparation')
 if not db.get(root+':request'):db.once(root+':request',{'read_only':True,'cabinet':'token_1','day':day,'campaign_ids':ids})
 assets=json.loads((Path(__file__).parent/'ooo_report_templates.json').read_text(encoding='utf-8'))
 previous=os.environ.get('OOO_REPORT_CONFIG_WARM_ONLY');os.environ['OOO_REPORT_CONFIG_WARM_ONLY']='1'
 try:
  with tempfile.TemporaryDirectory()as temp:execute(assets['midreader'].replace('2026-11-11',day),Path(temp)/'warm.py')
 finally:
  if previous is None:os.environ.pop('OOO_REPORT_CONFIG_WARM_ONLY',None)
  else:os.environ['OOO_REPORT_CONFIG_WARM_ONLY']=previous
 if not(db.get(root+':read')or{}).get('warm_completed_at'):raise ReportNotReady('Configuration preparation pending provider quota')
 return {'status':'configurations_prepared'}

def send_target(now,slot):
 hour,minute=(7,30)if slot=='morning'else(15,0)
 return now.replace(hour=hour,minute=minute,second=0,microsecond=0)

def arm_ready_report(slot,now):
 root='ooo_agent:'+('morning:'+now.date().isoformat()if slot=='morning'else'midday:'+now.date().isoformat()+':1500')
 delay=(send_target(now,slot)-now).total_seconds()
 if 0<delay<=600 and(DB().get(root+':report')or{}).get('status')=='ready':
  while datetime.datetime.now(MSK)<send_target(now,slot):time.sleep(min(20,max(.1,(send_target(now,slot)-datetime.datetime.now(MSK)).total_seconds())))
  return datetime.datetime.now(MSK)
 return now

def run():
 if os.environ.get('OOO_REPORT_VERIFY_ONLY')=='1':
  db=DB();results={};today=datetime.datetime.now(MSK).date()
  # A release-time offline rendering test is not a claim that today's data exists.
  # Project only state flags from the DB, then retrieve one complete dated cache.
  dates=[(today-datetime.timedelta(days=i)).isoformat() for i in range(15)]
  labels=('campaign_list','prices','moysklad','funnel14','advertising14','configurations','budgets','cohort')
  morning_keys={day:'ooo_agent:morning:'+day+':evidence' for day in dates}
  midday_keys={day:'ooo_agent:midday:'+day+':1500:read' for day in dates}
  def meta(keys,projection):
   rows=db.api('GET','telegram_api_cache',{'cache_key':'in.('+','.join(keys.values())+')','select':'cache_key,status:payload->>status'+projection})
   return {row['cache_key']:row for row in rows}
  mornings=meta(morning_keys,''.join(','+label+':payload->sources->'+label+'->>status' for label in labels))
  middays=meta(midday_keys,'')
  complete={day for day in dates if mornings.get(morning_keys[day],{}).get('status')=='finished' and all(mornings[morning_keys[day]].get(label)=='complete' for label in labels)}
  for slot in('morning','midday'):
   for day in dates:
    if day not in complete or (slot=='midday' and middays.get(midday_keys[day],{}).get('status')!='complete'):continue
    try:result=worker(slot,day=day,verify=True)
    except ReportNotReady:
     print(json.dumps({'verification_skipped_incomplete_statistics':day,'slot':slot}))
     continue
    if result.get('status')!='render_verified':continue
    results[slot]=dict(result,verified_date=day,today_source_available=day==today.isoformat());break
   else:raise RuntimeError('No complete dated cache for offline render verification: '+slot)
  print(json.dumps(results));return
 now=datetime.datetime.now(MSK);due=[]
 if(now.hour,now.minute)>=(6,0):due.append('morning')
 if(now.hour,now.minute)>=(13,40):due.append('midday')
 failures=[]
 for slot in due:
  now=arm_ready_report(slot,datetime.datetime.now(MSK))
  prepare_only=now<send_target(now,slot)
  retry_key='ooo_agent:daily_reports:v1:retry:'+now.date().isoformat()+':'+slot
  retry=DB().get(retry_key)or{}
  if retry.get('after',0)>now.timestamp():continue
  try:
   result=warm_midday(now.date().isoformat())if slot=='midday'and(now.hour,now.minute)<(14,50)else worker(slot,prepare_only=prepare_only)
   if result.get('status')in('prepared','already_prepared'):
    current=datetime.datetime.now(MSK)
    if 0<(send_target(current,slot)-current).total_seconds()<=600:
     now=arm_ready_report(slot,current);result=worker(slot,prepare_only=now<send_target(now,slot))
   print(json.dumps(result))
   if DB().get(retry_key):DB().update(retry_key,{'status':'recovered','attempt':0,'after':0,'recovered_at':stamp()})
  except Exception as error:
   db=DB();attempt=int(retry.get('attempt',0))+1
   delay=min(1800,300*2**min(attempt-1,3))
   next_try=min(now.timestamp()+delay,send_target(now,slot).timestamp())if prepare_only else now.timestamp()+delay
   value={'attempt':attempt,'after':next_try,'status':'retry_scheduled','last_failure_at':stamp(),'error_type':type(error).__name__}
   db.update(retry_key,value)if db.get(retry_key)else db.once(retry_key,value)
   if prepare_only or isinstance(error,ReportNotReady):
    failures.append(slot);continue
   day=now.date().isoformat();key='ooo_agent:daily_reports:v1:attention:'+day+':'+slot
   if not db.get(key):
    import requests
    binding=db.get('ooo_agent:telegram_group:v1')or{}
    if binding.get('status')=='verified'and binding.get('chat_id')==-1003987998401:
     receipt={'status':'submitting','at':stamp(),'chat_id':-1003987998401};db.once(key,receipt)
     try:
      r=requests.post('https://api.telegram.org/bot'+os.environ['OOO_TELEGRAM_BOT_TOKEN']+'/sendMessage',json={'chat_id':-1003987998401,'text':'Отчёт ООО '+day+(' утренний'if slot=='morning'else' дневной')+': подготовка или доставка требует проверки. Принятые и неопределённые отправки не повторяются.'},timeout=(10,30),allow_redirects=False)
      result=r.json().get('result',{})if r.status_code==200 else{}
      receipt.update(status='sent'if type(result.get('message_id'))is int and result.get('chat',{}).get('id')==-1003987998401 else'uncertain',message_id=result.get('message_id'))
     except Exception:receipt.update(status='uncertain')
     db.update(key,receipt)
   failures.append(slot)
 if failures:raise RuntimeError('Report slots pending: '+','.join(failures))
if __name__=='__main__':run()
