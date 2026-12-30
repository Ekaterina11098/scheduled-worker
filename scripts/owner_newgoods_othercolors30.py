"""Read established prices and matching family cards only; never changes WB."""
import os,json,re,requests
from datetime import datetime,timezone
ROOT='china_agent:owner_newgoods_othercolors30:v1'
FAMILY=re.compile(r'Samanta|Samantha|Pamela|Leonie',re.I)
def run():
 s=requests.Session();token=os.environ['WB_TOKEN_3'];base=os.environ['SUPABASE_URL'].rstrip('/');key=os.environ['SUPABASE_SECRET_KEY'];sh={'apikey':key,**({} if (key).startswith("sb_secret_") else {"Authorization": "Bearer " + (key)})}
 assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 r=s.get('https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter',headers={'Authorization':token,'Cache-Control':'no-cache'},params={'limit':1000,'offset':0},timeout=55);r.raise_for_status();goods=r.json()['data']['listGoods'];assert len(goods)<1000
 selected=[g for g in goods if FAMILY.search(g.get('vendorCode',''))]
 out=dict(status='reading',prices=selected,cards=[],wb_writes=0,telegram_calls=0)
 cursor={'limit':100};seen=set()
 for _ in range(12):
  r=s.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':token},json={'settings':{'sort':{'ascending':False},'cursor':cursor,'filter':{'withPhoto':-1}}},timeout=55);r.raise_for_status();j=r.json();assert not j.get('error')
  for c in j.get('cards',[]):
   if FAMILY.search(c.get('vendorCode','')):out['cards'].append({k:c.get(k)for k in ['nmID','vendorCode','title','description','dimensions','characteristics','photos','subjectID']})
  cur=j.get('cursor')or{}
  if cur.get('total',len(j.get('cards',[])))<100:break
  sig=(cur.get('updatedAt'),cur.get('nmID'));assert all(sig)and sig not in seen;seen.add(sig);cursor=dict(limit=100,updatedAt=sig[0],nmID=sig[1])
 else:raise ValueError('Catalogue not complete')
 out.update(status='complete',observed_at=datetime.now(timezone.utc).isoformat())
 r=s.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(sh,Prefer='resolution=ignore-duplicates,return=representation'),json={'cache_key':ROOT,'payload':out,'expires_at':'2036-11-30T00:00:00Z'},timeout=55);r.raise_for_status()
 print(json.dumps(dict(status='saved',prices=len(selected),cards=len(out['cards']),wb_writes=0)))
if __name__=='__main__':run()
