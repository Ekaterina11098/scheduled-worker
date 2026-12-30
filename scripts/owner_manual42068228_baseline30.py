"""Read only manual campaign42068228 baseline; no WB mutation or TG."""
import os,json
from datetime import datetime,timezone
import requests
ROOT='china_agent:owner_manual42068228:2026-11-30:v1:baseline'
def now():return datetime.now(timezone.utc).isoformat()
def main():
 assert os.environ['GITHUB_REPOSITORY']=='Ekaterina11098/scheduled-worker' and os.environ['GITHUB_REF']=='refs/heads/main'
 base=os.environ['SUPABASE_URL'].rstrip('/');assert base=='https://abxgjoqlddhtcmjcjwxw.supabase.co'
 sec=os.environ['SUPABASE_SECRET_KEY'];token=os.environ['WB_TOKEN_3'];session=requests.Session();h={'apikey':sec,**({} if (sec).startswith("sb_secret_") else {"Authorization": "Bearer " + (sec)})}
 r=session.get(base+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.china_agent:owner_screen_full:2026-11-30:v1','select':'payload'},timeout=(10,60));r.raise_for_status();source=r.json()[0]['payload']
 before=next(c for c in source['campaigns'] if c['id']==42068228);bids={n['nm_id']:n['bids_kopecks']['search'] for n in before['nm_settings']}
 def wb(path,params):
  assert path in ['/api/advert/v2/adverts','/adv/v3/fullstats']
  r=session.get('https://advert-api.wildberries.ru'+path,headers={'Authorization':token,'Cache-Control':'no-cache'},params=params,timeout=(10,55));r.raise_for_status();return r.json()
 cs=wb('/api/advert/v2/adverts',{'ids':'42068228'})['adverts'];assert len(cs)==1 and cs[0]['id']==42068228 and cs[0]['currency']=='CNY'
 stats=wb('/adv/v3/fullstats',{'ids':'42068228','beginDate':'2026-11-30','endDate':'2026-11-30'})
 c=cs[0];changes=[{'nm_id':n['nm_id'],'old_minor':bids.get(n['nm_id']),'new_minor':n['bids_kopecks']['search']} for n in c['nm_settings'] if bids.get(n['nm_id']) is not None and bids[n['nm_id']]!=n['bids_kopecks']['search']]
 out={'status':'complete','observed_at':now(),'source_channel':'owner_manual_change_verified_by_read','actual_change_times_unknown':True,'before_source_key':'china_agent:owner_screen_full:2026-11-30:v1','before_observed_at':source['completed_at'],'before':before,'after':c,'changes':changes,'stats':stats,'wb_writes':0,'telegram_calls':0}
 hh=dict(h,Prefer='resolution=ignore-duplicates,return=representation')
 r=session.post(base+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=hh,json={'cache_key':ROOT,'payload':out,'updated_at':now(),'expires_at':'2027-11-30T00:00:00Z'},timeout=(10,60));r.raise_for_status()
 print(json.dumps({'status':'complete','observed_at':out['observed_at'],'changes':changes,'wb_writes':0,'telegram_calls':0}))
if __name__=='__main__':main()
