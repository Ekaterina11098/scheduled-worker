"""Owner-approved one-time China FBS ledger completion with three explicit MS SKU substitutions."""
import os,copy,json,datetime as dt
import fbs_document_chain as m

SID="WB-GI-339025415"
ORIGINALS=("359-CelesteBag-darkred","361-CelesteBag-black","358-CelesteBag-green")
REPLACEMENT="0-NoelBag-green"
APPROVAL_ID="owner-approved-339025415-sku-substitute-20261225-01"
KEY=m.PREFIX+SID

class OwnerWorker(m.Worker):
 def order_annotation(self,supply,route=None):
  result=super().order_annotation(supply,route)
  result["description"]+=" | учётная замена 359/361/358 Celeste (по 1) → 0 Noel green (3), согласовано 25.12"
  return result

t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG)
if not cfg or cfg.get("cabinet")!="token_3" or cfg.get("status")!="active" or cfg.get("writes_enabled") is not True:
 raise m.Stop("China stock deduction not enabled")
approval=db.get("fbs_document_chain:china:owner_approval:v1:"+APPROVAL_ID)
if not approval or approval.get("owner_confirmed") is not True or approval.get("cabinet")!="token_3" or approval.get("supply_ids")!=[SID] or m.stamp(approval["expires_at"])<=m.stamp(m.now()):
 raise m.Stop("Exact owner approval missing or expired")
if db.get("fbs_document_chain:china:owner_approval_used:v1:"+APPROVAL_ID):
 raise m.Stop("One-time approval has already been used")
current=db.get(KEY)
if current and (current.get("status")=="complete" or current.get("inflight") or current.get("documents")):
 raise m.Stop("Existing/uncertain supply documents: cannot perform replacement")
w=OwnerWorker(t,db,cfg)
supplies=[s for s in w.supplies() if s.get("id")==SID]
if len(supplies)!=1 or supplies[0].get("done") is not True:
 raise m.Stop("Supply absent/not closed")
s=supplies[0]
if s.get("closedAt")!="2026-12-25T05:03:49Z":
 raise m.Stop("Supply closure changed")
ext=cfg.get("document_prefix","fbs-china")+":"+SID
for typ in m.TYPES:
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext+":"+typ}):
  raise m.Stop("Existing document by externalCode: "+typ)
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):
 raise m.Stop("Existing manual order; no writes")
original_positions,ids=w.positions(s)
if len(ids)!=238 or sum(p["quantity"] for p in original_positions)!=238:
 raise m.Stop("Expected WB 238 ordered items; found changed scope")
index=w._product_index
def one_product(article):
 rows=index.get(article.casefold(),[])
 if len(rows)!=1:raise m.Stop("Product ambiguous: "+article)
 return rows[0]
source_hrefs={a:m.href(one_product(a)) for a in ORIGINALS}
replacement=m.meta(one_product(REPLACEMENT))
replacement_href=m.href(replacement)
for a,href in source_hrefs.items():
 matching=[p for p in original_positions if m.href(p.get("assortment",{}))==href]
 if len(matching)!=1 or matching[0]["quantity"]!=1:
  raise m.Stop("WB original SKU must be exactly one: "+a)
if len({*source_hrefs.values(),replacement_href})!=4:
 raise m.Stop("Product identities overlap")
origin_ids=getattr(w,"_source_warehouse_ids",{})
if len(origin_ids)!=len(ids) or set(origin_ids.values())!={2126188}:
 raise m.Stop("WB delivery origin not uniquely Moscow")
# Make an internal MS inventory substitution. Never change WB order payloads.
positions=copy.deepcopy(original_positions)
positions=[p for p in positions if m.href(p.get("assortment",{})) not in source_hrefs.values()]
matching=[p for p in positions if m.href(p.get("assortment",{}))==replacement_href]
if len(matching)>1:raise m.Stop("Replacement product duplicated in original positions")
if matching:matching[0]["quantity"]+=3
else:positions.append({"quantity":3,"price":0,"discount":0,"vat":0,"vatEnabled":False,"assortment":replacement})
if sum(p["quantity"] for p in positions)!=238:
 raise m.Stop("Substitution quantity changed")
stock_payload=copy.deepcopy(cfg["templates"]["demand"])
stock_payload["store"]["meta"]["href"]=m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
stock_payload["positions"]=positions
w.require_available_stock(stock_payload,{"supply":s})
if db.get(KEY)!=current:raise m.Stop("Supply journal changed concurrently")
state=current or {"supply":s,"status":"discovered","discovered_at":m.now()}
state["positions"]=positions
state["order_ids"]=ids
state["owner_accounting_substitution"]={
 "approved_at":m.now(),
 "original_wb_articles":{a:1 for a in ORIGINALS},
 "moysklad_replacement_article":REPLACEMENT,
 "moysklad_replacement_units":3,
 "original_positions":original_positions,
 "original_wb_total":238,
 "ms_total":238,
 "reason":"Owner confirmed 3 Celeste variants absent at MS Moscow; MS-only substitution, WB source not changed",
 "approval_id":APPROVAL_ID
}
state["status"]="prepared"
db.put(KEY,state)
os.environ["FBS_EXECUTION_KIND"]="manual"
os.environ["FBS_OWNER_APPROVAL_ID"]=APPROVAL_ID
w.process(state)
result=db.get(KEY)
if not result or result.get("status")!="complete" or result.get("error") or result.get("inflight") or set(result.get("documents",{}))!=set(m.TYPES):
 raise m.Stop("Not fully complete; reconcile ledger before any retry")
verified={}
for typ in m.TYPES:
 id=result["documents"][typ]["id"]
 doc=t.request(m.MS,"entity/"+typ+"/"+id)
 live=w.ms_rows("entity/"+typ+"/"+id+"/positions")
 from collections import Counter
 actual=Counter({m.href(p.get("assortment",{})):p.get("quantity") for p in live})
 expected=Counter({m.href(p.get("assortment",{})):p.get("quantity") for p in positions})
 if doc.get("applicable") is not True or actual!=expected or doc.get("description")!=w.order_annotation(s,result.get("warehouse_routing"))["description"]:
  raise m.Stop("Document mismatch in post-readback: "+typ)
 verified[typ]={"name":doc.get("name"),"id":id,"posted":True,"quantity":sum(p.get("quantity",0) for p in live)}
print(json.dumps({"result":"complete","supply_id":SID,"source":"МСК","return_store":result.get("warehouse_routing",{}).get("return_store"),"wb_units":238,"ms_units":238,"replacements":result["owner_accounting_substitution"]["original_wb_articles"],"replacement_article":REPLACEMENT,"replacement_units":3,"documents":verified,"ledger_status":result["status"],"completed_at":result.get("completed_at")},ensure_ascii=False),flush=True)
