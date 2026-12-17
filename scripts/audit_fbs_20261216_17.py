"""Read-only reconciliation of WB picking lists closed 16-17 Dec and Ozon daily acts."""
import os,json,datetime as dt
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache

DAYS={"2026-12-16","2026-12-17"}
TZ=dt.timezone(dt.timedelta(hours=3))
ROOT="fbs_recovery:20261216_17:census:v1"
t=m.Transport();db=m.Cache(t)
out={"at":m.now(),"status":"reading","days":sorted(DAYS),"wb":{},"ozon":[],"errors":[]}
tokens={k:os.environ["WB_TOKEN_"+v] for k,v in (("china","3"),("ip","2"),("ooo","1"))}
for cabinet in ("china","ip","ooo"):
 try:
  os.environ["WB_TOKEN_3"]=tokens[cabinet]
  m.CONFIG="fbs_document_chain:"+cabinet+":config:v1"
  m.STATE="fbs_document_chain:"+cabinet+":state:v1"
  m.PREFIX="fbs_document_chain:"+cabinet+":supply:v1:"
  cache=ScopedCache(t,cabinet);cfg=cache.get(m.CONFIG)
  w=m.Worker(t,cache,cfg)
  matches=[]
  for s in w.supplies():
   closed=s.get("closedAt")
   if not closed:continue
   day=m.stamp(closed).astimezone(TZ).date().isoformat()
   if day not in DAYS:continue
   sid=s["id"];state=cache.get(m.PREFIX+sid)
   docs={}
   for typ in m.TYPES:
    ext=cfg.get("document_prefix","fbs-"+cabinet)+":"+sid+":"+typ
    found=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
    docs[typ]=[{"id":d["id"],"name":d.get("name"),"applicable":d.get("applicable"),"amount":d.get("sum"),"store":m.href(d.get("store",{})),"rate":d.get("rate")} for d in found]
   manual=[{"id":x["id"],"name":x["name"]} for x in w.ms_rows("entity/customerorder",{"filter":"name="+sid})]
   matches.append({"id":sid,"name":s.get("name"),"date_msk":day,"closedAt":closed,"done":s.get("done"),"journal_status":state.get("status") if state else None,"inflight":state.get("inflight") if state else None,"journal_error":state.get("error") if state else None,"journal_qty":sum(p.get("quantity",0) for p in (state.get("positions") or [])) if state else None,"journal_orders":len(state.get("order_ids") or []) if state else None,"source_store":(state.get("warehouse_routing") or {}).get("source_store") if state else None,"docs":docs,"manual_orders":manual})
  out["wb"][cabinet]=matches
 except Exception as e:
  out["errors"].append({"cabinet":cabinet,"error":str(e) if isinstance(e,m.Stop) else type(e).__name__})
 db.put(ROOT,out)
try:
 from fbs_ozon_chain import acts
 config=db.get("fbs_document_chain:ozon:config:v1")
 w=m.Worker(t,db,config)
 for a in acts():
  if a.get("departure_date") not in DAYS:continue
  sid="OZON-ACT-"+str(a["id"])
  state=db.get("fbs_document_chain:ozon:supply:v1:"+sid)
  docs={}
  for typ in m.TYPES:
   ext=config.get("document_prefix","fbs-ozon")+":"+sid+":"+typ
   docs[typ]=[{"id":r["id"],"name":r.get("name"),"posted":r.get("applicable")} for r in w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})]
  out["ozon"].append({"act_id":a["id"],"date":a.get("departure_date"),"status":state.get("status") if state else None,"docs":docs})
except Exception as e:out["errors"].append({"cabinet":"ozon","error":str(e) if isinstance(e,m.Stop) else type(e).__name__})
out["status"]="inspected" if not out["errors"] else "partial"
db.put(ROOT,out)
print(json.dumps({"status":out["status"],"wb":{k:[{"id":v["id"],"name":v["name"],"date":v["date_msk"],"done":v["done"],"journal":v["journal_status"],"qty":v["journal_qty"],"docs":{t:[d["name"] for d in x] for t,x in v["docs"].items()},"manual":v["manual_orders"]} for v in rows] for k,rows in out["wb"].items()},"ozon":out["ozon"],"errors":out["errors"]},ensure_ascii=False))
