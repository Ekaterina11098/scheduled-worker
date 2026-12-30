"""Owner-requested bounded read AFTER verified archive completion. No business writes."""
import os,json,datetime,time
from urllib.parse import urlparse
import requests

CABINET='token_3';CID=42068228;DAY='2026-11-29'
def main():
 sb=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY']
 assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 session=requests.Session();headers={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})}
 r=session.post(sb+'/rest/v1/rpc/cny_archive29',headers=headers,json={'op':'status','args':{}},timeout=30);r.raise_for_status()
 if r.json().get('status')!='complete':raise RuntimeError('Archive is not complete; do not start WB reads')
 wb=requests.Session();wb.headers['Authorization']=os.environ['WB_TOKEN_3']
 def read(path,params):
  assert path in ('/api/advert/v2/adverts','/adv/v3/fullstats')
  for attempt in range(3):
   response=wb.get('https://advert-api.wildberries.ru'+path,params=params,timeout=45)
   if response.status_code in(429,500,502,503,504)and attempt<2:time.sleep(10);continue
   if not response.ok:raise RuntimeError('WB read HTTP '+str(response.status_code))
   return response.json()
 state=read('/api/advert/v2/adverts',{'ids':str(CID)})
 stats=read('/adv/v3/fullstats',{'ids':str(CID),'beginDate':'2026-11-26','endDate':DAY})
 if not isinstance(state,dict)or len(state.get('adverts',[]))!=1 or state['adverts'][0]['id']!=CID:raise ValueError('Campaign identity')
 if state['adverts'][0].get('currency')!='CNY':raise ValueError('Campaign currency/cabinet mismatch')
 if not isinstance(stats,list)or any(x.get('advertId')!=CID for x in stats):raise ValueError('Statistics scope')
 at=datetime.datetime.now(datetime.timezone.utc).isoformat()
 result={'status':'complete','campaign_id':CID,'cabinet':CABINET,'observed_at':at,'period_from':'2026-11-26','period_to':DAY,'campaign':state['adverts'][0],'stats':stats,'wb_writes':0,'ms_writes':0,'telegram_calls':0}
 key='china_agent:rk42068228:after_archive29:v1:read'
 body={'cache_key':key,'payload':result,'updated_at':at,'expires_at':'2036-11-29T00:00:00Z'}
 r=session.post(sb+'/rest/v1/telegram_api_cache',headers={**headers,'Prefer':'resolution=merge-duplicates,return=minimal'},params={'on_conflict':'cache_key'},json=body,timeout=45)
 if not r.ok:raise RuntimeError('Read receipt storage failed')
 print(json.dumps({'status':'complete','campaign_id':CID,'observed_at':at,'wb_writes':0,'ms_writes':0,'telegram_calls':0}))
if __name__=='__main__':main()

