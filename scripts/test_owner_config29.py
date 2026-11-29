import unittest
from ooo_wb_config_cache import confirmed_status_overlay,resolve,ROOT
class DB:
 def __init__(self,rows):self.rows=rows
 def get(self,key):return self.rows.get(key)
 def once(self,key,value):self.rows[key]=value
 def update(self,key,value):self.rows[key]=value
class Overlay(unittest.TestCase):
 def state(self):return {'status':'waiting_shared_quota','members':{'1':{'delete':[10]}},'composition_verified_at':'2026-11-29T10:00:00+00:00','funding_verified_at':'2026-11-29T10:00:01+00:00','steps':{'resume_1':{'status':'accepted','submitted_at':'2026-11-29T10:00:02+00:00','accepted_at':'2026-11-29T10:00:04+00:00'}},'composition_after':{'1':{'id':1,'currency':'KGS','status':11,'settings':{'name':'Target'},'nm_settings':[{'nm_id':11}],'timestamps':{'updated':'2026-11-29T10:00:00+00:00'}}}}
 def test_only_independently_verified_members_and_matching_start_marker(self):
  state=self.state();meta={'status':9,'changeTime':'2026-11-29T10:00:03+00:00'}
  import datetime
  now=datetime.datetime.fromisoformat('2026-11-29T10:00:05+00:00').timestamp()
  out=confirmed_status_overlay(state,1,meta,now);self.assertEqual(out['configuration']['status'],9);self.assertEqual(out['configuration']['nm_settings'],[{'nm_id':11}]);self.assertEqual(state['composition_after']['1']['status'],11)
  self.assertIsNone(confirmed_status_overlay(state,1,dict(meta,changeTime='2026-11-29T10:01:00+00:00'),now+60))
  state['status']='attention';self.assertIsNone(confirmed_status_overlay(state,1,meta,now))
  state['status']='waiting_shared_quota';state.pop('composition_verified_at');self.assertIsNone(confirmed_status_overlay(state,1,meta,now))
 def test_pending_owner_readback_prevents_duplicate_request(self):
  state=self.state();state.pop('composition_verified_at');key='ooo_agent:owner_apply:example:execution';db=DB({ROOT+'pending_owner_execution':{'execution_key':key,'until':1000},key:state})
  with self.assertRaisesRegex(RuntimeError,'no competing'):resolve(db,[1],{'1':{'status':11}},lambda ids:self.fail('No duplicate WB request'),now=500)
if __name__=='__main__':unittest.main()

