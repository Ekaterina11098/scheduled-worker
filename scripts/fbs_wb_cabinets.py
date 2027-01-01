import os,sys,json,time,datetime as dt
import fbs_document_chain as m

class ScopedCache(m.Cache):
 def __init__(self,t,cabinet):super().__init__(t);self.cabinet=cabinet
 def scope(self,key):return key.replace("fbs_document_chain:china:","fbs_document_chain:"+self.cabinet+":",1)
 def get(self,key):return super().get(self.scope(key))
 def put(self,key,value):return super().put(self.scope(key),value)

def transient_error(message):
 message = str(message or "")
 return message == "API transport outcome uncertain" or any(
  message.startswith("HTTP_"+str(code)+" ") for code in (429,500,502,503,504))

def retryable_daily_failure(error, db):
 if transient_error(error):
  return True
 if str(error) != "One or more supply chains require attention; see private run journal":
  return False
 journal=db.get(m.PREFIX.replace(":supply:v1:",":last_run:v1"))
 errors=(journal or {}).get("errors",[])
 return bool(errors) and all(transient_error(e.get("error")) for e in errors)

def main(mode):
 tokens={k:os.environ["WB_TOKEN_"+v] for k,v in {"china":"3","ip":"2","ooo":"1"}.items()}
 results={}
 for cabinet in (["ip","ooo"] if mode=="setup" else ["china","ip","ooo"]):
  os.environ["WB_TOKEN_3"]=tokens[cabinet]
  m.CONFIG="fbs_document_chain:"+cabinet+":config:v1"
  m.STATE="fbs_document_chain:"+cabinet+":state:v1"
  m.PREFIX="fbs_document_chain:"+cabinet+":supply:v1:"
  t=m.Transport();db=ScopedCache(t,cabinet);c=db.get(m.CONFIG)
  if not c:raise m.Stop("Cabinet configuration missing: "+cabinet)
  w=m.Worker(t,db,c)
  try:
   if mode=="setup":
    if c.get("writes_enabled"):raise m.Stop("Already enabled; setup cannot reset baseline")
    results[cabinet]=w.run("preview")
    if not db.get(m.STATE):w.run("bootstrap")
    c["setup_verified_at"]=m.now();c["status"]="preview_verified"
    db.put(m.CONFIG,c)
   else:
    # Automatic retry is limited to transport/read failures, within the same
    # authorized 19:00-Moscow GitHub run. A separate workflow may not reuse
    # the daily claim and no MS writes are blindly replayed.
    for attempt in range(2):
     try:
      results[cabinet]=w.run(mode)
      break
     except Exception as error:
      is_daily=(mode=="run" and os.environ.get("FBS_EXECUTION_KIND")=="daily"
                and bool(os.environ.get("GITHUB_RUN_ID")))
      if not is_daily or attempt or not retryable_daily_failure(error,db):
       raise
      db.put("fbs_document_chain:"+cabinet+":transient_recovery:v1",{
       "at":m.now(),"status":"retrying_safe_read","cabinet":cabinet,
       "github_run_id":os.environ["GITHUB_RUN_ID"],
       "error":str(error) if isinstance(error,m.Stop) else type(error).__name__})
      time.sleep(20)
      os.environ["FBS_DAILY_RETRY"]="1"
     finally:
      # The permission is only active while resuming this serial attempt;
      # no subsequent cabinet may borrow it.
      if attempt:
       os.environ.pop("FBS_DAILY_RETRY",None)
    if mode=="run" and os.environ.get("FBS_EXECUTION_KIND")=="daily" and results[cabinet].get("status")=="waiting_for_daily_time":
     detail={**results[cabinet],"status":"missed_daily_schedule","owner_confirmation_required":True,"message":"Плановый запуск пришел вне разрешенного времени. Списания не выполнены; требуется согласование внепланового запуска."}
     db.put("fbs_document_chain:"+cabinet+":missed_daily_run:v1",detail)
     results[cabinet]=detail
  except Exception as e:
   db.put("fbs_document_chain:"+cabinet+":worker_error:v1",{"at":m.now(),"error":str(e) if isinstance(e,m.Stop) else type(e).__name__})
   results[cabinet]={"status":"failed"}
 print(json.dumps(results))
 if any(x.get("status") in ("failed","missed_daily_schedule") for x in results.values()):sys.exit(1)
if __name__=="__main__":main(sys.argv[1] if len(sys.argv)>1 else "run")
