"""Current China budgets and composition only, no marketplace writes or messages."""
import json
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
ROOT='china_agent:urgent_budgets:2026-12-10:read1'
def main():
 c=Cache()
 if c.get(ROOT):return
 w=WB();validate_identity(c,w)
 listing=w.req('/adv/v1/promotion/count')
 ids=sorted({x['advertId']for g in listing.get('adverts',[])if g['status']in(9,11)for x in g['advert_list']})
 out=dict(status='reading',observed_at=stamp(),wb_writes=0,telegram_calls=0)
 c.put(ROOT,out)
 out['campaigns']=w.campaigns(ids)
 out['budgets']=w.req('/api/advert/v2/budget','POST',dict(advertIds=ids))
 out.update(status='complete',completed_at=stamp());c.put(ROOT,out)
 print(json.dumps(dict(status='complete',campaigns=len(ids),wb_writes=0)))
if __name__=='__main__':main()
