"""Strict read-only reconciliation of WB three seller cabinets closed 18/19 December 2026 (Moscow)."""
import os,json,datetime as dt,collections
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache

DAY=os.environ["AUDIT_DAY"]
CABINET=os.environ["AUDIT_CABINET"]
if CABINET not in ("china","ip","ooo"): raise SystemExit("Unexpected cabinet")
if DAY not in ("2026-12-18","2026-12-19"): raise SystemExit("Unexpected audit day")
TZ=dt.timezone(dt.timedelta(hours=3))
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  # WB order status is documented as POST but semantically read-only.
  if method!="GET" and not(base==m.WB and method=="POST" and path=="api/v3/orders/status"):
   raise m.Stop("Write blocked by audit transport")
  return super().request(base,path,method,body,params)

os.environ["WB_TOKEN_3"]=os.environ["WB_TOKEN_"+{"china":"3","ip":"2","ooo":"1"}[CABINET]]
t=ReadOnly()
db=ScopedCache(t,CABINET)
config=db.get("fbs_document_chain:"+CABINET+":config:v1")
if not config:raise m.Stop("Cabinet config missing; cannot establish document conventions")
w=m.Worker(t,db,config)
supplies=w.supplies()
selected=[s for s in supplies if s.get("closedAt") and m.stamp(s["closedAt"]).astimezone(TZ).date().isoformat()==DAY]
print(json.dumps({"phase":"census","cabinet":CABINET,"day":DAY,"total_listed":len(supplies),"closed_day":len(selected),"ids":[s["id"] for s in selected]},ensure_ascii=False),flush=True)

# Collect unique WB orders for every selected supply, including orders later cancelled.
ids_by={}
wanted=set()
for s in selected:
 reply=t.request(m.WB,"api/marketplace/v3/supplies/"+s["id"]+"/order-ids")
 ids=reply.get("orderIds")
 if not isinstance(ids,list) or len(ids)!=len(set(ids)):
  raise m.Stop("Order IDs missing or duplicated: "+s["id"])
 ids_by[s["id"]]=ids
 wanted.update(ids)

found={}
if wanted:
 now=dt.datetime.now(dt.timezone.utc)
 begin=now-dt.timedelta(days=30)
 cursor=0
 seen=set()
 while set(found)!=wanted:
  if cursor in seen:raise m.Stop("WB cursor repetition")
  seen.add(cursor)
  page=t.request(m.WB,"api/v3/orders",params={"limit":1000,"next":cursor,"dateFrom":int(begin.timestamp()),"dateTo":int(now.timestamp())})
  rows=page.get("orders")
  if not isinstance(rows,list):raise m.Stop("Missing WB order rows")
  for item in rows:
   if item.get("id") in wanted:found[item["id"]]=item
  if set(found)==wanted:break
  if not rows or not page.get("next"):raise m.Stop("Incomplete WB order retrieval: missing "+str(len(wanted-set(found))))
  cursor=page["next"]

statuses={}
all_ids=sorted(wanted)
for idx in range(0,len(all_ids),100):
 reply=t.request(m.WB,"api/v3/orders/status","POST",{"orders":all_ids[idx:idx+100]})
 for item in reply.get("orders",[]):
  statuses[item["id"]]=item
if set(statuses)!=wanted:raise m.Stop("WB statuses incomplete")

results=[]
for s in selected:
 sid=s["id"]; ids=ids_by[sid]
 included=[i for i in ids if not m.excluded_from_picking(statuses[i])]
 expected=collections.Counter(found[i].get("article","").strip().casefold() for i in included)
 if "" in expected:raise m.Stop("Missing WB article in "+sid)
 state=db.get("fbs_document_chain:"+CABINET+":supply:v1:"+sid)
 docs={}
 issues=[]
 for typ in m.TYPES:
  ext=config.get("document_prefix","fbs-"+CABINET)+":"+sid+":"+typ
  rows=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
  if state and (state.get("documents") or {}).get(typ):
   docid=state["documents"][typ].get("id")
   if docid and not any(x["id"]==docid for x in rows):
    direct=t.request(m.MS,"entity/"+typ+"/"+docid)
    rows.append(direct)
  # Additional legacy order by same supply number, don't double count.
  if typ=="customerorder":
   for x in w.ms_rows("entity/customerorder",{"filter":"name="+sid}):
    if not any(d["id"]==x["id"] for d in rows):rows.append(x)
  details=[]
  for d in rows:
   ps=w.ms_rows("entity/"+typ+"/"+d["id"]+"/positions",{"expand":"assortment"})
   actual=collections.Counter()
   for p in ps:
    assortment=p.get("assortment") or {}
    article=(assortment.get("article") or "").strip().casefold()
    if not article:
     ref=m.href(assortment)
     if ref.startswith(m.MS):
      detail=t.request(m.MS,ref[len(m.MS):])
      article=(detail.get("article") or "").strip().casefold()
    actual[article]+=p.get("quantity",0)
   checks={"posted":d.get("applicable") is True,"counts_match":actual==expected,"has_unknown_article":"" in actual,"warehouse_known":bool(m.href(d.get("store",{}))),"not_deleted":not d.get("deleted")}
   details.append({"id":d["id"],"name":d.get("name"),"quantity":sum(actual.values()),"positions":len(ps),"checks":checks,"warehouse_id":m.href(d.get("store",{})).split("/")[-1],"differences":{"missing":dict(expected-actual),"extra":dict(actual-expected)}})
  docs[typ]=details
  if len(details)!=1:issues.append(typ+"_missing" if not details else typ+"_duplicate")
  for d in details:
   if (not all(v for k,v in d["checks"].items() if k!="has_unknown_article")) or d["checks"]["has_unknown_article"]:issues.append(typ+"_mismatch:"+str(d["name"]))
 if s.get("done") is not True:issues.append("WB_supply_not_done")
 warehouse_ids=sorted(set(str(found[i].get("warehouseId")) for i in included))
 if len(warehouse_ids)!=1:issues.append("WB_multiple_source_warehouses")
 result={"supply_id":sid,"supply_name":s.get("name"),"closed_at":s.get("closedAt"),"wb_done":s.get("done"),"warehouse_ids":warehouse_ids,"wb_raw":len(ids),"wb_expected":len(included),"expected_articles":dict(expected),"journal_status":(state or {}).get("status"),"documents":docs,"issues":issues,"status":"verified" if not issues else "requires_review"}
 results.append(result)
 print(json.dumps({"phase":"supply","result":result},ensure_ascii=False),flush=True)
summary={"date_msk":DAY,"cabinet":CABINET,"checked":len(results),"verified":sum(x["status"]=="verified" for x in results),"requires_review":sum(x["status"]!="verified" for x in results),"total_expected_units":sum(x["wb_expected"] for x in results),"audit_at_utc":m.now(),"all_verified":all(x["status"]=="verified" for x in results)}
print(json.dumps({"phase":"summary","result":summary},ensure_ascii=False),flush=True)
if not selected:print(json.dumps({"phase":"no_closed_supplies","cabinet":CABINET,"day":DAY,"status":"no_closed_supplies_to_reconcile"}),flush=True)
