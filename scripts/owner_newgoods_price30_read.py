"""Bounded exact10-product price inputs: read-only MoySklad/WB; no marketplace changes."""
import os,json,re,time,requests
from datetime import datetime,timezone
from china_moysklad_read import Reader,BASE
from moysklad_warehouses import select_store
ROOT='china_agent:owner_newgoods_price30:v1'
CODES=['366','367','368','369','370','371','143','372','373','374']
def now():return datetime.now(timezone.utc).isoformat()
def run():
 s=requests.Session();sb=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];mt=os.environ['MOYSKLAD_API_TOKEN'];reader=Reader()
 assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sh={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})}
 def save(v):
  r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(sh,Prefer='resolution=merge-duplicates,return=minimal'),json={'cache_key':ROOT+':inputs','payload':v,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=60);r.raise_for_status()
 r=s.get(sb+'/rest/v1/telegram_api_cache',headers=sh,params={'cache_key':'eq.'+ROOT+':inputs','select':'payload'},timeout=45);r.raise_for_status();rows=r.json()
 if rows and rows[0]['payload'].get('status')=='complete':print('Saved inputs already complete; no repeat');return
 out=dict(status='collecting',started_at=now(),rows=[],wb_writes=0,moysklad_writes=0,telegram_calls=0);save(out)
 currencies=reader.pages('/entity/currency',{});out['currencies']=[{k:r.get(k)for k in ['id','name','isoCode','default','meta']}for r in currencies];default=[c for c in currencies if c.get('default')is True];assert len(default)==1 and default[0]['isoCode']in['CNY','RUB'];out['stock_currency']=default[0]['isoCode']
 stores=reader.pages('/entity/store',{});gua=select_store(stores,'guangzhou');out['warehouse']={k:gua.get(k)for k in ['id','name','meta']}
 for code in CODES:
  found={}
  for suffix in ['с','c']:
   for p in reader.pages('/entity/product',{'filter':'code='+code+suffix}):
    if p.get('code')==code+suffix:found[p['id']]=p
  entry=dict(number=code)
  if len(found)!=1:entry['error']='Missing or ambiguous exact product code'
  else:
   p=next(iter(found.values()));entry['product']={k:p.get(k)for k in ['id','meta','code','article','name','description','weight','volume','buyPrice','salePrices','attributes','archived']};href=p['meta']['href']
   stock=reader.pages('/report/stock/all',{'filter':'store='+gua['meta']['href']+';stockMode=all;quantityMode=all;product='+href})
   entry['guangzhou_stock']=[{k:x.get(k)for k in ['article','code','stock','reserve','quantity','price','sum']}for x in stock]
   glob=reader.pages('/report/stock/all',{'filter':'stockMode=all;quantityMode=all;product='+href})
   entry['all_stock']=[{k:x.get(k)for k in ['article','code','stock','reserve','quantity','price','sum']}for x in glob]
  out['rows'].append(entry);save(out)
 # Recent posted supplies: preserve ONLY matched positions and financial metadata.
 ids={x['product']['id']for x in out['rows']if x.get('product')};matches=[]
 r=s.get(BASE+'/entity/supply',headers={'Authorization':'Bearer '+mt,'Accept-Encoding':'gzip'},params={'limit':10,'order':'moment,desc','expand':'positions.assortment','filter':'applicable=true'},timeout=55);r.raise_for_status()
 for d in r.json().get('rows',[]):
  pos=d.get('positions',{}).get('rows',[])
  picked=[{k:p.get(k)for k in ['id','quantity','price','discount','vat','assortment']}for p in pos if p.get('assortment',{}).get('id')in ids]
  if picked:matches.append(dict(id=d['id'],name=d['name'],moment=d['moment'],rate=d.get('rate'),positions=picked,applicable=d.get('applicable')))
 out['receipt_matches']=matches;save(out)
 # Bound content pagination, retain only the exact ten numeric article prefixes.
 cards=[];cursor={'limit':100};seen=set()
 for _ in range(12):
  body={'settings':{'sort':{'ascending':False},'cursor':cursor,'filter':{'withPhoto':-1}}}
  r=s.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':token},json=body,timeout=55);r.raise_for_status();j=r.json()
  if j.get('error'):raise ValueError('WB catalogue read error')
  page=j.get('cards',[]);assert isinstance(page,list)
  for c in page:
   m=re.match(r'^(\d+)-',str(c.get('vendorCode','')))
   if m and str(int(m.group(1)))in CODES:cards.append(c)
  cur=j.get('cursor')or{}
  if cur.get('total',len(page))<100:break
  sig=(cur.get('updatedAt'),cur.get('nmID'));assert all(sig)and sig not in seen;seen.add(sig);cursor={'limit':100,'updatedAt':sig[0],'nmID':sig[1]}
 else:raise ValueError('Catalogue coverage bounded limit reached')
 out['wb_cards']=cards
 r=s.get('https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',headers={'Authorization':token},params={'limit':1000,'offset':0},timeout=55);r.raise_for_status();prices=r.json()['data']['listGoods'];assert len(prices)<1000
 out['wb_prices']=[p for p in prices if re.match(r'^(366|367|368|369|370|371|143|372|373|374)-',p.get('vendorCode',''))]
 r=s.get('https://common-api.wildberries.ru/api/v1/tariffs/commission',headers={'Authorization':token},params={'locale':'ru'},timeout=55)
 if r.ok:out['commission']=r.json()
 else:out['commission_error']='HTTP '+str(r.status_code)
 out.update(status='complete',completed_at=now(),ms_read_attempts=reader.read_attempts);save(out)
 print(json.dumps(dict(status='complete',products=len(out['rows']),cards=len(cards),receipt_matches=len(matches),completed_at=out['completed_at'],wb_writes=0,moysklad_writes=0)))
if __name__=='__main__':run()
