"""Read-only independently fetch all 56 orders of WB-GI-341401388 and test one Noel replacement."""
import os,datetime as dt,json,collections,time
import fbs_document_chain as m

SID="WB-GI-341401388"
NOEL_SOURCES={"0-NoelBag-green36":1,"0-NoelBag-green6":1,"0-NoelBag-green19":1,"0-NoelBag-green23":1,"0-NoelBag-green39":1,"0-NoelBag-green4":1,"0-NoelBag-green24":1,"0-NoelBag-green13":2}
NOEL_TARGET="0-NoelBag-green"
OTHER_SOURCES={"027-MadisonBag-zdarkred":"73","72-CelineaBag-zdarkred":"542","381-MarielleBag-black":"177"}
class StrictReadOnly(m.Transport):
 def request(self,base,path,method="GET",body=None,params=None):
  if method not in ("GET","POST") or (method=="POST" and not (base==m.WB and path=="api/v3/orders/status")):
   raise m.Stop("Read-only verification: write operation blocked")
  for attempt in range(3):
   try:return super().request(base,path,method,body,params)
   except m.Stop as e:
    if str(e)!="API transport outcome uncertain" or attempt==2:raise
    time.sleep(3*(attempt+1))
t=StrictReadOnly();db=m.Cache(t);cfg=db.get(m.CONFIG)
w=m.Worker(t,db,cfg)
s=next((x for x in w.supplies() if x.get("id")==SID),None)
if not s or s.get("done") is not True:raise m.Stop("WB supply is not closed or not found")
journal=db.get(m.PREFIX+SID)
if journal and (journal.get("status")=="complete" or journal.get("inflight") or journal.get("documents")):raise m.Stop("Already complete or commercial write uncertain")
for typ in m.TYPES:
 ext=cfg.get("document_prefix","fbs-china")+":"+SID+":"+typ
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext}):raise m.Stop("An MS document already exists")
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):raise m.Stop("Manual order already exists")
raw=t.request(m.WB,"api/marketplace/v3/supplies/"+SID+"/order-ids")
ids=raw.get("orderIds")
if not isinstance(ids,list) or len(ids)!=56 or len(set(ids))!=56:raise m.Stop("Unexpected WB order count")
wanted=set(ids);found={};cursor=0;visited=set();end=dt.datetime.now(dt.timezone.utc)
begin=end-dt.timedelta(days=30)+dt.timedelta(seconds=1)
while set(found)!=wanted:
 if cursor in visited:raise m.Stop("Order pagination cursor repeated")
 visited.add(cursor)
 page=t.request(m.WB,"api/v3/orders",params={"limit":1000,"next":cursor,"dateFrom":int(begin.timestamp()),"dateTo":int(end.timestamp())})
 rows=page.get("orders")
 if not isinstance(rows,list):raise m.Stop("WB order list malformed")
 for order in rows:
  if order.get("id") in wanted:found[order["id"]]=order
 if set(found)==wanted:break
 if not rows or not page.get("next"):raise m.Stop("Not all WB order IDs are accessible")
 cursor=page["next"]
statuses={}
for start in range(0,len(ids),100):
 response=t.request(m.WB,"api/v3/orders/status",method="POST",body={"orders":ids[start:start+100]})
 for o in response.get("orders",[]):statuses[o["id"]]=o
if set(statuses)!=wanted:raise m.Stop("WB order statuses incomplete")
count=collections.Counter()
warehouses=collections.Counter()
excluded=[]
for oid in ids:
 o=found[oid]
 if m.excluded_from_picking(statuses[oid]):
  excluded.append({"id":oid,"article":o.get("article"),"status":statuses[oid]})
  continue
 article=o.get("article")
 if not isinstance(article,str) or not article.strip():raise m.Stop("WB article missing")
 count[article.strip()]+=1
 warehouses[o.get("warehouseId")]+=1
if {a:count.get(a,0) for a in NOEL_SOURCES}!=NOEL_SOURCES:raise m.Stop("Noel source quantities changed")
if any(count.get(a,0)!=1 for a in OTHER_SOURCES):raise m.Stop("Other source SKU quantities changed")
if set(warehouses)!={2126188}:raise m.Stop("Unexpected supply warehouse: "+str(warehouses))
product_index={}
for p in w.ms_rows("entity/product",{"filter":"archived=false"}):
 a=p.get("article")
 if isinstance(a,str) and not p.get("archived"):product_index.setdefault(a.strip().casefold(),[]).append(p)
if len(product_index.get(NOEL_TARGET.casefold(),[]))!=1:raise m.Stop("Replacement Noel not unique")
target_products={}
for prefix in sorted(set(OTHER_SOURCES.values())):
 products=[p for article,pp in product_index.items() if article.startswith(prefix+"-") and "bag" in article and "сумка" in (p.get("name") or "").casefold() for p in pp]
 if len(products)!=1:raise m.Stop("Replacement #"+prefix+" ambiguous: "+str([p.get("article") for p in products]))
 target_products[prefix]=products[0]
target_articles={a:p.get("article") for a,p in target_products.items()}
required=collections.Counter(count)
for source,qty in NOEL_SOURCES.items():
 if required.pop(source,0)!=qty:raise m.Stop("Noel count drift: "+source)
 required[NOEL_TARGET]+=qty
for source,target in OTHER_SOURCES.items():
 if required.pop(source,0)!=1:raise m.Stop("Other source count drift: "+source)
 required[target_articles[target]]+=1
lookup_errors=[]
need_hrefs=collections.Counter()
for a,n in required.items():
 products=product_index.get(a.casefold(),[])
 if len(products)!=1:
  lookup_errors.append({"article":a,"needed":n,"matches":len(products)})
  continue
 p=products[0]
 if p.get("variantsCount",0) or p.get("isSerialTrackable") or p.get("trackingType","NOT_TRACKED")!="NOT_TRACKED":
  lookup_errors.append({"article":a,"needed":n,"reason":"variants_or_marking"})
  continue
 need_hrefs[m.href(p).split("?")[0]]+=n
stockrows=w.ms_rows("report/stock/all",{"filter":"store="+m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a","stockMode":"all","quantityMode":"all"})
stock={m.href(r).split("?")[0]:r for r in stockrows}
shortages=[]
for article,qty in required.items():
 matched=product_index.get(article.casefold(),[])
 if len(matched)!=1:continue
 product=m.href(matched[0]).split("?")[0];row=stock.get(product,{})
 if row.get("stock",0)<qty or row.get("quantity",0)<qty:
  shortages.append({"article":article,"required":qty,"stock":row.get("stock",0),"available":row.get("quantity",0)})
replacement_product=product_index[NOEL_TARGET.casefold()][0]
repl_stock=stock.get(m.href(replacement_product).split("?")[0],{})
output={"phase":"preflight","supply":SID,"date_closed":s.get("closedAt"),"wb_raw_orders":len(ids),"excluded":excluded,"effective_units":sum(count.values()),"unique_articles":len(count),"noel_source_count":dict(NOEL_SOURCES),"noel_replacement_target":NOEL_TARGET,"noel_replacement_units":sum(NOEL_SOURCES.values()),"noel_total_required_including_original":required[NOEL_TARGET],"noel_available":repl_stock.get("quantity"),"other_mapping":{a:target_articles[num] for a,num in OTHER_SOURCES.items()},"other_replacements":[{"name":p.get("name"),"article":p.get("article"),"available":stock.get(m.href(p).split("?")[0],{}).get("quantity"),"required_total":required[p.get("article")]} for p in target_products.values()],"warehouse_ids":dict(warehouses),"other_missing_articles":lookup_errors,"other_stock_shortages":shortages,"unchanged_units":sum(count.values())-sum(NOEL_SOURCES.values())-len(OTHER_SOURCES),"ready":not lookup_errors and not shortages,"journal_status":(journal or {}).get("status"),"checked_at":m.now()}
print(json.dumps(output,ensure_ascii=False),flush=True)
