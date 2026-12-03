"""Apply one private explicitly approved recommendation addition package."""
import hashlib,os
from pathlib import Path
import owner_bag_batch_add as executor
ROOT='china_agent:owner_six_recommendation_add:2026-12-03:v1'
def main():
 raw=Path(executor.__file__).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='36f386d7ffcf1ea1caf42c420bf313f6e93ade75','Executor differs from reviewed source'
 a=executor.Cache().get(ROOT+':approval')
 assert a and a['status']=='approved' and a['source_channel']=='codex' and a['owner_id']==5122667182
 assert a['execution_authorized'] is True and a['manual_test_approved'] is True
 assert a['scope']=='add_only_recommendation_cpc'
 assert a['no_funding'] and a['no_telegram'] and a['no_price_or_stock_writes']
 items=a['items']
 assert len(items)==6 and len({i['nm_id']for i in items})==6
 assert all(i['kind']=='add' and i['role']=='msk' and i['placement']=='recommendations' and len(i['campaign_preferences'])==1 for i in items)
 assert sorted(i['target_minor']for i in items)==[11,11,28,28,28,28]
 assert sorted(set(i['campaign_preferences'][0]for i in items))==sorted(a['candidate_campaign_ids'])
 os.environ['OWNER_REQUEST_ROOT']=ROOT
 executor.main()
if __name__=='__main__':main()
