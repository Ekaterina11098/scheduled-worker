"""Strict no-commercial-write preflight for owner-approved 8 substitutions, China WB-GI-341183001."""
import os,json,collections
import fbs_document_chain as m
SID="WB-GI-341183001"
ORIGINALS=("363-CelineaBag-darkred","365-CelineaBag-green","376-ReginaBag-zblack","378-CelineaBag-yellow","379-MiraBag-green","380-MiraBag-grey","382-MarielleBag-beige","663-CelineaBag-beige")
TARGET_NUMBERS={"363-CelineaBag-darkred":"683","365-CelineaBag-green":"542","376-ReginaBag-zblack":"584","378-CelineaBag-yellow":"542","379-MiraBag-green":"667","380-MiraBag-grey":"667","382-MarielleBag-beige":"177","663-CelineaBag-beige":"542"}
t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG);w=m.Worker(t,db,cfg)
s=next((x for x in w.supplies() if x.get("id")==SID),None)
if not s or s.get("done") is not True:raise m.Stop("Supply missing/not closed")
state=db.get(m.PREFIX+SID)
if not state or state.get("status")=="complete" or state.get("inflight") or state.get("documents"):raise m.Stop("Existing/uncertain chain")
for typ in m.TYPES:
 ext=cfg.get("document_prefix","fbs-china")+":"+SID+":"+typ
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+ext}):raise m.Stop("Existing document by externalCode")
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):raise m.Stop("Existing named customer order")
positions,ids=w.positions(s)
if len(ids)!=483 or sum(p["quantity"] for p in positions)!=483:raise m.Stop("WB count differs from 483")
if set(getattr(w,"_source_warehouse_ids",{}).values())!={2126188}:raise m.Stop("Source warehouse not Moscow")
index=w._product_index
def unique(article):
 found=index.get(article.casefold(),[])
 if len(found)!=1:raise m.Stop("Product missing/ambiguous: "+article)
 return found[0]
target_lookup={}
for n in sorted(set(TARGET_NUMBERS.values())):
 products=[p for art,vals in index.items() if art.startswith(n+"-") for p in vals]
 if len(products)!=1:raise m.Stop("Target number "+n+" ambiguous: "+str([(p.get("article"),p.get("name")) for p in products]))
 target_lookup[n]=products[0]
from_hrefs={a:m.href(unique(a)) for a in ORIGINALS}
for a,href in from_hrefs.items():
 found=[p for p in positions if m.href(p["assortment"])==href]
 if len(found)!=1 or found[0]["quantity"]!=1:raise m.Stop("Original not exactly 1: "+a)
if len(set(from_hrefs.values())|{m.href(p) for p in target_lookup.values()})!=len(ORIGINALS)+len(target_lookup):raise m.Stop("Unexpected overlapping product references")
effective=collections.Counter()
for p in positions:effective[m.href(p["assortment"]).split("?")[0]]+=p["quantity"]
for a,href in from_hrefs.items():
 effective[href.split("?")[0]]-=1
 effective[m.href(target_lookup[TARGET_NUMBERS[a]]).split("?")[0]]+=1
if sum(effective.values())!=483 or any(q<0 for q in effective.values()):raise m.Stop("Substitution changed total")
store=m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
stockrows=w.ms_rows("report/stock/all",{"filter":"store="+store,"stockMode":"all","quantityMode":"all"})
stock={m.href(r).split("?")[0]:r for r in stockrows}
shortages=[]
for href,q in effective.items():
 if q<=0:continue
 r=stock.get(href,{})
 if r.get("stock",0)<q or r.get("quantity",0)<q:
  shortages.append({"href":href,"needed":q,"stock":r.get("stock",0),"available":r.get("quantity",0)})
targets={}
for n,p in target_lookup.items():
 r=stock.get(m.href(p).split("?")[0],{})
 targets[n]={"article":p.get("article"),"name":p.get("name"),"available":r.get("quantity",0),"stock":r.get("stock",0),
    "required_total":effective[m.href(p).split("?")[0]]}
out={"phase":"preflight","supply":SID,"name":s.get("name"),"closed_at":s.get("closedAt"),"wb_units":len(ids),"original_positions":len(positions),
"source_warehouse_ids":sorted(set(w._source_warehouse_ids.values())),
"originals":{a:1 for a in ORIGINALS},"targets":targets,"mapping":{a:target_lookup[n].get("article") for a,n in TARGET_NUMBERS.items()},
"additional_shortages":shortages,"existing_documents":False,"journal_status":state.get("status"),
"ready":not shortages,"checked_at":m.now()}
print(json.dumps(out,ensure_ascii=False),flush=True)
