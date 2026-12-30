"""Bounded read-only bag material catalogue, no prices/ads/TG changes."""
import os,json,requests
from datetime import datetime,timezone
def run():
 s=requests.Session();h={'Authorization':os.environ['WB_TOKEN_3']};cursor={'limit':100};seen=set();cards=[];count=0
 for _ in range(12):
  r=s.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers=h,json={'settings':{'sort':{'ascending':False},'cursor':cursor,'filter':{'withPhoto':-1}}},timeout=50);r.raise_for_status();j=r.json();assert not j.get('error')
  count+=len(j.get('cards',[]))
  for c in j.get('cards',[]):
   if c.get('subjectID')==50:cards.append({k:c.get(k)for k in ['nmID','imtID','vendorCode','title','description','subjectID','characteristics']})
  cur=j.get('cursor')or{}
  if cur.get('total',len(j.get('cards',[])))<100:break
  sig=(cur.get('updatedAt'),cur.get('nmID'));assert all(sig)and sig not in seen;seen.add(sig);cursor=dict(limit=100,updatedAt=sig[0],nmID=sig[1])
 else:raise ValueError('Catalogue truncated')
 out=dict(status='complete',cabinet='token_3',observed_at=datetime.now(timezone.utc).isoformat(),catalogue_count=count,cards=cards,wb_writes=0,telegram_calls=0)
 sb=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];sh={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)}),'Prefer':'resolution=ignore-duplicates,return=minimal'}
 r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=sh,json={'cache_key':'china_agent:owner_bags_material30:v1','payload':out,'expires_at':'2036-11-30T00:00:00Z'},timeout=60);r.raise_for_status();print('Read bag material catalogue',len(cards))
if __name__=='__main__':run()
