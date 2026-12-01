"""Narrow449 operational sales fallback; no repeats of orders/ads or failedfinance."""
import os,json,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
KEY='china_agent:owner449_reconcile:2026-12-01:v1:sales_operational'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker' and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache()
 if c.get(KEY):print('Existing result reused');return
 validate_identity(c,WB());r=requests.get('https://statistics-api.wildberries.ru/api/v1/supplier/sales',params=dict(dateFrom='2026-11-23T00:00:00',flag=0),headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=(10,60))
 e=dict(observed_at=stamp(),status_code=r.status_code,wb_writes=0,telegram_calls=0)
 if r.ok:
  rows=r.json();assert isinstance(rows,list)and len(rows)<80000
  e.update(status='complete',scanned=len(rows),rows=[z for z in rows if z.get('nmId')==1473244342])
 else:e.update(status='unavailable',reason='WB operationalsales HTTP '+str(r.status_code))
 assert c.create(KEY,e);print(json.dumps(dict(status=e['status'],rows=len(e.get('rows',[])),wb_writes=0)))
if __name__=='__main__':main()
