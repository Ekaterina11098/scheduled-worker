"""Strict read-only exact MS document existence audit for five WB supplies closed 2026-12-29."""
import os,json
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET":raise m.Stop("Write blocked")
  return super().request(base,path,method,body,params)
t=ReadOnly();token_china=os.environ["WB_TOKEN_3"]
groups={"china":["WB-GI-340676695","WB-GI-341477094","WB-GI-341739049","WB-GI-341934705"],"ooo":["WB-GI-341744919"]}
for cabinet,ids in groups.items():
 os.environ["WB_TOKEN_3"]=token_china if cabinet=="china" else os.environ["WB_TOKEN_1"]
 db=ScopedCache(t,cabinet);cfg=db.get("fbs_document_chain:"+cabinet+":config:v1");w=m.Worker(t,db,cfg)
 for sid in ids:
  out={"cabinet":cabinet,"supply":sid,"documents":{},"manual_orders":[],"issues":[]}
  try:
   state=db.get("fbs_document_chain:"+cabinet+":supply:v1:"+sid)
   out["journal_status"]=(state or {}).get("status")
   for typ in m.TYPES:
    ext=cfg.get("document_prefix","fbs-"+cabinet)+":"+sid+":"+typ
    found=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
    out["documents"][typ]=[{"id":d["id"],"name":d.get("name"),"posted":d.get("applicable"),"date":d.get("moment"),"sum":d.get("sum"),"description":d.get("description")} for d in found]
   manual=w.ms_rows("entity/customerorder",{"filter":"name="+sid})
   out["manual_orders"]=[{"id":d["id"],"name":d.get("name"),"posted":d.get("applicable"),"date":d.get("moment")} for d in manual]
   out["exists"]=any(out["documents"][typ] for typ in m.TYPES) or bool(manual)
  except Exception as e:out["issues"].append(str(e))
  print(json.dumps({"phase":"supply","result":out},ensure_ascii=False),flush=True)
