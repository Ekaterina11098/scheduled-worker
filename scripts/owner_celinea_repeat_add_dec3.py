"""Apply an explicitly approved private repeat test with full guarded readback."""
import hashlib,os
from pathlib import Path
import owner_bag_batch_add as executor
ROOT='china_agent:owner_celinea_repeat_add:2026-12-03:v1'
def main():
 raw=Path(executor.__file__).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='36f386d7ffcf1ea1caf42c420bf313f6e93ade75','Executor differs from reviewed source'
 a=executor.Cache().get(ROOT+':approval')
 assert a and a['status']=='approved' and a['source_channel']=='codex' and a['owner_id']==5122667182
 assert a['execution_authorized'] is True and a['manual_test_approved'] is True
 assert a['scope']=='add_only_recommendation_cpc'
 assert a['no_funding'] and a['no_telegram'] and a['no_price_or_stock_writes']
 items=a['items']
 assert len(items)==2 and len({i['nm_id']for i in items})==2
 assert all(i['kind']=='add' and i['role']=='msk' and i['placement']=='recommendations' and i['subject_id']==50 and i['target_minor']==28 and len(i['campaign_preferences'])==1 for i in items)
 assert len(a['candidate_campaign_ids'])==1 and all(i['campaign_preferences']==a['candidate_campaign_ids']for i in items)
 os.environ['OWNER_REQUEST_ROOT']=ROOT
 executor.main()
if __name__=='__main__':main()
