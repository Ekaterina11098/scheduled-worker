"""Read exact CPM minimum for one confirmed member, without creating any campaign."""
import os,json,time,requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
def main():
 c=Cache();key='china_agent:owner_cpm_candidates:2026-12-04:v1:shortlist_quotes'
 if c.get(key):return
 validate_identity(c,WB());h={'Authorization':os.environ['WB_TOKEN_3']}
 groups={40933588:[1473243911,1473243891,1473243901,1473243918,1473243919,1473243826,1473244345,1473243912,1473244342,1473244337,1473244340,1473243825],41298169:[1473244358,1473243894,1473243913]}
 e=dict(status='complete',quotes=[],wb_writes=0,telegram_calls=0,quote_not_campaign_creation=True)
 for cid,nms in groups.items():
  r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':str(cid)},headers=h,timeout=45);assert r.ok;cp=r.json()['adverts'][0];assert cp['id']==cid and set(nms)<={n['nm_id']for n in cp['nm_settings']}
  body=dict(advert_id=cid,nm_ids=nms,payment_type='cpm',placement_types=['search','recommendation'])
  time.sleep(13);r=requests.post('https://advert-api.wildberries.ru/api/advert/v1/bids/min',json=body,headers=h,timeout=45)
  data=r.json()if r.content else None;e['quotes'].append(dict(http_status=r.status_code,request=body,response=data))
  if not r.ok:e['status']='partial'
 e['observed_at']=stamp()
 assert c.create(key,e);assert c.get(key)==e;print(json.dumps(e))
if __name__=='__main__':main()