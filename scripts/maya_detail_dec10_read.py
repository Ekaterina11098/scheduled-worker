"""Narrow read-only stock and economics evidence; no marketplace mutations."""
import os,json,time,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache
from china_moysklad_read import read_stock
ROOT='china_agent:maya_detail:2026-12-10:read1'
NMS=[2361543016,2128836687,1473245495,1473242589]
def main():
 c=Cache()
 if c.get(ROOT):return
 original=requests.sessions.Session.request
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url.rsplit('/',1)[0]+'/')and u.path.endswith('/telegram_api_cache')and m in('GET','POST','PATCH')
  read=u.hostname=='api.moysklad.ru'and m=='GET'or u.hostname=='marketplace-api.wildberries.ru'and m=='POST'and u.path in('/api/v3/stocks/2373413','/api/v3/stocks/2126188')
  assert private or read,'Outside read-only scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 out=dict(status='reading',wb_writes=0,moysklad_writes=0,telegram_calls=0,errors={})
 assert c.create(ROOT,out)
 try:
  src=c.get('china_agent:advertising_source:2026-12-10:v2')
  cards=[r for r in src['catalogue']['rows']if r['nmID']in NMS];assert len(cards)==4
  out['cards']=cards;articles=[r['vendorCode']for r in cards]
  for role in('guangzhou','msk'):
   try:out[role]=read_stock(articles,role)
   except Exception as ex:out['errors'][role]=str(ex)[:180]
   c.put(ROOT,out)
  chars=[z['sizeID']for r in cards for z in r['sizes']]
  out['stock_mapping']={str(z['sizeID']):r['nmID']for r in cards for z in r['sizes']}
  out['wb_stocks']={}
  for wid in(2373413,2126188):
   time.sleep(1)
   r=requests.post('https://marketplace-api.wildberries.ru/api/v3/stocks/'+str(wid),headers={'Authorization':os.environ['WB_TOKEN_3']},json={'chrtIds':chars},timeout=45)
   if r.ok:out['wb_stocks'][str(wid)]=r.json()
   else:out['errors'][str(wid)]='HTTP '+str(r.status_code)
  out.update(status='complete',observed_at=datetime.now(timezone.utc).isoformat());c.put(ROOT,out)
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
