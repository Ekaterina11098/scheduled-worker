"""Read-only reconciliation evidence access for exact IP INN434600424802."""
import sys,json,time,datetime,hashlib
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
KEY='ip_agent:reconciliation1182368:2026-12-16:v1:finance_access'
db=State();wb=ReadWB(db,'token_2');wb.identity()
ident=db.db('GET','analytics_snapshots',{'cabinet':'eq.token_2','source':'eq.seller_identity','status':'eq.complete','select':'payload','limit':100})
if {r['payload'].get('tin')for r in ident if r.get('payload')}!={'434600424802'}:raise ValueError('Act seller mismatch')
if db.get(KEY):raise RuntimeError('Existing access evidence retained; do not replay')
claim=json.loads(__import__('base64').urlsafe_b64decode(wb.token.split('.')[1]+'==='));mask=int(claim.get('s',0))
s=dict(token_categories=dict(finance=bool(mask&(1<<13)),documents=bool(mask&(1<<12)),type_acc=claim.get('acc')),status='reading',started_at=stamp(),wb_writes=0,telegram=0,inn='434600424802',results={});db.put(KEY,s,once=True)
calls=[('financial_reports','finance-api.wildberries.ru','/api/finance/v1/sales-reports/list','POST',None,dict(dateFrom='2026-01-01',dateTo='2026-10-31T23:59:59',limit=1000,offset=0,period='weekly')),('document_categories','documents-api.wildberries.ru','/api/v1/documents/categories','GET',None,None),('documents','documents-api.wildberries.ru','/api/v1/documents/list','GET',dict(beginTime='2026-01-01',endTime='2026-11-01',limit=50,offset=0,locale='ru',sort='date',order='desc'),None)]
wb.READS={(m,h,p)for _,h,p,m,_,_ in calls}
for label,h,p,m,params,body in calls:
 for attempt in range(3):
  try:
   value=wb.read(h,p,m,params=params,body=body);s['results'][label]=dict(status='received',data=value,observed_at=stamp());break
  except RuntimeError as e:
   msg=str(e)
   if '429'in msg or msg.startswith('Shared provider cooldown'):
    key='wb-pause:'+hashlib.sha256((wb.token+h+p).encode()).hexdigest();until=float((db.get(key)or{}).get('until',time.time()+60))
    if until-time.time()>3600:s['results'][label]=dict(status='provider_wait_exceeds_bound',error=msg);break
    while until>time.time():time.sleep(min(25,until-time.time()))
    continue
   s['results'][label]=dict(status='unavailable',error=msg,observed_at=stamp());break
  except Exception as e:s['results'][label]=dict(status='unavailable',error=type(e).__name__,observed_at=stamp());break
 db.put(KEY,s)
s.update(status='complete_access_check',finished_at=stamp());db.put(KEY,s)
print(json.dumps(dict(status=s['status'],results={k:v['status']for k,v in s['results'].items()},wb_writes=0)))
