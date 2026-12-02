"""Owner requested current risk and pause analysis. Reads only, no WB/TG writes."""
import os,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
KEY='china_agent:owner_report_audit:2026-12-02:final:v1:current_day'
def main():
 c=Cache()
 if c.get(KEY):return
 validate_identity(c,WB())
 source=c.get('china_agent:owner_report_audit:2026-12-02:final:v1:collection')
 assert source and source['data']['campaigns']['adverts']
 ids=sorted({x['id']for x in source['data']['campaigns']['adverts']})
 r=requests.get('https://advert-api.wildberries.ru/adv/v3/fullstats',headers={'Authorization':os.environ['WB_TOKEN_3']},params=dict(ids=','.join(map(str,ids)),beginDate='2026-12-02',endDate='2026-12-02'),timeout=(10,55))
 assert r.ok,'Read fullstats HTTP '+str(r.status_code)
 c.create(KEY,dict(status='verified_read',rows=r.json(),requested_ids=ids,day_msk='2026-12-02',observed_at=stamp(),wb_writes=0,telegram_calls=0))
 print('Current-day advertising risk slice saved; no writes')
if __name__=='__main__':main()
