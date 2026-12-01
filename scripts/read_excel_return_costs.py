"""Read current unit costs for a private Excel-only request; no accounting writes."""
import os,sys
from decimal import Decimal,ROUND_FLOOR
sys.path.insert(0,"scripts")
import fbs_document_chain as m
ROOT=os.environ["EXCEL_COST_ROOT"]
assert ROOT.startswith("excel_return_costs:") and ROOT.endswith(":")
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if base==m.MS and method!="GET":raise m.Stop("Accounting writes prohibited")
  if base==m.WB:raise m.Stop("Marketplace requests prohibited")
  return super().request(base,path,method,body,params)
t=ReadOnly();db=m.Cache(t);w=m.Worker(t,db,{})
cfg=db.get(ROOT+"request:v1")
assert cfg["status"]=="authorized_read_only" and cfg["ms_writes"] is False
out={"status":"reading","at":m.now(),"run_id":os.environ.get("GITHUB_RUN_ID"),"costs":{},"ms_writes":False}
def save():db.put(ROOT+"result:v1",out)
def norm(x):return m.href(x).split("?")[0]
try:
 save()
 cur=t.request(m.MS,"context/companysettings")["currency"]
 assert cur["isoCode"]==cfg["report_currency"]=="CNY" and cur["default"] is True and cur["rate"]==1
 out["currency"]={k:cur.get(k) for k in ("id","name","isoCode","rate","default","system")}
 st=t.request(m.MS,"entity/store/"+cfg["store_id"]);assert st["name"]=="Гонконг WB FBO"
 stocks={norm(r):r for r in w.ms_rows("report/stock/all",{"filter":"store="+norm(st)+";stockMode=all;quantityMode=all"})}
 for a in cfg["articles"]:
  ps=w.ms_rows("entity/product",{"filter":"article="+a+";archived=false"})
  assert len(ps)==1 and ps[0]["article"].casefold()==a.casefold()
  p=ps[0];s=stocks.get(norm(p),{})
  v=Decimal(str(s.get("price") or 0))
  assert v>0,"Current warehouse unit cost missing"
  out["costs"][a.casefold()]={"product_id":p["id"],"unit_minor":str(v),"CK":int((v/100).to_integral_value(rounding=ROUND_FLOOR)),"source":"current FBO stock","store_id":st["id"],"currency":"CNY","at":m.now()}
  save()
 out["status"]="complete";save();print("Read-only Excel costs saved privately.")
except Exception as e:
 out["status"]="error";out["error"]=str(e);save();raise
