"""Read-only post-19:00 MSK FBS completion watchdog; never creates MS documents."""
import datetime as dt,json,os,sys
import fbs_document_chain as m

def main():
 t=m.Transport();db=m.Cache(t)
 local=dt.datetime.now(dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=3)))
 day=local.date().isoformat()
 issues=[];observations={}
 wb_clock=db.get("wb_ms_daily_clock:dispatch:v1:"+day)
 oz_clock=db.get("ozon_ms_daily_clock:dispatch:v1:"+day)
 observations["dispatch"]={"wb":(wb_clock or {}).get("status"),"wb_github_status":(wb_clock or {}).get("github_status"),
                            "ozon":(oz_clock or {}).get("status"),"ozon_github_status":(oz_clock or {}).get("github_status")}
 # Missing cron dispatch can be tolerated if the independent GitHub
 # scheduled fallback actually completed every cabinet.
 for cabinet in ("china","ip","ooo"):
  claim=db.get("fbs_document_chain:"+cabinet+":daily_execution:v1:"+day)
  result=db.get("fbs_document_chain:"+cabinet+":last_run:v1") or {}
  at=result.get("at")
  result_day=m.stamp(at).astimezone(dt.timezone(dt.timedelta(hours=3))).date().isoformat() if at else None
  errors=result.get("errors",[]) if result_day==day else []
  complete=result_day==day and isinstance(errors,list) and not errors
  observations[cabinet]={"claimed":bool(claim),"reported_today":result_day==day,
                         "completed":result.get("completed") if result_day==day else None,
                         "errors":errors,"healthy":complete}
  if not complete:
   issues.append({"cabinet":cabinet,"reason":"no_completed_daily_result" if result_day!=day else "processing_errors",
                  "errors":errors})
 # The Ozon worker has its own one-shot atomic claim and final journal.
 oz_result=db.get("fbs_document_chain:ozon:daily_result:v1") or {}
 oz_day=oz_result.get("day")
 oz_ok=oz_day==day and oz_result.get("status")=="complete"
 observations["ozon"]={"reported_today":oz_day==day,"status":oz_result.get("status") if oz_day==day else None,
                       "completed":oz_result.get("completed") if oz_day==day else None,"healthy":oz_ok}
 if not oz_ok:issues.append({"cabinet":"ozon","reason":"no_successful_daily_result"})
 report={"checked_at":m.now(),"date_moscow":day,"time_moscow":local.isoformat(),
         "status":"requires_attention" if issues else "all_daily_batches_verified",
         "observations":observations,"issues":issues,"writes":0}
 db.put("fbs_document_chain:daily_health:v1",report)
 db.put("fbs_document_chain:daily_health:v1:"+day,report)
 print(json.dumps(report,ensure_ascii=False),flush=True)
 if issues:sys.exit(1)
if __name__=="__main__":
 try:main()
 except Exception as e:
  print(json.dumps({"status":"watchdog_unavailable","error":str(e) if isinstance(e,m.Stop) else type(e).__name__}))
  raise SystemExit(1)
