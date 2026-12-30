"""Strict read-only reconciliation of WB cabinets and Ozon FBS for 2026-12-29 Moscow day."""
import os,json,datetime as dt,collections
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache

DAY="2026-12-29"; TZ=dt.timezone(dt.timedelta(hours=3))
BEGIN=dt.datetime.fromisoformat(DAY).replace(tzinfo=TZ)
END=BEGIN+dt.timedelta(days=1)
def within(value):return bool(value) and BEGIN<=m.stamp(value)<END
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET": raise m.Stop("Read-only verification: commercial writes prohibited")
  return super().request(base,path,method,body,params)
t=ReadOnly(); db=m.Cache(t); tokens={x:os.environ["WB_TOKEN_"+n] for x,n in (("china","3"),("ooo","1"),("ip","2"))}
def counts(rows):
 c=collections.Counter()
 for p in rows:
  c[m.href(p.get("assortment",{})).split("?")[0]]+=p.get("quantity",0)
 return c
def documents(w,state,sid,config):
 issues=[];result={};docs={}
 expected=counts(state.get("positions") or [])
 for typ in m.TYPES:
  ext=config.get("document_prefix","fbs-unknown")+":"+sid+":"+typ
  rows=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
  if typ in state.get("documents",{}):
   uid=state["documents"][typ]["id"]
   if not any(d.get("id")==uid for d in rows):rows.append(t.request(m.MS,"entity/"+typ+"/"+uid))
  if len(rows)!=1:issues.append(typ+"_missing_or_duplicate_"+str(len(rows)))
  if rows:
   doc=rows[0];docs[typ]=doc
   pos=w.ms_rows("entity/"+typ+"/"+doc["id"]+"/positions")
   actual=counts(pos)
   checks={"posted":doc.get("applicable") is True,"zero_sum":doc.get("sum")==0,"zero_prices":all(x.get("price")==0 for x in pos),
    "quantity_and_products":actual==expected,"total_quantity":sum(actual.values())==sum(expected.values()),"not_deleted":not doc.get("deleted")}
   if not all(checks.values()):issues.append(typ+"_positions_or_posting")
   result[typ]={"name":doc.get("name"),"id":doc["id"],"checks":checks,"quantity":sum(actual.values()),"comment":doc.get("description"),
                "store":m.href(doc.get("store",{})).rsplit("/",1)[-1],
                "missing":len(expected-actual),"extra":len(actual-expected)}
 if all(k in docs for k in m.TYPES):
  if m.href(docs["demand"].get("customerOrder",{}))!=m.href(docs["customerorder"]):issues.append("customerorder_demand_link")
  if m.href(docs["salesreturn"].get("demand",{}))!=m.href(docs["demand"]):issues.append("demand_salesreturn_link")
  comments={docs[x].get("description") for x in m.TYPES}
  if len(comments)!=1:issues.append("document_comments_disagree")
  substitution=state.get("owner_accounting_substitution")
  if substitution:
   for before,after in substitution.get("mapping",{}).items():
    if not any(before in (comment or "") and after in (comment or "") for comment in comments):
     issues.append("substitution_missing_from_comment_"+before)
 return {"documents":result,"issues":issues}

reports=[];errors=[]
for cabinet in ("china","ip","ooo"):
 try:
  os.environ["WB_TOKEN_3"]=tokens[cabinet]
  scoped=ScopedCache(t,cabinet);cfg=scoped.get("fbs_document_chain:"+cabinet+":config:v1")
  w=m.Worker(t,scoped,cfg)
  all_supplies=w.supplies()
  selected=[s for s in all_supplies if s.get("done") is True and within(s.get("closedAt"))]
  seen=set()
  for s in selected:
   sid=s["id"];seen.add(sid)
   state=scoped.get("fbs_document_chain:"+cabinet+":supply:v1:"+sid)
   out={"cabinet":cabinet,"supply":sid,"name":s.get("name"),"closed_at":s.get("closedAt"),
        "journal_status":(state or {}).get("status"),"journal_error":(state or {}).get("error"),
        "journal_inflight":(state or {}).get("inflight"),"quantity":sum(p.get("quantity",0) for p in (state or {}).get("positions",[]))}
   try:
    # Validate independent WB order IDs without mutating any journal.
    raw=t.request(m.WB,"api/marketplace/v3/supplies/"+sid+"/order-ids")
    orderids=raw.get("orderIds")
    out["wb_raw_orders"]=len(orderids) if isinstance(orderids,list) else None
    if not isinstance(orderids,list) or not orderids:out.setdefault("issues",[]).append("WB_order_ids_unavailable")
    elif not state or sorted(orderids)!=sorted(state.get("order_ids") or []):out.setdefault("issues",[]).append("WB_order_ids_differ_from_journal")
    if not state:out.setdefault("issues",[]).append("no_journal")
    elif state.get("status")!="complete":out.setdefault("issues",[]).append("not_complete")
    if state:
     checked=documents(w,state,sid,cfg)
     out["documents"]=checked["documents"];out.setdefault("issues",[]).extend(checked["issues"])
   except Exception as e:out.setdefault("issues",[]).append("source_or_ms_error:"+str(e))
   out["status"]="verified" if not out.get("issues") else "requires_review"
   reports.append(out)
   print(json.dumps({"phase":"supply","result":out},ensure_ascii=False),flush=True)
  print(json.dumps({"phase":"cabinet","cabinet":cabinet,"closed_supplies":len(selected),"ids":sorted(seen)},ensure_ascii=False),flush=True)
 except Exception as e:
  errors.append({"cabinet":cabinet,"error":str(e)})
  print(json.dumps({"phase":"error","cabinet":cabinet,"error":str(e)},ensure_ascii=False),flush=True)
# Ozon act census, no guessed activity or write actions.
try:
 from fbs_ozon_chain import acts
 os.environ["WB_TOKEN_3"]=tokens["china"]
 all_acts=acts();oz=[a for a in all_acts if a.get("departure_date")==DAY]
 print(json.dumps({"phase":"ozon","acts_count":len(oz),"act_ids":[a.get("id") for a in oz],"dates_in_window":[{"id":a.get("id"),"date":a.get("departure_date")} for a in all_acts]},ensure_ascii=False),flush=True)
 for a in oz:
  sid="OZON-ACT-"+str(a["id"]);state=db.get("fbs_document_chain:ozon:supply:v1:"+sid)
  cfg=db.get("fbs_document_chain:ozon:config:v1");w=m.Worker(t,db,cfg)
  checked=documents(w,state,sid,cfg) if state else {"documents":{},"issues":["no_journal"]}
  issues=checked["issues"]
  if not state or state.get("status")!="complete":issues.append("not_complete")
  out={"cabinet":"ozon","act":a["id"],"departure_date":DAY,"journal_status":(state or {}).get("status"),"documents":checked["documents"],"issues":issues,"status":"verified" if not issues else "requires_review"}
  reports.append(out);print(json.dumps({"phase":"supply","result":out},ensure_ascii=False),flush=True)
except Exception as e:
 errors.append({"cabinet":"ozon","error":str(e)})
 print(json.dumps({"phase":"error","cabinet":"ozon","error":str(e)},ensure_ascii=False),flush=True)
summary={"date_moscow":DAY,"wb_supplies":sum(x.get("cabinet")!="ozon" for x in reports),"verified":sum(x.get("status")=="verified" for x in reports),
 "requires_review":sum(x.get("status")!="verified" for x in reports),"units":sum(x.get("quantity",0) for x in reports),
 "errors":errors,"observed_at":m.now()}
print(json.dumps({"phase":"summary","result":summary},ensure_ascii=False),flush=True)
if errors or summary["requires_review"]:raise SystemExit(1)
