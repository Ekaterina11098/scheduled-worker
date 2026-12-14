"""Read-only WB China 329864687 verification against live WB and MoySklad."""
import json, datetime as dt
import fbs_document_chain as m
SID="WB-GI-329864687"
ORDER_ID=6464539554
t=m.Transport();db=m.Cache(t);config=db.get(m.CONFIG)
state=db.get(m.PREFIX+SID)
out={"supply_id":SID,"source":"WB China","journal_status":state.get("status") if state else None}
try:
 s=t.request(m.WB,"api/v3/supplies/"+SID)
 out["live_wb_supply"]={k:s.get(k) for k in ("id","name","done","createdAt","closedAt","scanDt","shippingDt","shippingType")}
except Exception as e:
 out["live_wb_supply_error"]=str(e)
try:
 v=t.request(m.WB,"api/marketplace/v3/supplies/"+SID+"/order-ids")
 out["live_supply_order_ids"]=v.get("orderIds")
except Exception as e:out["live_supply_order_ids_error"]=str(e)
try:
 st=t.request(m.WB,"api/v3/orders/status",method="POST",body={"orders":[ORDER_ID]})
 out["live_order_status"]=st.get("orders")
except Exception as e:out["live_order_status_error"]=str(e)
begin=int(dt.datetime(2026,12,8,tzinfo=dt.timezone.utc).timestamp())
end=int(dt.datetime(2026,12,14,23,59,tzinfo=dt.timezone.utc).timestamp())
cursor=0
for i in range(100):
 page=t.request(m.WB,"api/v3/orders",params={"limit":1000,"next":cursor,"dateFrom":begin,"dateTo":end})
 match=[o for o in page.get("orders",[]) if o.get("id")==ORDER_ID]
 if match:
  o=match[0]
  out["live_order"]={k:o.get(k) for k in ("id","article","nmId","warehouseId","createdAt","ddate","cancelDate","supplierStatus","wbStatus","isCancel")}
  break
 next_cursor=page.get("next")
 if not page.get("orders") or not next_cursor or next_cursor==cursor:break
 cursor=next_cursor
if state:
 out["document_checks"]={}
 for kind in m.TYPES:
  info=state.get("documents",{}).get(kind)
  if not info:continue
  try:
   doc=t.request(m.MS,"entity/"+kind+"/"+info["id"])
   pos=t.request(m.MS,"entity/"+kind+"/"+info["id"]+"/positions",params={"limit":100})
   out["document_checks"][kind]={"id":doc.get("id"),"name":doc.get("name"),"applicable":doc.get("applicable"),"sum":doc.get("sum"),"description":doc.get("description"),"moment":doc.get("moment"),"store":m.href(doc.get("store",{})),"positions":[{"quantity":p.get("quantity"),"product":m.href(p.get("assortment",{}))} for p in pos.get("rows",[])]}
  except Exception as e:out["document_checks"][kind]={"error":str(e)}
print(json.dumps(out,ensure_ascii=False))
