"""Read only current WB warehouse stock for exact owner report catalogue."""
import os,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
KEY='china_agent:owner_report_audit:2026-12-02:final:v1:fbo'
def main():
 c=Cache()
 if c.get(KEY):return
 validate_identity(c,WB())
 source=c.get('china_agent:owner_report_audit:2026-12-02:final:v1:collection')
 ids=sorted({x['nmID']for x in source['data']['prices']['rows']})
 assert 100<len(ids)<1000
 r=requests.post('https://seller-analytics-api.wildberries.ru/api/analytics/v1/stocks-report/wb-warehouses',headers={'Authorization':os.environ['WB_TOKEN_3']},json=dict(nmIds=ids,limit=250000,offset=0),timeout=(10,55))
 value=dict(status='verified_read'if r.status_code in(200,204)else'access_unavailable',http_status=r.status_code,requested_nm_ids=ids,observed_at=stamp(),wb_writes=0,telegram_calls=0)
 if r.status_code==200:
  rows=r.json()['data']['items'];assert len(rows)<250000
  assert all(x['nmId']in ids for x in rows)
  value['rows']=rows
 elif r.status_code==204:value['rows']=[]
 c.create(KEY,value)
 print('WB inventory verification recorded',r.status_code,'writes0')
if __name__=='__main__':main()
