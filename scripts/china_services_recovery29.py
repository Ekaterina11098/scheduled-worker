"""Owner29Nov: reconcile receipts, recover missing archival reports; no business writes."""
import os,sys,json,copy,time,base64,hashlib,hmac
from datetime import datetime,timezone
from urllib.parse import urlparse
from pathlib import Path
import requests,psycopg
from china_advertising_state import AdvertisingIO
ROOT='china_agent:services_recovery29:v1'
def now():return datetime.now(timezone.utc).isoformat()
native=requests.sessions.Session.request
def guard(session,method,url,*args,**kwargs):
 host=urlparse(url).hostname or ''
 if 'wildberries.' in host and method.upper()!='GET':raise RuntimeError('Recovery forbids WB changes')
 if host=='api.moysklad.ru' and method.upper()!='GET':raise RuntimeError('Recovery forbids MS changes')
 return native(session,method,url,*args,**kwargs)
requests.sessions.Session.request=guard
io=AdvertisingIO()
def save(key,p):
 io.put(key,p) if io.get(key) else io.create(key,p)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'review-approval-preparation'))
from review_telegram_approval import Repository,identity
root=os.environ['SUPABASE_SECRET_KEY'].encode()
pw=hmac.new(root,b'veschi:review-approval-login:20261015:v1',hashlib.sha256).hexdigest()
report=dict(status='auditing',observed_at=now(),wb_writes=0,ms_writes=0)
with psycopg.connect(host='aws-0-eu-central-1.pooler.supabase.com',port=5432,dbname='postgres',user='review_approval_login_20261015.abxgjoqlddhtcmjcjwxw',password=pw,sslmode='require',autocommit=True,connect_timeout=15) as conn:
 repo=Repository(conn,postgres=True);review=[]
 for control in ['reviews-china-two-hour:2026-11-28','questions-china-two-hour:2026-11-28','reviews-morning:2026-11-28','reviews-china-two-hour:2026-11-29','questions-china-two-hour:2026-11-29','reviews-morning:2026-11-29']:
  state=repo.get('events',control)or{}
  summary=dict(control=control,status=state.get('status'),checked_at=state.get('checked_at'),telegram_confirmed=state.get('telegram_confirmed'),items=[])
  kind='questions' if control.startswith('questions') else 'feedbacks'
  for key,candidate in state.get('items',{}).items():
   cabinet,item_id=key.split(':',1)
   current=repo.get('items',identity(cabinet,kind,item_id))or{}
   entry=dict(cabinet=cabinet,item_id=item_id,old_status=candidate.get('status'),current_status=current.get('status'),token=current.get('token'))
   if candidate.get('status')not in ('confirmed','skipped') and current.get('status')not in ('sent','answered','manual_present'):
    entry['requires_reconciliation']=True
   summary['items'].append(entry)
  review.append(summary)
 report['reviews']=review
 # Encrypted backup regression is checked separately; durable original rows remain unchanged.
import wildberries as wb
exact='0MzmRkPy11lbM8QRcoM3'
answer=wb.get_reply_answer(exact,'feedbacks',cabinet='token_3')
report['previously_stuck_review']=dict(item_id=exact,wb_answer_present=bool(answer.strip()),answer_sha256=hashlib.sha256(answer.encode()).hexdigest())
report['status']='verified_readonly';save(ROOT+':audit',report)
from china_advertising_v2 import build,daily_metrics
from china_table_png import render
source_specs=[
 ('morning','china_agent:advertising_source:2026-11-28:v2'),
 ('midday','china_agent:advertising_midday_source:2026-11-28:v2')]
def money(x):return 'нет данных' if x is None else format(x,',.2f').replace(',',' ').replace('.',',')
for family,sourcekey in source_specs:
 canonical='china_agent:advertising_delivery:2026-11-28:v1' if family=='morning' else 'china_agent:advertising_midday_delivery:2026-11-28:ready-v2'
 if (io.get(canonical)or{}).get('status')=='delivered':continue
 source=io.get(sourcekey)
 assert source and source['status']=='complete'
 if family=='morning':
  bundle=build(source);campaigns=bundle['campaigns'];window='25–27.11.2026'
  rows=[[str(c['id'])+' '+c['name'],money((c['period']or{}).get('spend')),str((c['period']or{}).get('clicks','нет данных')),str((c['period']or{}).get('orders','нет данных')),('нет заказов' if c['period'] and not c['period']['amount'] else money(c['period']['spend']/c['period']['amount']*100)+'%' if c['period'] else 'нет данных'),money(c.get('balance'))]for c in campaigns]
 else:
  window='28.11.2026, сохранённый срез '+source['observed_at'];byid={x['advertId']:x for b in source['batches'].values()for x in b['stats']};rows=[]
  for batch in source['batches'].values():
   for c in batch['campaigns']['adverts']:
    if c['status']not in (9,11):continue
    stat=byid.get(c['id']);metric=None
    if stat is not None:
     dayrows=[x for x in stat.get('days',[])if x['date'][:10]=='2026-11-28']
     if dayrows:
      metric={k:sum(daily_metrics(x)[k]for x in dayrows)for k in ['spend','amount','clicks','orders','views']}
    rows.append([str(c['id'])+' '+c['settings']['name'],money(metric['spend'])if metric else 'нет данных',str(int(metric['clicks']))if metric else 'нет данных',str(int(metric['orders']))if metric else 'нет данных',money(metric['spend']/metric['amount']*100)+'%'if metric and metric['amount']else'нет заказов'if metric else'нет данных','—'])
 title='АРХИВ · пропущенный отчёт 28.11 · '+('реклама и бюджеты'if family=='morning'else'промежуточный срез')
 pictures=render(['РК','Расход CNY','Клики','Заказы','ДРР','Баланс на старом срезе'],rows,title=title)
 if isinstance(pictures,bytes):pictures=[pictures]
 caption='Архив · восстановление пропущенного отчёта за 28.11.2026. '+window+'. Данные сохранены '+source['observed_at']+'. Исторические балансы, не текущие. Рекомендации того дня устарели; кнопок выполнения нет. Текущие изменения повторно не запускаются.'
 for index,pic in enumerate(pictures):
  image=pic['bytes']if isinstance(pic,dict)else pic
  key=ROOT+':archive:'+family+':part:'+str(index)
  prior=io.get(key)
  if prior:
   assert prior.get('status')=='sent','Uncertain prior delivery, no replay'
   continue
  record=dict(status='sending',source_key=sourcekey,source_observed_at=source['observed_at'],started_at=now(),sha256=hashlib.sha256(image).hexdigest(),wb_writes=0,execution_authorized=False)
  assert io.create(key,record)
  token=os.environ['CHINA_TELEGRAM_BOT_TOKEN']
  try:
   response=requests.post('https://api.telegram.org/bot'+token+'/sendPhoto',data=dict(chat_id=-1004342917488,caption=caption),files=dict(photo=('archive.png',image,'image/png')),timeout=(10,60))
   response.raise_for_status();body=response.json();assert body['ok'] is True
   receipt=body['result'];assert receipt['chat']['id']==-1004342917488 and receipt['from']['id']==8780468043 and receipt['message_id']
   record.update(status='sent',receipt=receipt,message_id=receipt['message_id'],sent_at=now());io.put(key,record)
  except Exception:
   record['status']='uncertain';io.put(key,record);raise
 save(ROOT+':archive:'+family,dict(status='delivered',source_key=sourcekey,parts=len(pictures),delivered_at=now(),execution_authorized=False))
print(json.dumps(dict(status='verified_audit_and_archival_delivery',wb_writes=0,ms_writes=0)))
