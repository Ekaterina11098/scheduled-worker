"""Strict read-only preflight for owner-directed China single-supply inventory substitution."""
import os, json, collections, datetime
import fbs_document_chain as m

SID="WB-GI-339025415"
ORIGINALS=("359-CelesteBag-darkred","361-CelesteBag-black","358-CelesteBag-green")
REPLACEMENT="0-NoelBag-green"
t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG)
if not cfg or cfg.get("cabinet")!="token_3" or cfg.get("status")!="active" or cfg.get("writes_enabled") is not True:raise m.Stop("China config not active")
w=m.Worker(t,db,cfg)
supplies=[s for s in w.supplies() if s.get("id")==SID]
if len(supplies)!=1 or not supplies[0].get("done"):raise m.Stop("Target WB supply missing or not closed")
s=supplies[0]
state=db.get(m.PREFIX+SID)
if state and (state.get("documents") or state.get("inflight") or state.get("status")=="complete"):raise m.Stop("Existing/uncertain chain; no substitution")
ext=cfg.get("document_prefix","fbs-china")+":"+SID
docs={}
for typ in m.TYPES:
 found=w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext+":"+typ})
 docs[typ]=[{"id":d["id"],"name":d.get("name"),"applicable":d.get("applicable")} for d in found]
manual=w.ms_rows("entity/customerorder",{"filter":"name="+SID})
if any(docs.values()) or manual:raise m.Stop("Existing documents require reconciliation")
positions,ids=w.positions(s)
src_by_href=collections.Counter({m.href(p["assortment"]):p["quantity"] for p in positions})
index=getattr(w,"_product_index")
original_ids={}
for a in ORIGINALS:
 products=index.get(a.casefold(),[])
 if len(products)!=1:raise m.Stop("Original ambiguous: "+a)
 original_ids[a]=m.href(products[0])
target_products=index.get(REPLACEMENT.casefold(),[])
if len(target_products)!=1:raise m.Stop("Replacement ambiguous: "+REPLACEMENT)
replacement_href=m.href(target_products[0])
counts={a:src_by_href.get(h,0) for a,h in original_ids.items()}
if any(v!=1 for v in counts.values()):raise m.Stop("Original quantities not each one: "+json.dumps(counts))
if replacement_href in original_ids.values():raise m.Stop("Identical substitution product")
ids_by_order=getattr(w,"_source_warehouse_ids",{})
warehouses=sorted(set(ids_by_order.values()))
if warehouses!=[2126188]:raise m.Stop("Unexpected source warehouse: "+str(warehouses))
store="https://api.moysklad.ru/api/remap/1.2/entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
rows=w.ms_rows("report/stock/all",{"filter":"store="+store,"stockMode":"all","quantityMode":"all"})
stock={m.href(r).split("?")[0]:r for r in rows}
normalized={h.split("?")[0]:q for h,q in src_by_href.items()}
effective=collections.Counter(normalized)
for h in original_ids.values():effective[h]-=1
effective[replacement_href]+=3
if any(q<0 for q in effective.values()):raise m.Stop("Invalid substitution positions")
issues=[]
for h,qty in effective.items():
 if qty<=0:continue
 found=stock.get(h,{})
 available=found.get("quantity")
 physical=found.get("stock")
 if not found or not isinstance(available,(int,float)) or not isinstance(physical,(int,float)) or available<qty or physical<qty:
  issues.append({"product_href":h,"required":qty,"available":available,"physical":physical,"row_present":bool(found)})
reported_stocks={}
for a,h in {**original_ids,REPLACEMENT:replacement_href}.items():
 v=stock.get(h.split("?")[0],{})
 reported_stocks[a]={"stock":v.get("stock"),"available":v.get("quantity"),"reserve":v.get("reserve"),"row_present":bool(v)}
print(json.dumps({"phase":"preflight","supply_id":SID,"name":s.get("name"),"done":s.get("done"),"closed_at":s.get("closedAt"),"wb_orders":len(ids),"original_units":sum(src_by_href.values()),"original_skus":len(positions),"source_wb_warehouses":warehouses,"originals":counts,"replacement_article":REPLACEMENT,"replacement_units":3,"stock":reported_stocks,"other_stock_issues":issues,"existing_documents":docs,"manual_orders":len(manual),"journal_status":(state or {}).get("status"),"preflight_ready":not issues,"checked_at":m.now()},ensure_ascii=False),flush=True)
