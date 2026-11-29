import copy,unittest
from china_advertising_directions import risk_summary
from china_campaign_financial_review import apply
from test_china_advertising_planned_test_review import CampaignWindow
class OwnerAuditTests(unittest.TestCase):
 def test_green_target_drr_is_not_legacy_five_percent_risk(self):
  c={'id':1,'status':9,'drr':6.35,'period':{'spend':50,'orders':8},'focus':[]}
  self.assertEqual(risk_summary(c,{'target_drr_pct':8}),['Без изменений.'])
 def test_order_model_two_finished_orders_cannot_pause_entire_campaign(self):
  b,s,m=CampaignWindow().source()
  c=s['batches']['a']['campaigns']['adverts'][0]
  for e in s['economics']['rows'].values():
   e.update(sample_size=2,buyout_fallback=False,commission_policy_fallback=False,expected_margin_before_ads_cny=-21)
  for d in s['batches']['a']['stats'][0]['days']:
   if d['date']=='2026-11-14':
    d.update(clicks=150,orders=2)
    d['apps'][0]['nms'][0]['orders']=2
  class IO:
   def get(self,k):return {}
  out=apply(IO(),b,s,m)
  self.assertIsNone(out['campaigns'][0].get('financial_action'))
