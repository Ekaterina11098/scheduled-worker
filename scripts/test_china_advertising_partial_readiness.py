import ast,copy,unittest
from pathlib import Path

def guard(value):
 source=Path(__file__).with_name('china_midday_completed_review.py').read_text(encoding='utf-8')
 fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)and n.name=='validate_recommendation_readiness')
 scope={};exec(compile(ast.Module(body=[fn],type_ignores=[]),'readiness','exec'),scope)
 return scope['validate_recommendation_readiness'](copy.deepcopy(value))

class PartialReadiness(unittest.TestCase):
 def sample(self):
  return dict(economic_review_complete=False,economic_review_blockers=[dict(campaign_id=1,article='A')],campaigns=[dict(id=1,focus=[dict(article='A',action=None)],attention=[])],recommendation_directions={k:dict(status='checked')for k in ('raise','add','reduce','exclude')})
 def test_missing_evidence_blocks_delivery(self):
  with self.assertRaises(ValueError):guard(self.sample())
 def test_unsafe_action_still_blocks_delivery(self):
  p=self.sample();p['campaigns'][0]['focus'][0]['action']={'kind':'ad_exclude_sku'}
  with self.assertRaises(ValueError):guard(p)
 def test_unexplained_incomplete_review_still_blocks(self):
  p=self.sample();p['economic_review_blockers']=[]
  with self.assertRaises(ValueError):guard(p)
 def audited(self):
  p=self.sample();p['economic_review_blockers'][0]['blocker']='missing'
  p['campaigns'][0]['focus'][0]['data_blocker']='missing'
  p['midday_review']=dict(backend='owner_selected_full_checks_no_model',validation_revision='ready_candidates_v2',full_catalogue_checked=True,economics_checked=True,source_ref='verified-input')
  return p
 def test_audited_block_keeps_unknown_and_allows_independent_action(self):
  p=self.audited();p['campaigns'].append(dict(id=2,focus=[dict(article='B',action=dict(kind='ad_set_bid'))]))
  out=guard(p)
  self.assertFalse(out['economic_review_complete'])
  self.assertTrue(out['ready_actions_validated'])
  self.assertEqual(out['campaigns'][1]['focus'][0]['action']['kind'],'ad_set_bid')
 def test_audited_block_cannot_fund_campaign(self):
  p=self.audited();p['campaigns'][0]['budget_action']={'kind':'topup_campaign'}
  with self.assertRaises(ValueError):guard(p)
 def test_direction_cannot_smuggle_blocked_action(self):
  p=self.audited();p['recommendation_directions']['raise']['rows']=[dict(campaign_id=1,article='A',ready=True,action=dict(kind='ad_set_bid'))]
  with self.assertRaises(ValueError):guard(p)
 def test_mismatched_blocker_audit_rejected(self):
  p=self.audited();p['economic_review_blockers'][0]['article']='different'
  with self.assertRaises(ValueError):guard(p)
 def test_complete_review_unchanged(self):
  p=self.sample();p['economic_review_complete']=True
  self.assertEqual(p,guard(p))

if __name__=='__main__':unittest.main()