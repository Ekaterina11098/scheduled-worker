"""Read missing route stocks and one bag search minimum; proposals only."""
import os,json,time
from datetime import datetime,timezone
from urllib.parse import urlparse
import requests
ROOT='china_agent:owner_proposal_recheck30:v1'
def run():
 sb=os.environ['SUPABASE_URL'].rstrip('/');assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sess=requests.Session()
 def now():return datetime.now(timezone.utc).isoformat()
 def req(method,url,body=None,params=None):
  p=urlparse(url);db=p.hostname=='abxgjoqlddhtcmjcjwxw.supabase.co'
  assert db and p.path=='/rest/v1/telegram_api_cache'and(method=='GET'or method=='POST'and body['cache_key']==ROOT+':extra')or p.hostname=='marketplace-api.wildberries.ru'and method=='POST'and p.path in ['/api/v3/stocks/2373413','/api/v3/stocks/2308581','/api/v3/stocks/2393088']or p.hostname=='advert-api.wildberries.ru'and method=='POST'and p.path=='/api/advert/v1/bids/min'and body['advert_id']==41298169
  t=os.environ['SUPABASE_SECRET_KEY']if db else os.environ['WB_TOKEN_3'];h={'Authorization':('Bearer 'if db else'')+t}
  if db:
   h.update(apikey=t,Prefer='resolution=ignore-duplicates,return=representation')
   if t.startswith('sb_secret_'):h.pop('Authorization',None)
  r=sess.request(method,url,headers=h,json=body,params=params,timeout=(10,60));assert r.ok,str(r.status_code)+' '+p.path
  return r.json()if r.content else None
 def get(key):
  rows=req('GET',sb+'/rest/v1/telegram_api_cache',params={'cache_key':'eq.'+key,'select':'payload'});return rows[0]['payload']if rows else None
 if get(ROOT+':extra'):print('already_saved_no_WB_reads');return
 v=get('china_agent:advertising_full_growth:2026-11-30:v1:inputs');d=get(ROOT+':reads')
 missing=set(map(int,v['published_stock']['missing_nm_ids']));sizes=[s['sizeID']for p in d['prices']['data']['listGoods']if p['nmID']in missing for s in p['sizes']]
 out={'created_at':now(),'warehouse_stocks':{},'wb_writes':0,'telegram_calls':0,'ms_writes':0}
 for wid in [2373413,2308581,2393088]:
  out['warehouse_stocks'][str(wid)]=req('POST','https://marketplace-api.wildberries.ru/api/v3/stocks/'+str(wid),{'chrtIds':sizes});time.sleep(1)
 cp=next(c for c in d['campaigns']['adverts']if c['id']==41298169);nm=next(n['nm_id']for n in cp['nm_settings']if n['subject']['id']==50)
 out['bag_search_quote']=req('POST','https://advert-api.wildberries.ru/api/advert/v1/bids/min',{'advert_id':41298169,'nm_ids':[nm],'payment_type':'cpc','placement_types':['search']})
 out.update(status='complete',completed_at=now(),quote_basis='same_subject_cpc_placement_owner_verified_v1',quote_context_campaign=41298169,quote_context_nm=nm)
 req('POST',sb+'/rest/v1/telegram_api_cache',{'cache_key':ROOT+':extra','payload':out,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},params={'on_conflict':'cache_key'})
 assert get(ROOT+':extra')==out
 print(json.dumps({'status':'complete','at':out['completed_at'],'wb_writes':0,'telegram_calls':0}))
if __name__=='__main__':run()
