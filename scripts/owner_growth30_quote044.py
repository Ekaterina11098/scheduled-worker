import os,json
from datetime import datetime,timezone
import requests
s=requests.Session();wb=os.environ['WB_TOKEN_3'];sb=os.environ['SUPABASE_URL'].rstrip('/');key=os.environ['SUPABASE_SECRET_KEY']
assert sb=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
h={'Authorization':wb}
r=s.post('https://advert-api.wildberries.ru/api/advert/v1/bids/min',headers=h,json={'advert_id':41298169,'nm_ids':[1473243894],'payment_type':'cpc','placement_types':['search']},timeout=45)
assert r.ok,r.status_code
v=dict(observed_at=datetime.now(timezone.utc).isoformat(),campaign_id=41298169,nm_id=1473243894,quote=r.json(),wb_writes=0,telegram_calls=0)
r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers={'apikey':key,**({} if (key).startswith("sb_secret_") else {"Authorization": "Bearer " + (key)}),'Prefer':'resolution=ignore-duplicates,return=representation'},json={'cache_key':'china_agent:owner_growth_review30:r5:quote044','payload':v,'expires_at':'2026-12-30T00:00:00Z'},timeout=45)
assert r.ok,r.status_code
print(json.dumps({'status':'saved','wb_writes':0,'telegram_calls':0}))
