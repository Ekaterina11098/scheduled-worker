"""One exact readonly card-weight check for owner report audit; no marketplace writes."""
import os,time,requests
from china_cloud_cost_control import Cache,WB,validate_identity,stamp
KEY='china_agent:owner_report_audit:2026-12-02:v1:card143'
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'
 c=Cache()
 if c.get(KEY):return
 validate_identity(c,WB())
 r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':os.environ['WB_TOKEN_3']},json={'settings':{'cursor':{'limit':100},'filter':{'textSearch':'1473245494','withPhoto':-1}}},timeout=(10,55))
 assert r.ok,'Content read HTTP '+str(r.status_code)
 rows=[{k:x.get(k)for k in ('nmID','vendorCode','dimensions')}for x in r.json().get('cards',[])if x.get('nmID')==1473245494]
 assert len(rows)==1
 c.create(KEY,dict(status='verified',rows=rows,observed_at=stamp(),wb_writes=0,telegram_calls=0))
 print('Exact card read saved; WB writes0')
if __name__=='__main__':main()
