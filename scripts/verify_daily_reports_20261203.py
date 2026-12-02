"""Replay the exact saved report in memory; no WB, model, or Telegram calls."""
import os,json,traceback
from datetime import datetime,timezone
from pathlib import Path
import ip_report_freeze as f
real_get=f.store.cache_get
real_set=f.store.cache_set
writes={}
class Clock(datetime):
 @classmethod
 def now(cls,tz=None):
  value=cls(2026,12,2,12,0,45,tzinfo=timezone.utc)
  return value.astimezone(tz) if tz else value.replace(tzinfo=None)
f.datetime=Clock
f.store.cache_set=lambda key,value,**kw:writes.__setitem__(key,value)
f.store.cache_get=lambda key,*args,**kw:writes[key]if key in writes else real_get(key,*args,**kw)
f.credentials=lambda:None
f.wake_prepared=lambda *a:None
os.environ['IP_REPORT_SLOT']='midday'
os.environ.pop('IP_REPORT_VERIFY_ONLY',None)
try:
 result=f.main()
 real_set('owner:daily_report_fix:20261203:ip_diagnosis',dict(status='rendered',result=result,images=[{'kind':i['kind'],'data':i['data'],'sha256':i['sha256']}for value in writes.values()if isinstance(value,dict)and value.get('status')=='ready'for i in value.get('images',[])]),ttl_days=7)
 print(json.dumps(dict(status='rendered',saved_in_memory=len(writes),wb_writes=0,telegram_calls=0)))
except Exception as ex:
 frames=[dict(file=Path(x.filename).name,line=x.lineno,function=x.name)for x in traceback.extract_tb(ex.__traceback__)]
 real_set('owner:daily_report_fix:20261203:ip_diagnosis',dict(status='failed',error=type(ex).__name__,detail=str(ex),frames=frames),ttl_days=7)
 print(json.dumps(dict(status='failed',error=type(ex).__name__,frames=frames,wb_writes=0,telegram_calls=0)))
 raise SystemExit(1)
