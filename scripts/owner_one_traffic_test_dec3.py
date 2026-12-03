"""One explicitly approved owner traffic test; reuse the guarded executor."""
import hashlib
from pathlib import Path
import owner_four_bids_dec3 as executor
ROOT='china_agent:owner_63_traffic_test:2026-12-03:v1'
def main():
 raw=Path(executor.__file__).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=="7dba519bf3c13d4198912916ebf46fad86a35715",'Executor source differs from reviewed version'
 c=executor.Cache();a=c.get(ROOT+':approval')
 assert a and a['status']=='approved' and a['owner_id']==5122667182 and a['source_channel']=='codex'
 assert a['execution_authorized'] is True and a['manual_test_approved'] is True
 assert a['funding']==[] and a['telegram_edits']==[] and a['telegram_sends'] is False
 assert a['price_changes'] is False and a['stock_changes'] is False
 assert len(a['items'])==len(a['nm_ids'])==len(a['campaign_ids'])==1
 i=a['items'][0]
 assert i['kind']=='bid' and i['placement']=='recommendations' and i['role']=='msk'
 assert i['target_minor']==i['old_minor']+1 and i['old_minor']>0
 assert a['nm_ids']==[i['nm_id']] and a['campaign_ids']==[i['campaign_id']]
 executor.ROOT=ROOT
 executor.main()
if __name__=='__main__':main()
