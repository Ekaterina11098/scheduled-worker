"""Read-only WB package weights recovery; incomplete cards explicitly retained."""
import os,time,json,requests
from china_cloud_cost_control import Cache,stamp
ROOT='china_agent:owner_paused3_review:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':cards'):return
 src=c.get(ROOT+':collection');wanted={g['nmID']for g in src['data']['prices']['data']}
 cards=[];cursor={'limit':100}
 for i in range(12):
  r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',json={'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}},headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55)
  assert r.ok,'ContentHTTP'+str(r.status_code)
  p=r.json();cards.extend([x for x in p['cards']if x['nmID']in wanted])
  if p['cursor']['total']<100:break
  cursor={'limit':100,'updatedAt':p['cursor']['updatedAt'],'nmID':p['cursor']['nmID']};time.sleep(1)
 out=dict(observed_at=stamp(),rows=[{k:x.get(k)for k in('nmID','vendorCode','dimensions','characteristics','title')}for x in cards],missing=sorted(wanted-{x['nmID']for x in cards}),wb_writes=0,telegram_calls=0)
 c.create(ROOT+':cards',out);print(json.dumps(dict(found=len(cards),missing=out['missing'])))
if __name__=='__main__':main()
