import os,unittest
from datetime import datetime
from unittest.mock import patch
import stock_supervision as s
import stock_supervised_entry as e
class ScopeBinding(unittest.TestCase):
 now=datetime.fromisoformat('2026-12-12T17:31:00+00:00')
 def due(self,slot):return s.latest_due(self.now,slot=slot)
 def test_morning_after20_is_morning_not_evening(self):
  self.assertEqual(self.due('0700')['scope'],'technical:stock-daily:2026-12-12:0700')
 def test_evening_is_evening(self):self.assertEqual(self.due('1630')['scope'],'technical:stock-daily:2026-12-12')
 def test_unopened_evening_does_not_run_morning(self):
  self.assertIsNone(s.latest_due(datetime.fromisoformat('2026-12-12T10:00:00+00:00'),slot='1630'))
 def test_unopened_morning_is_silent(self):
  self.assertIsNone(s.latest_due(datetime.fromisoformat('2026-12-12T00:00:00+00:00'),slot='0700'))
 def test_overnight_evening_keeps_yesterday(self):
  self.assertEqual(s.latest_due(datetime.fromisoformat('2026-12-13T00:00:00+00:00'),slot='1630')['scope'],'technical:stock-daily:2026-12-12')
 def invoke(self,slot,cache,result):
  due=self.due(slot)
  with patch.dict(os.environ,{'STOCK_RUN_SLOT':slot}),patch.object(e,'latest_due',return_value=due),patch.object(e,'load_cache',return_value=cache),patch.object(e,'resolve_destination'),patch.object(e,'notify',return_value={'state':'confirmed'}),patch.object(e,'remember') as remember,patch.object(e.runpy,'run_path',return_value={'main':lambda:result}) as run:
   output=e.main('/tmp/offline.py')
   return output,remember.call_args,run.call_count
 def test_actual_morning_done_cannot_complete_evening_cache(self):
  out,call,count=self.invoke('0700',{},dict(status='done'))
  self.assertEqual(call.args[0],'technical:stock-daily:2026-12-12:0700')
  self.assertEqual(call.args[1]['slot'],'0700');self.assertEqual(call.args[1]['binding_version'],2)
 def test_old_poisoned_done_cache_does_not_skip_unfinished_evening(self):
  old=dict(scope=self.due('1630')['scope'],execution_complete=True,delivery_done=True)
  out,call,count=self.invoke('1630',dict(last_result=old),dict(status='waiting',execution_complete=False,delivery_done=False))
  self.assertEqual(count,1);self.assertEqual(out['status'],'waiting')
  self.assertFalse(call.args[1]['execution_complete'])
 def test_valid_same_slot_completion_stays_quiet_without_target(self):
  old=dict(scope=self.due('1630')['scope'],slot='1630',binding_version=2,execution_complete=True,delivery_done=True)
  out,call,count=self.invoke('1630',dict(last_result=old),{})
  self.assertEqual(count,0);self.assertEqual(out['status'],'done');self.assertIsNone(call)
 def test_wrong_slot_cache_never_skips_evening(self):
  old=dict(scope=self.due('1630')['scope'],slot='0700',binding_version=2,execution_complete=True,delivery_done=True)
  self.assertEqual(self.invoke('1630',dict(last_result=old),dict(status='waiting'))[2],1)
 def test_execution_without_delivery_not_done(self):
  old=dict(scope=self.due('1630')['scope'],slot='1630',binding_version=2,execution_complete=True,delivery_done=False)
  self.assertEqual(self.invoke('1630',dict(last_result=old),dict(status='waiting',execution_complete=True))[2],1)
