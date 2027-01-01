"""Fast source census for closed 31 Dec 2026 Moscow WB supplies + Ozon dispatch acts."""
import os,json,datetime as dt
import fbs_document_chain as m
from fbs_wb_cabinets import ScopedCache
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET": raise m.Stop("Read-only census")
  return super().request(base,path,method,body,params)
t=ReadOnly();tz=dt.timezone(dt.timedelta(hours=3));target=dt.date(2026,12,31)
tokens={k:os.environ["WB_TOKEN_"+v] for k,v in (("china","3"),("ip","2"),("ooo","1"))}
for cabinet in ("china","ip","ooo"):
 try:
  os.environ["WB_TOKEN_3"]=tokens[cabinet]
  db=ScopedCache(t,cabinet);cfg=db.get("fbs_document_chain:"+cabinet+":config:v1")
  w=m.Worker(t,db,cfg);selected=[]
  supplies=w.supplies()
  for s in supplies:
   if not s.get("done") or not s.get("closedAt"):continue
   if m.stamp(s["closedAt"]).astimezone(tz).date()!=target:continue
   sid=s["id"];state=db.get("fbs_document_chain:"+cabinet+":supply:v1:"+sid)
   orders=t.request(m.WB,"api/marketplace/v3/supplies/"+sid+"/order-ids").get("orderIds",[])
   selected.append({"id":sid,"name":s.get("name"),"closed_at":s.get("closedAt"),"raw_orders":len(orders),"journal_status":(state or {}).get("status"),"journal_documents":(state or {}).get("documents"),"journal_error":(state or {}).get("error")})
  print(json.dumps({"phase":"cabinet","cabinet":cabinet,"closed_count":len(selected),"supplies":selected},ensure_ascii=False),flush=True)
 except Exception as e:print(json.dumps({"phase":"error","cabinet":cabinet,"error":str(e)},ensure_ascii=False),flush=True)
try:
 from fbs_ozon_chain import acts
 acts_all=acts();selected=[{"id":a.get("id"),"date":a.get("departure_date")} for a in acts_all if a.get("departure_date")=="2026-12-31"]
 print(json.dumps({"phase":"ozon","acts":selected,"all_dates":[{"id":a.get("id"),"date":a.get("departure_date")} for a in acts_all]},ensure_ascii=False),flush=True)
except Exception as e:print(json.dumps({"phase":"error","cabinet":"ozon","error":str(e)},ensure_ascii=False),flush=True)
