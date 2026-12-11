"""One read-only native budget batch after verified owner-approved11. No WB write endpoints."""
import sys,time,json,datetime,hashlib,requests
sys.path.insert(0,'scripts')
from owner_ad_tests23 import State,ReadWB,stamp
ROOT='ip_agent:apply11_png:2026-12-11:v1';KEY=ROOT+':budgets_readonly:v2';HOST='advert-api.wildberries.ru';PATH='/api/advert/v2/budget'
def run():
 db=State();src=db.get(ROOT+':execution')or{};approval=db.get(ROOT+':approval')or{}
 if src.get('status')!='verified_all11'or approval.get('status')!='fulfilled'or approval.get('png_sha256')!='347babb284d0b596060d5c8fc5d1d74b5134b80ef3f9ec22a53c4e2fa8ed6805':raise PermissionError('Verified fulfilled exact11 required; no action executor run')
 if db.get(KEY):raise RuntimeError('Existing read-only run retained; no replay')
 s=dict(status='reading',started_at=stamp(),wb_write_attempts=0,budget_write_requests=0,telegram_sends=0)
 if not db.put(KEY,s,once=True):raise RuntimeError('Read claim exists')
 wb=ReadWB(db,'token_2');wb.READS={('POST',HOST,PATH)};wb.identity();ids=sorted(int(k)for k,c in src['after'].items()if c['status']==9);deadline=time.time()+1800
 if len(ids)!=5:raise ValueError('Exact5 active final readback required')
 previous=db.get(ROOT+':budgets_readonly:v1')or{}
 not_before=datetime.datetime.fromisoformat(previous['finished_at']).timestamp()+905 if previous.get('finished_at')else time.time()
 key='wb-pause:'+hashlib.sha256((wb.token+HOST+PATH).encode()).hexdigest()
 try:
  for attempt in range(3):
   until=max(not_before,float((db.get(key)or{}).get('until',0)))
   if until>deadline:raise RuntimeError('Budget read cooldown beyond bound')
   while until>time.time():s.update(status='waiting_provider',resume_after=datetime.datetime.fromtimestamp(until,datetime.timezone.utc).isoformat());db.put(KEY,s);time.sleep(min(25,max(.1,until-time.time())))
   try:
    value=wb.read(HOST,PATH,'POST',body={'advertIds':ids});observed=stamp();break
   except RuntimeError as e:
    if str(e).startswith('Shared provider cooldown')or str(e).startswith('WB read HTTP 429'):continue
    raise
   except requests.RequestException:
    if attempt==2:raise RuntimeError('Budget read network retries exhausted')
    time.sleep(3)
  else:raise RuntimeError('Budget read retries exhausted')
  s.update(raw_response=value,observed_at=observed,requested_ids=ids);db.put(KEY,s)
  arr=value.get('adverts',[])
  if len(arr)!=5 or {x['advertId']for x in arr}!=set(ids)or any(x['currency']!='RUB'or type(x['total'])not in(int,float)for x in arr):raise ValueError('Budget coverage/currency mismatch')
  db.put(key,dict(until=time.time()+905,basis='documented shared budget interval'))
  s.update(status='complete',data=value,observed_at=observed,read_requests=1,finished_at=stamp());db.put(KEY,s)
  # Update evidence only; fulfilled WB actions cannot be reopened or rerun.
  src=db.get(ROOT+':execution');assert src['status']=='verified_all11'
  if 'budget_read_error'in src:src['resolved_budget_read_error']=src.pop('budget_read_error')
  src.update(budget_readback=dict(data=value,observed_at=observed,active_scope_only=True),budget_read_requests=2,budget_read_recovery_key=KEY);previous.update(status='resolved',resolved_error=previous.pop('error',None),resolved_by=KEY,scope_note='19 historical IDs mismatch; all5 active read independently after shared interval');db.put(ROOT+':budgets_readonly:v1',previous);db.put(ROOT+':execution',src)
  print(json.dumps(dict(status='complete',campaigns=5,observed_at=observed,wb_writes=0)))
 except Exception as e:
  s.update(status='attention',error=str(e)if isinstance(e,(RuntimeError,ValueError,PermissionError))else type(e).__name__,finished_at=stamp());db.put(KEY,s);raise
if __name__=='__main__':run()

