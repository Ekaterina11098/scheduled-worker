"""Strict read-only exact MS document existence audit for WB-GI-342652909."""
import os,json
import fbs_document_chain as m
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET":raise m.Stop("Write blocked")
  return super().request(base,path,method,body,params)
t=ReadOnly();db=m.Cache(t);cfg=db.get(m.CONFIG);w=m.Worker(t,db,cfg);sid="WB-GI-342652909"
out={"supply":sid,"documents":{},"manual_orders":[],"issues":[]}
try:
 state=db.get(m.PREFIX+sid)
 out["journal_status"]=(state or {}).get("status")
 for typ in m.TYPES:
  ext=cfg.get("document_prefix","fbs-china")+":"+sid+":"+typ
  found=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext})
  out["documents"][typ]=[{"id":d["id"],"name":d.get("name"),"posted":d.get("applicable"),"date":d.get("moment"),"description":d.get("description")} for d in found]
 found=w.ms_rows("entity/customerorder",{"filter":"name="+sid})
 out["manual_orders"]=[{"id":d["id"],"name":d.get("name"),"posted":d.get("applicable")} for d in found]
 out["exists"]=bool(found) or any(out["documents"][typ] for typ in m.TYPES)
except Exception as e:out["issues"].append(str(e))
print(json.dumps({"phase":"supply","result":out},ensure_ascii=False),flush=True)
