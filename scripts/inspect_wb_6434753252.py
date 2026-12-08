"""Identify the single WB picking order omitted from 07 Dec PDF, read-only."""
import datetime as dt, json
import fbs_document_chain as m
target=6434753252
supply="WB-GI-327552453"
t=m.Transport()
current=t.request(m.WB,"api/marketplace/v3/supplies/"+supply+"/order-ids")
ids=current.get("orderIds",[])
if target not in ids: raise m.Stop("Extra order no longer in source supply's raw order list")
begin=int(dt.datetime(2026,11,15,tzinfo=dt.timezone.utc).timestamp())
end=int(dt.datetime(2026,12,9,tzinfo=dt.timezone.utc).timestamp())
cursor=0
visited=set()
found=None
for _ in range(500):
 if cursor in visited: raise m.Stop("WB pagination repeated cursor")
 visited.add(cursor)
 page=t.request(m.WB,"api/v3/orders",params={"limit":1000,"next":cursor,"dateFrom":begin,"dateTo":end})
 orders=page.get("orders")
 if not isinstance(orders,list):raise m.Stop("WB orders not readable")
 for order in orders:
  if order.get("id")==target:
   found={k:order.get(k) for k in ("id","article","nmId","warehouseId","createdAt","ddate","cancelDate","supplierStatus","wbStatus","isCancel","colorCode")}
   break
 if found is not None:break
 cursor=page.get("next")
 if not orders or not cursor:break
if found is None:raise m.Stop("Extra WB order not found in last 24 days")
statuses=t.request(m.WB,"api/v3/orders/status",method="POST",body={"orders":[target]})
status=[x for x in statuses.get("orders",[]) if x.get("id")==target]
print(json.dumps({"supply":supply,"extra_order":found,"status":status,"raw_supply_contains_order":True},ensure_ascii=False))
