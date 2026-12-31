"""Strict read-only reconciliation of two unrecognized Noel-suffixed WB China lists 30 Dec."""
import os,json,datetime as dt,collections,re
import fbs_document_chain as m
class ReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method!="GET" and not (base==m.WB and method=="POST" and path=="api/v3/orders/status"):raise m.Stop("Write prohibited")
  return super().request(base,path,method,body,params)
t=ReadOnly();w=m.Worker(t,m.Cache(t),{})
SIDS={"WB-GI-342226777":51,"WB-GI-342413356":46}
counts={};inventories={}
for p in w.ms_rows("entity/product",{"filter":"archived=false"}):
 a=p.get("article")
 if isinstance(a,str) and not p.get("archived"):inventories.setdefault(a.strip().casefold(),[]).append(p)
source=w.ms_rows("report/stock/all",{"filter":"store="+m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a","stockMode":"all","quantityMode":"all"})
stock={m.href(r).split("?")[0]:r for r in source}
end=dt.datetime.now(dt.timezone.utc);begin=end-dt.timedelta(days=30)+dt.timedelta(seconds=1)
for sid,expected in SIDS.items():
 raw=t.request(m.WB,"api/marketplace/v3/supplies/"+sid+"/order-ids");ids=raw.get("orderIds")
 if not isinstance(ids,list) or len(ids)!=expected or len(set(ids))!=expected:raise m.Stop("Raw WB ids changed "+sid)
 wanted=set(ids);found={};cursor=0;visited=set()
 while set(found)!=wanted:
  if cursor in visited:raise m.Stop("Orders cursor repeat")
  visited.add(cursor)
  page=t.request(m.WB,"api/v3/orders",params={"limit":1000,"next":cursor,"dateFrom":int(begin.timestamp()),"dateTo":int(end.timestamp())})
  rows=page.get("orders")
  if not isinstance(rows,list):raise m.Stop("Bad WB orders")
  for o in rows:
   if o.get("id") in wanted:found[o["id"]]=o
  if set(found)==wanted:break
  if not rows or not page.get("next"):raise m.Stop("WB orders missing "+sid)
  cursor=page["next"]
 statuses={}
 for start in range(0,len(ids),100):
  for row in t.request(m.WB,"api/v3/orders/status",method="POST",body={"orders":ids[start:start+100]}).get("orders",[]):
   statuses[row["id"]]=row
 if set(statuses)!=wanted:raise m.Stop("WB statuses incomplete "+sid)
 original=collections.Counter();excluded=[];warehouses=set()
 for oid in ids:
  o=found[oid]
  if m.excluded_from_picking(statuses[oid]):
   excluded.append({"id":oid,"article":o.get("article")})
   continue
  original[o["article"]]+=1
  warehouses.add(o.get("warehouseId"))
 if warehouses!={2126188}:raise m.Stop("Unexpected warehouse origin "+sid)
 mapped=collections.Counter()
 extra_noel=collections.Counter()
 for art,n in original.items():
  if re.fullmatch(r"0-NoelBag-green[0-9]+",art,re.I):
   extra_noel[art]+=n
   mapped["0-NoelBag-green"]+=n
  else:mapped[art]+=n
 missing=[];shortages=[]
 for a,n in sorted(mapped.items()):
  products=inventories.get(a.casefold(),[])
  if len(products)!=1:
   missing.append({"article":a,"needed":n,"matches":len(products)});continue
  p=products[0];href=m.href(p).split("?")[0];row=stock.get(href,{})
  if row.get("quantity",0)<n or row.get("stock",0)<n:
   shortages.append({"article":a,"needed":n,"available":row.get("quantity",0),"stock":row.get("stock",0)})
 print(json.dumps({"phase":"supply","id":sid,"raw_count":len(ids),"effective_count":sum(original.values()),"unique_original_articles":len(original),"excluded":excluded,"noel_suffixes":dict(extra_noel),"total_noel_suffix_units":sum(extra_noel.values()),"canonical_noel_total_required":mapped.get("0-NoelBag-green",0),"other_missing_articles":missing,"other_stock_shortages":shortages,"hypothetical_full_stock_available":not missing and not shortages,"checked_at":m.now()},ensure_ascii=False),flush=True)
