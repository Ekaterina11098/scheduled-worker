"""Strict read-only Ozon 2026-12-23 act-to-MoySklad reconciliation."""
import collections,datetime as dt,json,os
import fbs_document_chain as m
from fbs_ozon_chain import acts,snapshot,OzonWorker,virtual_supply
DAY="2026-12-23"
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET":raise m.Stop("Write blocked by audit")
  return super().request(base,path,method,body,params)
t=ReadOnly(); db=m.Cache(t);cfg=db.get("fbs_document_chain:ozon:config:v1")
if not cfg or cfg.get("cabinet")!="ozon":raise m.Stop("Ozon config absent/mismatch")
all_acts=acts();selected=[a for a in all_acts if a.get("departure_date")==DAY]
print(json.dumps({"phase":"census","day":DAY,"total_acts_returned":len(all_acts),"selected":len(selected),"ids":[a["id"] for a in selected],"all_act_dates":[{"id":a.get("id"),"date":a.get("departure_date"),"status":a.get("status")} for a in all_acts]},ensure_ascii=False),flush=True)
if not selected:
 worker=m.Worker(t,db,cfg)
 dated_orders=worker.ms_rows("entity/customerorder",{"filter":"name=231226 Озон"})
 print(json.dumps({"phase":"manual_order_name_check","date":DAY,"name":"231226 Озон","matches":[{"name":x.get("name"),"id":x.get("id"),"posted":x.get("applicable")} for x in dated_orders]},ensure_ascii=False),flush=True)

def positions(worker,typ,uid):
 result=collections.Counter();n=0;bad=[]
 for p in worker.ms_rows("entity/"+typ+"/"+str(uid)+"/positions",{"expand":"assortment"}):
  n+=1
  item=p.get("assortment") or {}
  article=(item.get("article") or "").strip().casefold()
  if not article:
   href=m.href(item)
   if href.startswith(m.MS):
    data=t.request(m.MS,href[len(m.MS):]);article=(data.get("article") or "").strip().casefold()
  if not article:bad.append("missing_article")
  if p.get("price")!=0:bad.append("nonzero_price")
  result[article]+=p.get("quantity",0)
 return result,n,bad

all_out=[]
for act in selected:
 sid="OZON-ACT-"+str(act["id"])
 try:
  scope=snapshot(act)
  supply=virtual_supply(act,scope)
  worker=OzonWorker(t,db,cfg,act,scope)
  state=db.get("fbs_document_chain:ozon:supply:v1:"+sid)
  expected=collections.Counter(scope["counts"])
  issues=[]
  if not scope["ready"]:
   issues.append("not_yet_delivering")
  docs={}
  links={}
  for typ in m.TYPES:
   ext=cfg.get("document_prefix","fbs-ozon")+":"+sid+":"+typ
   rows=worker.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
   if state and (state.get("documents") or {}).get(typ):
    uid=state["documents"][typ].get("id")
    if uid and not any(d["id"]==uid for d in rows):
     rows.append(t.request(m.MS,"entity/"+typ+"/"+uid))
   if typ=="customerorder":
    for d in worker.ms_rows("entity/customerorder",{"filter":"name="+worker.order_name}):
     if (d.get("description") or "")==worker.comment and not any(x["id"]==d["id"] for x in rows):rows.append(d)
    for d in worker.ms_rows("entity/customerorder",{"filter":"name="+worker.order_name+" "+str(act["id"])}):
     if (d.get("description") or "")==worker.comment and not any(x["id"]==d["id"] for x in rows):rows.append(d)
   if typ=="demand" and links.get("customerorder"):
    parent=t.request(m.MS,"entity/customerorder/"+links["customerorder"])
    for ref in parent.get("demands",[]):
     refurl=m.href(ref)
     if refurl.startswith(m.MS+"entity/demand/"):
      uid=refurl.rsplit("/",1)[-1]
      if not any(x["id"]==uid for x in rows): rows.append(t.request(m.MS,"entity/demand/"+uid))
   if typ=="salesreturn" and links.get("demand"):
    parent=t.request(m.MS,"entity/demand/"+links["demand"])
    for ref in parent.get("returns",[]):
     refurl=m.href(ref)
     if refurl.startswith(m.MS+"entity/salesreturn/"):
      uid=refurl.rsplit("/",1)[-1]
      if not any(x["id"]==uid for x in rows):rows.append(t.request(m.MS,"entity/salesreturn/"+uid))
   if len(rows)!=1:issues.append(typ+"_missing" if not rows else typ+"_duplicate")
   docs[typ]=[]
   for d in rows:
    actual,n,bad=positions(worker,typ,d["id"])
    checks={"posted":d.get("applicable") is True,"counts_match":actual==expected,"not_deleted":not d.get("deleted"),"zero_sum":d.get("sum")==0,"no_invalid_positions":not bad,"store_known":bool(m.href(d.get("store",{})))}
    if typ=="demand": checks["order_link"]=bool(links.get("customerorder")) and m.href(d.get("customerOrder",{})).endswith("/"+links["customerorder"])
    if typ=="salesreturn":checks["demand_link"]=bool(links.get("demand")) and m.href(d.get("demand",{})).endswith("/"+links["demand"])
    if not all(checks.values()):issues.append(typ+"_mismatch:"+str(d.get("name")))
    docs[typ].append({"name":d.get("name"),"id":d["id"],"quantity":sum(actual.values()),"positions":n,"checks":checks,"differences":{"missing":dict(expected-actual),"extra":dict(actual-expected)},"store":m.href(d.get("store",{})).split("/")[-1]})
   if len(rows)==1:links[typ]=rows[0]["id"]
  record={"act_id":act["id"],"date":DAY,"act_status":act.get("status"),"ready":scope["ready"],"posting_count":len(scope["included"]),"excluded_count":len(scope["excluded"]),"postings":scope["included"],"expected_quantity":sum(expected.values()),"expected_articles":dict(expected),"journal_status":(state or {}).get("status"),"journal_error":(state or {}).get("error"),"documents":docs,"issues":issues,"status":"verified" if not issues else "requires_review"}
 except Exception as e:
  record={"act_id":act["id"],"status":"source_error","error":str(e) if isinstance(e,m.Stop) else type(e).__name__}
 print(json.dumps({"phase":"act","result":record},ensure_ascii=False),flush=True)
 all_out.append(record)
summary={"date":DAY,"acts":len(selected),"verified":sum(r["status"]=="verified" for r in all_out),"needs_review":sum(r["status"]!="verified" for r in all_out),"expected_units":sum(r.get("expected_quantity",0) for r in all_out),"complete":all(r["status"]=="verified" for r in all_out),"observed_at":m.now()}
print(json.dumps({"phase":"summary","result":summary},ensure_ascii=False),flush=True)
