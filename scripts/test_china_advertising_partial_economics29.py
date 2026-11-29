import unittest
from china_midday_rules_review import review
class PartialEconomicsTests(unittest.TestCase):
 def bundle(self):
  return {'economic_review_complete':False,'economic_review_blockers':[{'campaign_id':1,'article':'x','blocker':'missing'}],
   'recommendation_directions':{k:{'rows':[]}for k in ('raise','add','reduce','exclude')},
   'campaigns':[{'id':1,'focus':[{'data_blocker':'missing','action':None}],'budget_action':{'kind':'topup_campaign'}},
                {'id':2,'focus':[{'action':{'kind':'ad_set_bid'}}]}]}
 def source(self):
  return {'day_quality':{'usable':True},'full_growth_review':{'status':'complete','input_key':'fixture'},'period_to':'2026-11-28'}
 def test_ready_other_action_survives_but_unverified_funding_does_not(self):
  out=review(self.bundle(),self.source())
  self.assertIsNone(out['campaigns'][0]['budget_action'])
  self.assertEqual(out['campaigns'][1]['focus'][0]['action']['kind'],'ad_set_bid')
 def test_blocked_sku_action_rejected(self):
  b=self.bundle();b['campaigns'][0]['focus'][0]['action']={'kind':'ad_set_bid'}
  with self.assertRaises(ValueError):review(b,self.source())
 def test_missing_audit_still_rejected(self):
  b=self.bundle();b['economic_review_blockers']=[]
  with self.assertRaises(ValueError):review(b,self.source())
