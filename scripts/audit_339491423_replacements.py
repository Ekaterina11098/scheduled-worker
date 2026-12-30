"""Read-only preflight for owner-approved China picking list 341739049 replacements."""
import os,json,collections
import fbs_document_chain as m
SID="WB-GI-341739049"
ORIG=("158-BonnieBag-brown","662-CelineaBag-blue")
t=m.Transport();db=m.Cache(t);cfg=db.get(m.CONFIG);w=m.Worker(t,db,cfg)
s=next((x for x in w.supplies() if x.get("id")==SID),None)
if not s or s.get("done") is not True:raise m.Stop("Supply not closed or missing")
state=db.get(m.PREFIX+SID)
if not state or state.get("status")=="complete" or state.get("inflight") or state.get("documents"):raise m.Stop("Ledger not safe")
prefix=cfg.get("document_prefix","fbs-china")+":"+SID
for typ in m.TYPES:
 if w.ms_rows("entity/"+typ,{"filter":"externalCode="+prefix+":"+typ}):raise m.Stop("Existing standard document "+typ)
if w.ms_rows("entity/customerorder",{"filter":"name="+SID}):raise m.Stop("Existing manual order")
positions,ids=w.positions(s)
if len(ids)!=48 or sum(p["quantity"] for p in positions)!=48:raise m.Stop("WB count changed")
by_article=w._product_index
def unique(article):
 p=by_article.get(article.casefold(),[])
 if len(p)!=1:raise m.Stop("Missing or duplicate product "+article)
 return p[0]
originals={a:m.href(unique(a)) for a in ORIG}
for art,href in originals.items():
 rows=[x for x in positions if m.href(x["assortment"])==href]
 if len(rows)!=1 or rows[0]["quantity"]!=1:raise m.Stop("Original not exactly 1: "+art)
bag73=[p for article,pp in by_article.items() if article.startswith("73-") and "bag" in article for p in pp if "сумка" in (p.get("name") or "").casefold()]
bag542=[p for article,pp in by_article.items() if article.startswith("542-") and "bag" in article for p in pp if "сумка" in (p.get("name") or "").casefold()]
if len(bag73)!=1 or len(bag542)!=1:raise m.Stop("73 or 542 bag not unambiguously identifiable")
replacement73=bag73[0]
replacement542=bag542[0]
if len({*originals.values(),m.href(replacement73),m.href(replacement542)})!=4:raise m.Stop("Substitution product overlaps")
if set(getattr(w,"_source_warehouse_ids",{}).values())!={2126188}:raise m.Stop("Unexpected WB origin warehouse")
effective=collections.Counter({m.href(p["assortment"]).split("?")[0]:p["quantity"] for p in positions})
for h in originals.values():effective[h.split("?")[0]]-=1
effective[m.href(replacement73).split("?")[0]]+=1
effective[m.href(replacement542).split("?")[0]]+=1
store=m.MS+"entity/store/3c67619d-f25d-11ee-0a80-0c6f000a027a"
rows=w.ms_rows("report/stock/all",{"filter":"store="+store,"stockMode":"all","quantityMode":"all"})
stock={m.href(r).split("?")[0]:r for r in rows}
shortages=[]
for href,q in effective.items():
 if q<=0:continue
 row=stock.get(href)
 if not row or not isinstance(row.get("quantity"),(int,float)) or not isinstance(row.get("stock"),(int,float)) or row["quantity"]<q or row["stock"]<q:
  shortages.append({"href":href,"needed":q,"stock":(row or {}).get("stock"),"available":(row or {}).get("quantity")})
def stockinfo(p):
 r=stock.get(m.href(p).split("?")[0],{})
 return {"article":p.get("article"),"name":p.get("name"),"stock":r.get("stock"),"available":r.get("quantity"),"reserve":r.get("reserve"),"row_found":bool(r)}
out={"phase":"preflight","supply":SID,"wb_done":s.get("done"),"closed_at":s.get("closedAt"),"wb_units":len(ids),"wb_positions":len(positions),"source_wb_warehouse":2126188,
 "originals":{a:stockinfo(unique(a)) for a in ORIG},"replacement_73":stockinfo(replacement73),"replacement_542":stockinfo(replacement542),
 "issues":shortages,"ready":not shortages,"journal_status":state.get("status"),"checked_at":m.now()}
print(json.dumps(out,ensure_ascii=False),flush=True)
