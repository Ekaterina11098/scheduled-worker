"""Replace exactly two existing China reports. DB/TG transport only; no WB capability."""
import os,json,copy,base64,hashlib,time
from datetime import datetime,timezone,timedelta
from urllib.parse import urlencode,urlparse
import requests
from china_loss_control import digest,PLAN
from china_report_buttons import prepare,claim,domain
from china_daily_report_validity import publish
ROOT='china_agent:owner_report_replace:2026-11-30:r4'
ART='china_agent:advertising_artifacts:2026-11-30:v2'
DEL='china_agent:advertising_delivery:2026-11-30:v1'
BIND='china_agent:daily_ad_message:v2:'
BUTTON='china_agent:report_buttons:v1:'
CHAT=-1004342917488;BOT=8780468043
def now():return datetime.now(timezone.utc).isoformat()
class IO:
 def __init__(self):
  self.sb=os.environ['SUPABASE_URL'].rstrip('/');assert self.sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
  self.secret=os.environ['SUPABASE_SECRET_KEY'];self.bot=os.environ['CHINA_TELEGRAM_BOT_TOKEN'];self.session=requests.Session()
 def db(self,path,method='GET',body=None,prefer=None):
  assert path.split('?')[0]=='telegram_api_cache','DB cache only'
  r=self.session.request(method,self.sb+'/rest/v1/'+path,headers={'apikey':self.secret,**({} if (self.secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (self.secret)}),'Prefer':prefer or'return=representation'},json=body,timeout=(10,100))
  if not r.ok:raise RuntimeError('Report state HTTP '+str(r.status_code))
  return r.json()if r.content else None
 def get(self,key):
  rows=self.db('telegram_api_cache?'+urlencode({'cache_key':'eq.'+key,'select':'payload'}));assert len(rows)<=1;return rows[0]['payload']if rows else None
 def create(self,key,v):
  rows=self.db('telegram_api_cache?on_conflict=cache_key','POST',dict(cache_key=key,payload=v,updated_at=now(),expires_at='2036-11-30T00:00:00Z'),'resolution=ignore-duplicates,return=representation')
  return bool(rows)
 def put(self,key,v):
  self.db('telegram_api_cache?on_conflict=cache_key','POST',dict(cache_key=key,payload=v,updated_at=now(),expires_at='2036-11-30T00:00:00Z'),'resolution=merge-duplicates,return=minimal')
  if self.get(key)!=v:raise RuntimeError('Report state verification mismatch')
 def archive(self,key,v):
  old=self.get(key)
  if old is None:
   if not self.create(key,v):raise RuntimeError('Concurrent archive')
  elif old!=v:raise RuntimeError('Immutable archive differs')
 def tg(self,method,data=None,files=None):
  assert method in('getMe','editMessageMedia')
  if method=='editMessageMedia':assert data['chat_id']==CHAT and data['message_id']in(1188,1189)
  r=self.session.post('https://api.telegram.org/bot'+self.bot+'/'+method,data=data,files=files,timeout=(10,60))
  try:return r.json()
  except Exception:raise RuntimeError('Telegram non-JSON response uncertain')from None
def prepare_all(io,p):
 assert p['status']=='approved_for_publication_only'and p['authorization']=='owner_codex_replace_both_reports_20261130'and p['owner_id']==5122667182 and p['total_cny']==1300 and p['execution_authorized']is False
 assert p['chat_id']==CHAT and p['bot_id']==BOT and p['wb_writes']==0
 me=io.tg('getMe');assert me.get('ok')and me['result']['id']==BOT
 files=p['files'];assert len(files)==2 and {f['message_id']for f in files}=={1188,1189}
 ready=[]
 for f in files:
  b64=''.join(io.get(ROOT+':chunk:'+f['family']+':'+str(n))['b64']for n in range(f['chunk_count']))
  raw=base64.b64decode(b64,validate=True);assert hashlib.sha256(raw).hexdigest()==f['sha256']and len(b64)==f['b64_length']
  assert raw[:8]==b'\x89PNG\r\n\x1a\n'
  ready.append((f,b64,raw))
 ads=next(f['items']for f in files if f['family']=='drr');bud=next(f['items']for f in files if f['family']=='budgets')
 assert len(ads)==32 and len(bud)==7 and sum(i['amount_cny']for i in bud)==1300
 assert sum(i['kind']=='ad_add_sku'for i in ads)==1
 assert not any(i['kind']=='ad_exclude_sku'and i['nm_id']in[1535337775,1473242579,1473244357]for i in ads)
 assert not any(i['campaign_id']==42088552 or i['campaign_id']==42068228 and i.get('nm_id')==1473245513 for i in ads+bud)
 return ready
def run():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker'and os.environ['GITHUB_REF']=='refs/heads/main'
 io=IO();p=io.get(ROOT+':input');ready=prepare_all(io,p)
 state=io.get(ROOT)
 if state and state.get('status')=='completed':
  print(json.dumps({'status':'completed_already','message_ids':[1188,1189],'wb_writes':0}));return
 if not state:
  art=io.get(ART);delivery=io.get(DEL)
  assert art['status']=='frozen'and delivery['status']=='delivered'
  for f,_,_ in ready:
   part=next(q for q in delivery['parts']if q['kind']==f['kind'])
   assert part['status']=='sent'and part['message_id']==f['message_id']and part['receipt']['chat']['id']==CHAT and part['receipt']['from']['id']==BOT
   binding=io.get(BIND+str(f['message_id']));old=io.get(PLAN+binding['plan_id'])
   io.archive(ROOT+':before_binding:'+str(f['message_id']),binding);io.archive(ROOT+':before_plan:'+str(f['message_id']),old)
  io.archive(ROOT+':before_artifacts',art);io.archive(ROOT+':before_delivery',delivery)
  state={'status':'prepared','parts':[],'created_at':now(),'wb_writes':0,'telegram_sends':0,'telegram_edits':0}
  assert io.create(ROOT,state)
 # Old confirmations and new confirmations must never overlap.
 for f,_,_ in ready:
  old=io.get(ROOT+':before_plan:'+str(f['message_id']))
  claim(io,old['plan_id'],domain(old['items']),'replacement:'+ROOT)
  old.update(invalidated_at=state['created_at'],invalidation_reason='Owner282 removal and complete unreliable cohort review; report replaced',replacement_revision=ROOT)
  io.put(PLAN+old['plan_id'],old)
  token=hashlib.sha256((old['plan_id']+':'+old['plan_sha256']+':'+f['family']).encode()).hexdigest()[:24]
  oldbuttons=io.get(BUTTON+'plan:'+token)
  if oldbuttons:
   oldbuttons.update(status='revoked',invalidation_reason='Owner-approved report replacement',replacement_revision=ROOT);io.put(BUTTON+'plan:'+token,oldbuttons)
 plans={}
 for f,_,_ in ready:
  family=f['family'];pid='daily-2026-11-30-owner-r4-'+family+'-0'
  value=dict(plan_id=pid,chat_id=CHAT,bot_id=BOT,execution_kind='daily_ad_actions_v2',family=family,created_at=state['created_at'],expires_at='9999-12-31T23:59:59+00:00',validity_mode='until_replaced',report_generation='daily-2026-11-30-owner-r4-'+family,items=f['items'],plan_sha256=digest(f['items']),report_message_ids=[f['message_id']],price_changes=False,auto_topup=False,period_to='2026-11-30',owner_revision=ROOT,invalidated_at=state['created_at'],invalidation_reason='Report replacement in progress')
  old=io.get(PLAN+pid)
  if old is None:assert io.create(PLAN+pid,value)
  elif old.get('owner_revision')!=ROOT or old['items']!=f['items']:raise ValueError('Frozen revision plan differs')
  else:value=old
  preview=copy.deepcopy(value);preview.pop('invalidated_at',None);preview.pop('invalidation_reason',None)
  keyboard=prepare(io,preview,family);assert keyboard
  plans[family]=(value,keyboard)
 ads=next(f['items']for f in p['files']if f['family']=='drr')
 for item in next(f['items']for f in p['files']if f['family']=='budgets'):
  contract=dict(status='ready_for_human_confirmation',campaign_id=item['campaign_id'],maximum_funding_cny=item['amount_cny'],action_sha256=digest([item]),risk_disclosed_before_confirmation=True,grants_action_permission=False,period_to='2026-11-29',expires_at='2026-12-01T12:00:00+00:00',required_actions=[i for i in ads if i['campaign_id']==item['campaign_id']],source_request=ROOT+':input',profit_proven=False)
  io.archive(item['owner_cash30_contract'],contract)
 state['status']='editing';io.put(ROOT,state)
 for f,b64,raw in ready:
  family=f['family'];plan,keyboard=plans[family]
  journal=next((q for q in state['parts']if q['kind']==f['kind']),None)
  if journal and journal['status']in('submitting','uncertain'):raise RuntimeError('Uncertain Telegram edit; no blind replay')
  if journal and journal['status']=='edited':continue
  if journal:raise RuntimeError('Previous rejected edit requires explicit recovery')
  caption=('Китай · реклама · 30.11.2026 · 282, 98, 468, 28 и 025 оставить без изменений. 32 предложения: 5 повышений, 1 возврат, 8 снижений, 18 исключений. Сначала выберите и подтвердите рекламные изменения.'if family=='drr'else'Китай · бюджеты · 30.11.2026 · 7 пополнений, всего 1 300 CNY. Три ограниченных теста с финансовым риском. Сначала завершите рекламные изменения, затем подтвердите пополнения. Настройки и цены этим PNG не меняются.')
  journal=dict(kind=f['kind'],status='submitting',message_id=f['message_id'],sha256=f['sha256'],plan_id=plan['plan_id'],plan_sha256=plan['plan_sha256'],submitted_at=now())
  state['parts'].append(journal);io.put(ROOT,state)
  try:
   answer=io.tg('editMessageMedia',data={'chat_id':CHAT,'message_id':f['message_id'],'media':json.dumps({'type':'photo','media':'attach://photo','caption':caption},ensure_ascii=False),'reply_markup':json.dumps(keyboard,ensure_ascii=False)},files={'photo':('report.png',raw,'image/png')})
  except Exception:
   journal['status']='uncertain';io.put(ROOT,state);raise
  if not answer.get('ok'):
   journal.update(status='failed',error_code=answer.get('error_code'),description=answer.get('description'));io.put(ROOT,state);raise RuntimeError('Telegram edit rejected')
  r=answer['result'];assert r['message_id']==f['message_id']and r['chat']['id']==CHAT and r['from']['id']==BOT and r.get('photo')and r['caption']==caption and r.get('reply_markup')==keyboard
  journal.update(status='edited',receipt=r,edited_at=now());state['telegram_edits']+=1;io.put(ROOT,state)
 # Normalize the actual edit receipts; activate only after both edited messages are confirmed.
 art=copy.deepcopy(io.get(ROOT+':before_artifacts'));delivery=copy.deepcopy(io.get(ROOT+':before_delivery'))
 bundle=art['bundle'];allads=next(f['items']for f in p['files']if f['family']=='drr');byid={a['id']:a for a in allads}
 for c in bundle['campaigns']:
  for row in c.get('focus',[]):
   old=row.get('action')
   if old and old['id']not in byid:row['action']=None;row['decision']='Сохранить по решению владельца; исключение отозвано.'
  existing={r.get('action',{}).get('id')for r in c.get('focus',[])if r.get('action')}
  for item in allads:
   if item['campaign_id']==c['id']and item['id']not in existing:c.setdefault('focus',[]).append(dict(nm=item['nm_id'],article=item['article'],action=item,decision='Отдельный повторный тест после нового подтверждения'))
  c['attention']=[copy.deepcopy(r)for r in c.get('focus',[])if r.get('action')]
  if c['id']==40945478:c['direction_recommendations']=['Панамы не исключать: решение владельца.']
  if c['id']==42068186:c['direction_recommendations']=['Zont01-fio: сохранить0.27, минимумWB; предварительная экономика положительна. Другие: малая выборка, без усиления.']
  cash=next((i for i in next(f['items']for f in p['files']if f['family']=='budgets')if i['campaign_id']==c['id']),None)
  c['budget_action']=copy.deepcopy(cash)
  if cash:
   c.update(budget_reserve_amount=cash['amount_cny'],budget_audit_state='owner_limited_test_ready',budget_short_note='Предложение после рекламных изменений: +'+str(cash['amount_cny'])+' CNY. Финансовый риск раскрыт; только после нового подтверждения.')
 def reconcile_rows(v):
  if isinstance(v,list):
   for x in v:reconcile_rows(x)
  elif isinstance(v,dict):
   a=v.get('action')
   if isinstance(a,dict)and a.get('id')in p['withdrawn_action_ids']:
    v.update(action=None,ready=False,decision='Сохранить текущую ставку без усиления: выкупная выборка недостаточна.')
   for k,x in list(v.items()):
    if k!='action':reconcile_rows(x)
 reconcile_rows(bundle)
 bundle.update(owner_revision=ROOT,owner_publication_only=True,owner_withdrawn_exclusions=['40945478:1535337775','41332083:1473242579','41967612:1473244357']+p['withdrawn_action_ids'],owner_reviewed_total_funding_cny=1300)
 for f,b64,raw in ready:
  plan,keyboard=plans[f['family']];j=next(x for x in state['parts']if x['kind']==f['kind']);receipt=j['receipt']
  plan.pop('invalidated_at',None);plan.pop('invalidation_reason',None);plan['visible_from']=datetime.fromtimestamp(receipt.get('edit_date',receipt['date']),timezone.utc).isoformat()
  io.put(PLAN+plan['plan_id'],plan)
  binding=dict(plan_id=plan['plan_id'],plan_sha256=plan['plan_sha256'],chat_id=CHAT,family=f['family']);io.put(BIND+str(f['message_id']),binding)
  token=keyboard['inline_keyboard'][0][0]['callback_data'].split(':')[1]
  io.put(BUTTON+'message:'+str(f['message_id']),dict(status='sent',token=token,plan_id=plan['plan_id'],plan_sha256=plan['plan_sha256'],family=f['family'],chat_id=CHAT,bot_id=BOT,message_id=f['message_id'],receipt=receipt,owner_revision=ROOT))
  af=next(x for x in art['files']if x['kind']==f['kind']);af.update(b64=b64,png_sha256=f['sha256'],sha256=f['sha256'],plan_id=plan['plan_id'],plan_sha256=plan['plan_sha256'],action_count=len(f['items']),owner_revision=ROOT)
  part=next(x for x in delivery['parts']if x['kind']==f['kind']);part.update(status='sent',sha256=f['sha256'],message_id=f['message_id'],receipt=receipt,delivery_method='editMessageMedia',edited_at=j['edited_at'],owner_revision=ROOT)
  publish(io,plan)
  assert io.get(BIND+str(f['message_id']))['plan_sha256']==plan['plan_sha256']
 art.update(owner_revision=ROOT,original_archive=ROOT+':before_artifacts');delivery.update(owner_revision=ROOT,original_archive=ROOT+':before_delivery')
 io.put(ART,art);io.put(DEL,delivery)
 state.update(status='completed',completed_at=now(),message_ids=[1188,1189],action_counts={'drr':32,'budgets':7},total_funding_cny=1300)
 io.put(ROOT,state)
 assert io.get(ROOT)['status']=='completed'
 print(json.dumps({k:state[k]for k in['status','message_ids','telegram_edits','telegram_sends','wb_writes','action_counts','total_funding_cny']}))
if __name__=='__main__':run()
