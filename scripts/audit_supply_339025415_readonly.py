import os,json,datetime as dt
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache

SID="WB-GI-339025415"
tokens={k:os.environ["WB_TOKEN_"+v] for k,v in (("ooo","1"),("ip","2"),("china","3"))}
t=m.Transport()
def found_docs(w,config):
  result={}
  for typ in m.TYPES:
    ext=config.get("document_prefix","fbs-"+cabinet)+":"+SID+":"+typ
    rows=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
    result[typ]=[{"id":r.get("id"),"name":r.get("name"),"applicable":r.get("applicable"),"date":r.get("moment"),"store":m.href(r.get("store",{}))} for r in rows]
  orders=w.ms_rows("entity/customerorder",{"filter":"name="+SID})
  result["orders_by_name"]=[{"id":r.get("id"),"name":r.get("name"),"applicable":r.get("applicable")} for r in orders]
  return result
for cabinet in ("ooo","ip","china"):
 try:
  os.environ["WB_TOKEN_3"]=tokens[cabinet]
  db=ScopedCache(t,cabinet)
  config=db.get("fbs_document_chain:"+cabinet+":config:v1")
  w=m.Worker(t,db,config)
  supply=next((x for x in w.supplies() if x.get("id")==SID),None)
  state=db.get("fbs_document_chain:"+cabinet+":supply:v1:"+SID)
  docs=found_docs(w,config) if supply or state else {}
  print(json.dumps({"cabinet":cabinet,"present":supply is not None,"supply":supply,
    "ledger_status":(state or {}).get("status"),"ledger_error":(state or {}).get("error"),
    "ledger_inflight":(state or {}).get("inflight"),"documents":docs,"checked_at":m.now()},ensure_ascii=False),flush=True)
 except Exception as e:
  print(json.dumps({"cabinet":cabinet,"error":str(e) if isinstance(e,m.Stop) else type(e).__name__},ensure_ascii=False),flush=True)
