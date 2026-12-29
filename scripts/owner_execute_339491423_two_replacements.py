"""One-time owner-authorized China MS inventory substitution. Never update WB orders."""
import os,copy,json,collections
import fbs_document_chain as m

SID="WB-GI-341183001"
REPLACE={
 "363-CelineaBag-darkred":"683-CelineaBag-brown",
 "365-CelineaBag-green":"542-CelineaBag-darkbrown",
 "376-ReginaBag-zblack":"584-ReginaBag-dblack",
 "378-CelineaBag-yellow":"542-CelineaBag-darkbrown",
 "379-MiraBag-green":"667-MiraBag-beige",
 "380-MiraBag-grey":"667-MiraBag-beige",
 "382-MarielleBag-beige":"177-AngelaBag-brown",
 "663-CelineaBag-beige":"542-CelineaBag-darkbrown",
}
APPROVAL_ID="owner-approved-341183001-eight-replacements-20261229-01"
KEY=m.PREFIX+SID

class OwnerWorker(m.Worker):
 def order_annotation(self,supply,route=None):
  result=super().order_annotation(supply,route)
  changes="; ".join(a+" (1) -> "+b+" (1)" for a,b in REPLACE.items())
  result["description"]+=" | Учётная замена в МС по согласованию владельца 29.12.2026: "+changes
  return result

t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG)
if not cfg or cfg.get("cabinet")!="token_3" or cfg.get("status")!="active" or cfg.get("writes_enabled") is not True:
 raise m.Stop("China FBS configuration not active")
approval=db.get("fbs_document_chain:china:owner_approval:v1:"+APPROVAL_ID)
if not approval or approval.get("owner_confirmed") is not True or approval.get("cabinet")!="token_3" or approval.get("supply_ids")!=[SID] or m.stamp(approval["expires_at"])<=m.stamp(m.now()):
 raise m.Stop("Exact owner approval missing or expired")
if db.get("fbs_document_chain:china:owner_approval_used:v1:"+APPROVAL_ID):
 raise m.Stop("Owner permission already consumed; no replay")
current=db.get(KEY)
if not current or current.get("status")!="prepared" or current.get("inflight") or current.get("documents"):
 raise m.Stop("Supply journal changed; no new writes")
w=OwnerWorker(t,db,cfg)
supplies=[s for s in w.supplies() if s.get("id")==SID]
if len(supplies)!=1 or supplies[0].get("done") is not True:
 raise m.Stop("Target WB supply missing or not closed")
s=supplies[0]
if s.get("closedAt")!="2026-12-28T10:21:15Z":
 raise m.Stop("Supply closure changed")
ext=cfg.get("document_prefix","fbs-china")+":"+SID
for typ in m.TYPES:
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext+":"+typ}):
  raise m.Stop("Existing standard document "+typ)
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):
 raise m.Stop("Manual order already exists")
original_positions,ids=w.positions(s)
if len(ids)!=483 or sum(p["quantity"] for p in original_positions)!=483 or len(original_positions)!=104:
 raise m.Stop("Unexpected WB order count/positions")
if len(set(getattr(w,"_source_warehouse_ids",{}).values()))!=1 or set(w._source_warehouse_ids.values())!={2126188}:
 raise m.Stop("Unexpected WB source warehouse")
index=w._product_index
def unique(article):
 found=index.get(article.casefold(),[])
 if len(found)!=1:raise m.Stop("Missing or duplicate product "+article)
 return found[0]
from_hrefs={a:m.href(unique(a)) for a in REPLACE}
to_refs={a:m.meta(unique(a)) for a in set(REPLACE.values())}
if len(set(from_hrefs.values())|{m.href(ref) for ref in to_refs.values()})!=len(REPLACE)+len(to_refs):
 raise m.Stop("Substitution product identity overlaps")
for article,href in from_hrefs.items():
 found=[p for p in original_positions if m.href(p.get("assortment",{}))==href]
 if len(found)!=1 or found[0]["quantity"]!=1:raise m.Stop("Expected exactly 1 WB unit of "+article)
positions=copy.deepcopy(original_positions)
positions=[p for p in positions if m.href(p["assortment"]) not in from_hrefs.values()]
target_counts=collections.Counter(REPLACE.values())
for article,ref in to_refs.items():
 target_href=m.href(ref)
 matches=[p for p in positions if m.href(p["assortment"])==target_href]
 if len(matches)>1:raise m.Stop("Duplicate target product")
 if matches:matches[0]["quantity"]+=target_counts[article]
 else:positions.append({"quantity":target_counts[article],"price":0,"discount":0,"vat":0,"vatEnabled":False,"assortment":ref})
if sum(p["quantity"] for p in positions)!=483:raise m.Stop("Quantity changed by substitution")
expected=collections.Counter()
for p in positions:expected[m.href(p["assortment"])]+=p["quantity"]
if any(q<=0 for q in expected.values()):raise m.Stop("Invalid quantities")
stock_payload=copy.deepcopy(cfg["templates"]["demand"])
stock_payload["store"]["meta"]["href"]=m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
stock_payload["positions"]=positions
# Check fresh physical and available stock for every replacement and unchanged item.
w.require_available_stock(stock_payload,{"supply":s})
if db.get(KEY)!=current:raise m.Stop("Concurrent journal change")
state=copy.deepcopy(current)
state["supply"]=s
state["positions"]=positions
state["order_ids"]=ids
state["owner_accounting_substitution"]={
 "approved_at":m.now(),"approval_id":APPROVAL_ID,
 "original_wb_articles":{a:1 for a in REPLACE},
 "replacement_articles":dict(target_counts),
 "mapping":REPLACE,"original_positions":original_positions,
 "original_wb_total":483,"moysklad_total":483,
 "reason":"Owner-confirmed 8 unavailable variants substituted in MS only; WB source unchanged",
 "repeat_execution_forbidden":True
}
state["status"]="prepared"
db.put(KEY,state)
os.environ["FBS_EXECUTION_KIND"]="manual"
os.environ["FBS_OWNER_APPROVAL_ID"]=APPROVAL_ID
w.process(state)
result=db.get(KEY)
if not result or result.get("status")!="complete" or result.get("error") or result.get("inflight") or set(result.get("documents",{}))!=set(m.TYPES):
 raise m.Stop("Not completely verified; do not retry blindly")
verified={}
annotation=w.order_annotation(s,result.get("warehouse_routing"))
for typ in m.TYPES:
 uid=result["documents"][typ]["id"]
 doc=t.request(m.MS,"entity/"+typ+"/"+uid)
 rows=w.ms_rows("entity/"+typ+"/"+uid+"/positions")
 actual=collections.Counter()
 for p in rows:actual[m.href(p["assortment"])]+=p["quantity"]
 if doc.get("applicable") is not True or actual!=expected or doc.get("description")!=annotation["description"]:
  raise m.Stop("Readback mismatch "+typ)
 verified[typ]={"name":doc.get("name"),"id":uid,"posted":True,"quantity":sum(p.get("quantity",0) for p in rows)}
print(json.dumps({"result":"complete","supply_id":SID,"wb_total":483,"ms_total":483,"substitutions":REPLACE,
 "source_store":result.get("warehouse_routing",{}).get("source_store"),
 "return_store":result.get("warehouse_routing",{}).get("return_store"),
 "documents":verified,"comment":annotation["description"],"ledger_status":result["status"],"completed_at":result.get("completed_at")},ensure_ascii=False),flush=True)
