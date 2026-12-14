"""Resume exact WB China picking list 330319785 after confirmed restock. No duplicates."""
import copy, datetime as dt, json, collections
import fbs_document_chain as m

SID="WB-GI-330319785"
DAY="2026-12-11"
SOURCE="3c67619d-f25d-11ee-0a80-0c6f000a027a"
RETURN="c599b096-a784-11f1-0a80-15f1000f8193"
CNY="3c67e3a6-f25d-11ee-0a80-0c6f000a027f"
BELT="68-4belts115-black"
BELT_ID="29f85add-51b1-11f0-0a80-17f2000c03a7"

t=m.Transport();db=m.Cache(t);config=copy.deepcopy(db.get(m.CONFIG))
if not config or config.get("cabinet")!="token_3" or config.get("status")!="active" or not config.get("writes_enabled") or not config.get("scope_confirmed"):
 raise m.Stop("China cabinet not enabled")
for kind in m.TYPES:
 rate=config["templates"][kind].get("rate",{})
 if m.href(rate.get("currency",{})).rsplit("/",1)[-1]!=CNY:raise m.Stop("Non-CNY template for "+kind)
config["execution_policy"]={**config.get("execution_policy",{}),"forbid_negative_stock":True}
w=m.Worker(t,db,config)
gate=w.execution_permission(direct=True)
if gate:raise m.Stop(gate["reason"])
if getattr(w,"_execution_permit",{}).get("supply_ids")!={SID}:raise m.Stop("One-time authorization must cover only this supply")
key=m.PREFIX+SID
state=db.get(key)
if not state or state.get("status")!="prepared" or state.get("inflight") or state.get("documents"):
 raise m.Stop("Existing partial chain/double write; reconcile manually")
route=state.get("warehouse_routing") or {}
if route.get("source_store_id")!=SOURCE or route.get("return_store_id")!=RETURN or route.get("wb_warehouse_id")!=2126188:
 raise m.Stop("Warehouse routing differs from approved source")
supply=state["supply"]
if supply.get("id")!=SID or supply.get("name","").casefold()!="кизы" or not supply.get("done"):
 raise m.Stop("Unexpected WB supply metadata")
if m.stamp(supply["closedAt"]).astimezone(dt.timezone(dt.timedelta(hours=3))).date().isoformat()!=DAY:
 raise m.Stop("Wrong WB close day")
if len(state.get("order_ids",[]))!=53 or len(state.get("positions",[]))!=17 or sum(p["quantity"] for p in state["positions"])!=53:
 raise m.Stop("Frozen picking list not 53 items / 17 articles")
w.validate_source(state)
positions,ids=w.positions(supply)
if positions!=state["positions"] or ids!=state["order_ids"]:
 raise m.Stop("Current WB picking list differs from originally frozen positions")
belt_ref=m.MS+"entity/product/"+BELT_ID
if sum(p["quantity"] for p in positions if m.href(p["assortment"])==belt_ref)!=2:
 raise m.Stop("Black belt quantity changed")
belt=t.request(m.MS,"entity/product/"+BELT_ID)
if belt.get("article")!=BELT or belt.get("archived"):
 raise m.Stop("Belt product identity or status changed")
for kind in m.TYPES:
 ext=config.get("document_prefix","fbs-china")+":"+SID+":"+kind
 if w.ms_rows("entity/"+kind,{"filter":"externalCode="+ext}):
  raise m.Stop("Existing MS document found: "+kind)
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):
 raise m.Stop("Existing order by name; stop to avoid duplicates")
stock=copy.deepcopy(config["templates"]["demand"])
stock["store"]["meta"]["href"]=m.MS+"entity/store/"+SOURCE
stock["positions"]=positions
w.require_available_stock(stock,state)
w.process(state)
if state.get("status")!="complete":raise m.Stop("Document chain incomplete")
expected=collections.Counter()
for p in positions:expected[m.href(p["assortment"])]+=p["quantity"]
documents={}
for kind in m.TYPES:
 info=state["documents"][kind]
 doc=t.request(m.MS,"entity/"+kind+"/"+info["id"])
 dest=RETURN if kind=="salesreturn" else SOURCE
 if m.href(doc.get("store",{})).rsplit("/",1)[-1]!=dest or doc.get("applicable") is not True or doc.get("sum")!=0:
  raise m.Stop("MS document posting, sum, or warehouse mismatch: "+kind)
 currency=doc.get("rate",{}).get("currency",{})
 currency_id=m.href(currency).rsplit("/",1)[-1]
 live_currency=t.request(m.MS,"entity/currency/"+currency_id)
 if live_currency.get("isoCode")!="CNY":raise m.Stop("MS document not in yuan: "+kind)
 rows=w.ms_rows("entity/"+kind+"/"+info["id"]+"/positions")
 actual=collections.Counter()
 for item in rows:
  if item.get("price")!=0:raise m.Stop("Nonzero item price")
  actual[m.href(item["assortment"])]+=item["quantity"]
 if actual!=expected:raise m.Stop("Positions differ: "+kind)
 documents[kind]={"name":doc["name"],"id":doc["id"],"currency":"CNY","quantity":sum(actual.values()),"comment":doc.get("description")}
print(json.dumps({"status":"complete","supply":SID,"date":DAY,"quantity":53,"articles":17,"warehouse":"МСК","return":"Гонконг WB FBO","documents":documents},ensure_ascii=False))
