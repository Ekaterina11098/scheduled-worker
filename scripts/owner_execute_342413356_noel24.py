"""One-time owner-approved WB China MS 46-unit chain with frozen source + 24 Noel substitutions."""
import os,copy,json,collections,datetime as dt
import fbs_document_chain as m

SID="WB-GI-342413356"
APPROVAL_ID="owner-approved-342413356-noel24-20261231-01"
NOEL_SOURCES={"0-NoelBag-green1":1,"0-NoelBag-green3":1,"0-NoelBag-green6":2,"0-NoelBag-green7":1,"0-NoelBag-green9":1,"0-NoelBag-green15":2,"0-NoelBag-green16":1,"0-NoelBag-green17":2,"0-NoelBag-green18":2,"0-NoelBag-green22":1,"0-NoelBag-green23":1,"0-NoelBag-green28":1,"0-NoelBag-green32":2,"0-NoelBag-green33":1,"0-NoelBag-green34":1,"0-NoelBag-green36":1,"0-NoelBag-green37":1,"0-NoelBag-green39":1,"0-NoelBag-green40":1}
NOEL_TARGET="0-NoelBag-green"
OTHER_SOURCES={}
KEY=m.PREFIX+SID

class OwnerWorker(m.Worker):
 def order_annotation(self,supply,route=None):
  result=super().order_annotation(supply,route)
  pairs=[a+" ("+str(q)+") → "+NOEL_TARGET+" ("+str(q)+")" for a,q in NOEL_SOURCES.items()]
  pairs.extend(a+" (1) → "+target_lookup[n]["article"]+" (1)" for a,n in OTHER_SOURCES.items())
  result["description"]+=" | Замены в МС по согласованию владельца 31.12.2026: "+"; ".join(pairs)
  return result

t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG)
if not cfg or cfg.get("cabinet")!="token_3" or cfg.get("status")!="active" or cfg.get("writes_enabled") is not True:
 raise m.Stop("China seller scope inactive; no writes")
approval=db.get("fbs_document_chain:china:owner_approval:v1:"+APPROVAL_ID)
if not approval or approval.get("owner_confirmed") is not True or approval.get("cabinet")!="token_3" or approval.get("supply_ids")!=[SID] or m.stamp(approval["expires_at"])<=m.stamp(m.now()):
 raise m.Stop("Owner permission absent/expired; no writes")
if db.get("fbs_document_chain:china:owner_approval_used:v1:"+APPROVAL_ID):
 raise m.Stop("One-time owner approval already consumed")
state_old=db.get(KEY)
if not state_old or state_old.get("status") not in ("discovered","prepared") or state_old.get("inflight") or state_old.get("documents"):
 raise m.Stop("Existing/uncertain supply state; no writes")
w=OwnerWorker(t,db,cfg)
s=next((x for x in w.supplies() if x.get("id")==SID),None)
if not s or s.get("done") is not True or s.get("closedAt")!="2026-12-30T12:08:12Z":
 raise m.Stop("WB supply closed timestamp/status drift")
ext=cfg.get("document_prefix","fbs-china")+":"+SID
for typ in m.TYPES:
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext+":"+typ}):raise m.Stop("Existing document by externalCode")
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):raise m.Stop("Existing manual order; do not duplicate")
ids=t.request(m.WB,"api/marketplace/v3/supplies/"+SID+"/order-ids").get("orderIds")
if not isinstance(ids,list) or len(ids)!=46 or len(set(ids))!=46:raise m.Stop("WB order count/IDs changed")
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
 if not rows or not page.get("next"):raise m.Stop("Missing WB orders")
 cursor=page["next"]
statuses={}
for start in range(0,len(ids),100):
 response=t.request(m.WB,"api/v3/orders/status",method="POST",body={"orders":ids[start:start+100]})
 for status in response.get("orders",[]):
  if status.get("id") in statuses:raise m.Stop("Duplicate status")
  statuses[status["id"]]=status
if set(statuses)!=wanted:raise m.Stop("Statuses incomplete")
if any(m.excluded_from_picking(statuses[oid]) for oid in ids):raise m.Stop("Cancelled WB order, scope changed")
count=collections.Counter()
warehouses={}
for oid in ids:
 o=found[oid];article=o.get("article")
 if not isinstance(article,str) or not article.strip():raise m.Stop("Missing WB article")
 count[article.strip()]+=1
 warehouses[oid]=o.get("warehouseId")
if set(warehouses.values())!={2126188} or sum(count.values())!=46 or len(count)!=35:
 raise m.Stop("Wrong source warehouse / order count / unique SKU count")
if {a:count.get(a,0) for a in NOEL_SOURCES}!=NOEL_SOURCES:raise m.Stop("Noel source quantity changed")
if any(count.get(a,0)!=1 for a in OTHER_SOURCES):raise m.Stop("Additional 3 WB article scope changed")
index={}
for p in w.ms_rows("entity/product",{"filter":"archived=false"}):
 article=p.get("article")
 if isinstance(article,str) and not p.get("archived"):index.setdefault(article.strip().casefold(),[]).append(p)
def unique(article):
 found=index.get(article.casefold(),[])
 if len(found)!=1:raise m.Stop("Article missing/ambiguous: "+article)
 p=found[0]
 if p.get("variantsCount",0) or p.get("isSerialTrackable") or p.get("trackingType","NOT_TRACKED")!="NOT_TRACKED":
  raise m.Stop("Variants/serial/marking on "+article)
 return p
target_lookup={}
for n in set(OTHER_SOURCES.values()):
 products=[p for article,vals in index.items() if article.startswith(n+"-") and "bag" in article for p in vals if "сумка" in (p.get("name") or "").casefold()]
 if len(products)!=1:raise m.Stop("Replacement number ambiguous: "+n)
 target_lookup[n]=products[0]
replacement_map={a:NOEL_TARGET for a in NOEL_SOURCES}
replacement_map.update({a:target_lookup[n]["article"] for a,n in OTHER_SOURCES.items()})
required=collections.Counter(count)
for before,after in replacement_map.items():
 quantity=NOEL_SOURCES.get(before,1)
 if required.pop(before,0)!=quantity:raise m.Stop("Source article quantity drift "+before)
 required[after]+=quantity
if sum(required.values())!=46:raise m.Stop("Total scope changed")
positions=[]
for article,qty in sorted(required.items()):
 product=unique(article)
 positions.append({"quantity":qty,"price":0,"discount":0,"vat":0,"vatEnabled":False,"assortment":m.meta(product)})
if sum(p["quantity"] for p in positions)!=46:raise m.Stop("MS adjusted quantity mismatch")
# Explicit independent fresh stock check, blocking short/negative stock.
stock_payload=copy.deepcopy(cfg["templates"]["demand"])
stock_payload["store"]["meta"]["href"]=m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
stock_payload["positions"]=positions
w.require_available_stock(stock_payload,{"supply":s})
if db.get(KEY)!=state_old:raise m.Stop("Concurrent journal change; no writes")
state=copy.deepcopy(state_old)
state["supply"]=s;state["positions"]=positions;state["order_ids"]=sorted(ids)
state["owner_accounting_substitution"]={
 "approved_at":m.now(),"approval_id":APPROVAL_ID,
 "mapping":replacement_map,
 "original_wb_articles":dict(count),
 "original_wb_order_ids":sorted(ids),
 "replacement_quantities":{"0-NoelBag-green":24,**{target_lookup[n]["article"]:sum(v==n for v in OTHER_SOURCES.values()) for n in target_lookup}},
 "original_wb_total":46,"moysklad_total":46,"unchanged_units":22,
 "reason":"Owner-confirmed 24 digit-suffix Noel MS-only replacements, all 46 original WB order IDs and SKU quantities preserved",
 "repeat_execution_forbidden":True
}
state["status"]="prepared"
db.put(KEY,state)
# Supply origin independently checked from WB orders; Worker routing must not
# re-run positional mapping because 8 seller-only Noel SKUs have no MS product.
w._source_warehouse_supply_id=SID
w._source_warehouse_ids=warehouses
os.environ["FBS_EXECUTION_KIND"]="manual"
os.environ["FBS_OWNER_APPROVAL_ID"]=APPROVAL_ID
w.process(state)
result=db.get(KEY)
if not result or result.get("status")!="complete" or result.get("error") or result.get("inflight") or set(result.get("documents",{}))!=set(m.TYPES):
 raise m.Stop("Chain not complete; manual reconciliation, no blind replay")
expected=collections.Counter()
for p in positions:expected[m.href(p["assortment"])]+=p["quantity"]
annotation=w.order_annotation(s,result.get("warehouse_routing"))
verified={}
for typ in m.TYPES:
 uid=result["documents"][typ]["id"]
 doc=t.request(m.MS,"entity/"+typ+"/"+uid)
 rows=w.ms_rows("entity/"+typ+"/"+uid+"/positions")
 actual=collections.Counter()
 for p in rows:actual[m.href(p["assortment"])]+=p["quantity"]
 if doc.get("applicable") is not True or doc.get("sum")!=0 or actual!=expected or doc.get("description")!=annotation["description"]:
  raise m.Stop("Document readback mismatch "+typ)
 verified[typ]={"name":doc.get("name"),"id":uid,"posted":True,"quantity":sum(p.get("quantity",0) for p in rows)}
print(json.dumps({"result":"complete","supply_id":SID,"wb_total":46,"ms_total":46,"unchanged_units":22,
 "substitutions":replacement_map,"source_store":result.get("warehouse_routing",{}).get("source_store"),
 "return_store":result.get("warehouse_routing",{}).get("return_store"),"documents":verified,
 "comment":annotation["description"],"ledger_status":result["status"],"completed_at":result.get("completed_at")},ensure_ascii=False),flush=True)
