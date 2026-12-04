"""Read exact CPM minimum for one confirmed member, without creating any campaign."""
import os,json,requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
def main():
 c=Cache();key='china_agent:owner_cpm_candidates:2026-12-04:v1:exact_member_quote'
 if c.get(key):return
 validate_identity(c,WB());h={'Authorization':os.environ['WB_TOKEN_3']}
 r=requests.get('https://advert-api.wildberries.ru/api/advert/v2/adverts',params={'ids':'41298169'},headers=h,timeout=45);assert r.ok;cp=r.json()['adverts'][0];assert cp['id']==41298169
 nm=next(n['nm_id']for n in cp['nm_settings']if n['nm_id']==1473243894)
 body=dict(advert_id=41298169,nm_ids=[nm],payment_type='cpm',placement_types=['search','recommendation'])
 r=requests.post('https://advert-api.wildberries.ru/api/advert/v1/bids/min',json=body,headers=h,timeout=45)
 data=r.json()if r.content else None
 e=dict(status='complete'if r.ok else'unavailable',http_status=r.status_code,request=body,response=data,observed_at=stamp(),wb_writes=0,telegram_calls=0,quote_not_campaign_creation=True)
 assert c.create(key,e);assert c.get(key)==e;print(json.dumps(e))
if __name__=='__main__':main()