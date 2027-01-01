"""Owner authorized one-time recovery of a China WB list closed 2026-12-31.
Requires exact owner approval, refuses any previously created MS chain and negative stock.
No WB modifications. Every original supply id is handled at most once.
"""
import os,json,datetime as dt,collections
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache

DAY="2026-12-31"
CASES={"china":{"token":"3","expected":{"WB-GI-342652909":32},
 "approval":"owner-approved-342652909-20270101-01","cabinet":"token_3"}}
TOKENS={"3":os.environ["WB_TOKEN_3"]}
TZ=dt.timezone(dt.timedelta(hours=3))
reports=[]

def full_check(w,state,sid):
 issues=[];result={}
 if not state or state.get("status")!="complete":return {"status":(state or {}).get("status"),"issues":["not_complete"],"error":(state or {}).get("error")}
 expected=collections.Counter()
 for p in state.get("positions",[]):
  expected[m.href(p.get("assortment",{}))]+=p.get("quantity",0)
 if not expected or any(n<=0 for n in expected.values()):issues.append("frozen_positions_invalid")
 docs={}
 for typ in m.TYPES:
  info=state.get("documents",{}).get(typ)
  if not info or not info.get("id"):
   issues.append(typ+"_missing_in_state");continue
  doc=w.t.request(m.MS,"entity/"+typ+"/"+info["id"])
  listed=w.ms_rows("entity/"+typ,{"filter":"externalCode="+w.c.get("document_prefix","fbs-china")+":"+sid+":"+typ})
  if len(listed)!=1 or listed[0]["id"]!=info["id"]:issues.append(typ+"_external_code_mismatch")
  positions=w.ms_rows("entity/"+typ+"/"+info["id"]+"/positions")
  actual=collections.Counter()
  for p in positions:
   actual[m.href(p.get("assortment",{}))]+=p.get("quantity",0)
  if actual!=expected:issues.append(typ+"_positions_differ")
  if doc.get("applicable") is not True:issues.append(typ+"_not_posted")
  if doc.get("sum")!=0 or any(p.get("price")!=0 for p in positions):issues.append(typ+"_not_zero")
  if doc.get("deleted"):issues.append(typ+"_deleted")
  result[typ]={"name":doc.get("name"),"quantity":sum(actual.values()),"posted":doc.get("applicable") is True,"id":doc["id"],"description":doc.get("description")}
  docs[typ]=doc
 if set(docs)==set(m.TYPES):
  if m.href(docs["demand"].get("customerOrder",{}))!=m.href(docs["customerorder"]):issues.append("wrong_order_demand_link")
  if m.href(docs["salesreturn"].get("demand",{}))!=m.href(docs["demand"]):issues.append("wrong_demand_return_link")
  if len({docs[x].get("description") for x in m.TYPES})!=1:issues.append("comments_not_identical")
  if docs["customerorder"].get("name")!=sid:issues.append("wrong_customerorder_name")
 return {"status":state.get("status"),"quantity":sum(expected.values()),"documents":result,"issues":issues}

for cabinet,case in CASES.items():
 os.environ["WB_TOKEN_3"]=TOKENS[case["token"]]
 m.CONFIG="fbs_document_chain:"+cabinet+":config:v1"
 m.STATE="fbs_document_chain:"+cabinet+":state:v1"
 m.PREFIX="fbs_document_chain:"+cabinet+":supply:v1:"
 t=m.Transport();db=ScopedCache(t,cabinet);cfg=db.get(m.CONFIG)
 if not cfg or cfg.get("cabinet")!=case["cabinet"] or cfg.get("status")!="active" or cfg.get("writes_enabled") is not True or cfg.get("scope_confirmed") is not True:
  raise m.Stop("Cabinet configuration not authorized: "+cabinet)
 approval=db.get("fbs_document_chain:china:owner_approval:v1:"+case["approval"])
 if not approval or approval.get("cabinet")!=case["cabinet"] or approval.get("owner_confirmed") is not True or set(approval.get("supply_ids") or [])!=set(case["expected"]) or m.stamp(approval["expires_at"])<=m.stamp(m.now()):
  raise m.Stop("Exact owner approval missing or expired: "+cabinet)
 if db.get("fbs_document_chain:china:owner_approval_used:v1:"+case["approval"]):
  raise m.Stop("Approval already consumed, no replay: "+cabinet)
 worker=m.Worker(t,db,cfg)
 # One exact WB supply instead of full-list pagination, which timed out before any writes.
 def exact_supplies():
  sid="WB-GI-342652909"
  s=t.request(m.WB,"api/v3/supplies/"+sid)
  if not isinstance(s,dict) or s.get("id")!=sid:
   raise m.Stop("Exact WB supply identity mismatch")
  return [s]
 worker.supplies=exact_supplies
 seen={s["id"]:s for s in worker.supplies()}
 for sid,qty in case["expected"].items():
  s=seen.get(sid)
  if not s or s.get("done") is not True or not s.get("closedAt") or m.stamp(s["closedAt"]).astimezone(TZ).date().isoformat()!=DAY:
   raise m.Stop("WB list is not a closed 31 Dec supply: "+sid)
  state=db.get(m.PREFIX+sid)
  if state and (state.get("status")=="complete" or state.get("inflight") or state.get("documents")):
   raise m.Stop("Existing/uncertain state, no replay: "+sid)
  order_ids=t.request(m.WB,"api/marketplace/v3/supplies/"+sid+"/order-ids").get("orderIds")
  if not isinstance(order_ids,list) or len(order_ids)!=qty or len(set(order_ids))!=qty:
   raise m.Stop("WB order identities/count changed: "+sid)
  for typ in m.TYPES:
   ext=cfg.get("document_prefix","fbs-china")+":"+sid+":"+typ
   if worker.ms_rows("entity/"+typ,{"filter":"externalCode="+ext}):
    raise m.Stop("MS document already exists, refuse duplicate: "+sid+" "+typ)
  if worker.ms_rows("entity/customerorder",{"filter":"name="+sid}):
   raise m.Stop("Manually named MS customer order exists: "+sid)
 print(json.dumps({"phase":"preflight","cabinet":cabinet,"supplies":case["expected"],"all_closed_on":DAY,"existing_documents":0,"owner_approval_valid":True},ensure_ascii=False),flush=True)
 os.environ["FBS_EXECUTION_KIND"]="manual"
 os.environ["FBS_OWNER_APPROVAL_ID"]=case["approval"]
 try:
  run_result=worker.run("run")
  print(json.dumps({"phase":"worker","cabinet":cabinet,"result":run_result},ensure_ascii=False),flush=True)
 except Exception as e:
  print(json.dumps({"phase":"worker_error","cabinet":cabinet,"error":str(e) if isinstance(e,m.Stop) else type(e).__name__},ensure_ascii=False),flush=True)
 for sid,qty in case["expected"].items():
  try:
   state=db.get(m.PREFIX+sid)
   res=full_check(worker,state,sid)
   picking=db.get("fbs_document_chain:china:picking_scope:v1:"+sid)
   res["picking_count"]=(picking or {}).get("picking_count")
   res["excluded"]=(picking or {}).get("excluded",[])
   if res.get("status")=="complete" and res.get("quantity")!=res["picking_count"]:
    res.setdefault("issues",[]).append("quantity_differs_from_WB_effective_picking_count")
   res.update({"cabinet":cabinet,"supply":sid,"expected_raw_orders":qty})
  except Exception as e:res={"cabinet":cabinet,"supply":sid,"expected_raw_orders":qty,"status":"audit_failed","issues":[str(e)]}
  reports.append(res)
  print(json.dumps({"phase":"supply","result":res},ensure_ascii=False),flush=True)
print(json.dumps({"phase":"summary","date":DAY,"total_supplies":len(reports),"verified":sum(r.get("status")=="complete" and not r.get("issues") for r in reports),"failed_or_blocked":[{"cabinet":r["cabinet"],"supply":r["supply"],"status":r.get("status"),"issues":r.get("issues")} for r in reports if r.get("status")!="complete" or r.get("issues")],"at":m.now()},ensure_ascii=False),flush=True)
if any(r.get("status")!="complete" or r.get("issues") for r in reports):raise SystemExit(1)
