"""Read only prior-model valuation and receipt costs; no external mutations."""
import os,json,requests
from datetime import datetime,timezone
from china_moysklad_read import Reader,BASE
from moysklad_warehouses import select_store
KEY='china_agent:owner_oldmodel_cost30:v1'
def now():return datetime.now(timezone.utc).isoformat()
def run():
 s=requests.Session();rd=Reader();url=os.environ['SUPABASE_URL'].rstrip('/');sk=os.environ['SUPABASE_SECRET_KEY'];sh={'apikey':sk,**({} if (sk).startswith("sb_secret_") else {"Authorization": "Bearer " + (sk)})};mh={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN'],'Accept-Encoding':'gzip'}
 def save(o):
  r=s.post(url+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(sh,Prefer='resolution=merge-duplicates'),json={'cache_key':KEY,'payload':o,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=60);r.raise_for_status()
 o=dict(status='collecting',started_at=now(),rows=[],receipts=[],moysklad_writes=0,wb_writes=0,telegram_calls=0)
 stores=rd.pages('/entity/store',{});gua=select_store(stores,'guangzhou');o['currencies']=[{k:c.get(k) for k in ['id','name','isoCode','default']} for c in rd.pages('/entity/currency',{})]
 for n in ['161','163','164','165','141','590','143']:
  found={}
  for suffix in ['с','c']:
   for p in rd.pages('/entity/product',{'filter':'code='+n+suffix}):
    if p.get('code')==n+suffix:found[p['id']]=p
  e={'number':n}
  if len(found)!=1:e['error']='exact code missing/ambiguous'
  else:
   p=next(iter(found.values()));e['product']={k:p.get(k) for k in ['id','code','article','name','buyPrice','meta']}
   for tag,fil in [('gua','store='+gua['meta']['href']+';'),('all','')]:
    e[tag]=[{k:x.get(k) for k in ['article','code','stock','reserve','quantity','price']} for x in rd.pages('/report/stock/all',{'filter':fil+'stockMode=all;quantityMode=all;product='+p['meta']['href']})]
  o['rows'].append(e);save(o)
 ids={x['product']['id'] for x in o['rows'] if 'product'in x}
 for offset in [0,100]:
  r=s.get(BASE+'/entity/supply',headers=mh,params={'limit':100,'offset':offset,'order':'moment,desc','expand':'positions.assortment','filter':'applicable=true'},timeout=60);r.raise_for_status();docs=r.json().get('rows',[])
  for d in docs:
   pp=d.get('positions',{});pos=pp.get('rows',[])
   if pp.get('meta',{}).get('size',len(pos))>len(pos):pos=rd.pages('/entity/supply/'+d['id']+'/positions',{'expand':'assortment'})
   picked=[dict(quantity=p.get('quantity'),price=p.get('price'),discount=p.get('discount'),vat=p.get('vat'),product_id=p.get('assortment',{}).get('id'),article=p.get('assortment',{}).get('article')) for p in pos if p.get('assortment',{}).get('id')in ids]
   if picked:o['receipts'].append(dict(id=d['id'],name=d['name'],moment=d['moment'],rate=d.get('rate'),positions=picked))
  o['supply_documents_scanned']=offset+len(docs);save(o)
  if len(docs)<100:break
 o.update(status='complete',completed_at=now(),read_attempts=rd.read_attempts);save(o);print('Read completed',len(o['rows']),len(o['receipts']))
if __name__=='__main__':run()
