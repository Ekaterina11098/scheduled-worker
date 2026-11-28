import copy,datetime,json,unittest
from pathlib import Path
from ooo_composition_review import observe,funding_assessment
from ooo_daily_review import clearly_negative_economics,saleable_stock
P=Path(__file__).parent
def cfg(ids):return {'currency':'KGS','bid_type':'manual','settings':{'placements':{'search':False,'recommendations':True}},'nm_settings':[{'nm_id':n,'bids_kopecks':{'recommendations':325}}for n in ids]}
class Revision(unittest.TestCase):
 def test_serving_stock_in_either_channel_does_not_require_procurement_inventory(self):
  self.assertTrue(saleable_stock({'free_msk':0,'stock_wb':{'wb':2,'mp':0}}))
  self.assertTrue(saleable_stock({'free_msk':9,'stock_wb':{'wb':0,'mp':9}}))
  self.assertFalse(saleable_stock({'free_msk':9,'stock_wb':{'wb':0,'mp':0}}))
  self.assertFalse(saleable_stock({'free_msk':9,'stock_wb':{}}))
 def test_adding_one_sku_does_not_reset_existing_skus_or_campaign(self):
  old=observe(None,cfg([1,2]),'2026-11-25T12:00:00+00:00');new=observe(old,cfg([1,2,3]),'2026-11-27T10:29:00+00:00')
  self.assertEqual(new['change_kind'],'addition_only');self.assertIsNone(new['evaluation_reset_at'])
  self.assertEqual(new['member_changed_at']['1'],old['member_changed_at']['1']);self.assertEqual(new['member_changed_at']['3'],'2026-11-27T10:29:00+00:00')
 def test_removal_resets_native_campaign_period(self):
  old=observe(None,cfg([1,2]),'2026-11-25T12:00:00+00:00');new=observe(old,cfg([1]),'2026-11-27T10:29:00+00:00')
  self.assertEqual(new['evaluation_reset_at'],'2026-11-27T10:29:00+00:00');self.assertEqual(new['member_changed_at']['1'],old['member_changed_at']['1'])
 def test_bid_change_resets_only_changed_sku_clock(self):
  old=observe(None,cfg([1,2]),'2026-11-25T12:00:00+00:00');c=cfg([1,2]);c['nm_settings'][0]['bids_kopecks']['recommendations']=360
  new=observe(old,c,'2026-11-27T10:29:00+00:00');self.assertEqual(new['member_changed_at']['1'],'2026-11-27T10:29:00+00:00');self.assertEqual(new['member_changed_at']['2'],old['member_changed_at']['2'])
 def test_stale_small_unknown_or_only_conservative_loss_not_exclusion(self):
  row={'cohort_observed_at':'2026-11-28T12:00:00+00:00','cohort':{'closed':24},'model_upper_before_ads_rub':-100}
  self.assertTrue(clearly_negative_economics(row,'2026-11-28'))
  for update in ({'cohort_observed_at':'2026-11-06'},{'cohort':{'closed':2}},{'model_upper_before_ads_rub':None},{'model_upper_before_ads_rub':100}):self.assertFalse(clearly_negative_economics(dict(row,**update),'2026-11-28'))
 def test_cny_inventory_cannot_be_implicitly_called_rub_cost(self):
  code=json.loads((P/'ooo_report_templates.json').read_text(encoding='utf-8'))['analyzer']
  self.assertIn("account_currency=='RUB'",code);self.assertIn('reference_valid',code);self.assertIn('model_upper_before_ads_rub',code)
 def test_independent_recovery_and_no_new_report_consumer(self):
  path=P/'ooo-daily-reports.yml'
  if not path.exists():path=P.parent/'.github/workflows/ooo-daily-reports.yml'
  w=path.read_text(encoding='utf-8');self.assertIn('workflow_run:',w);self.assertIn('ooo-daily-reports-single-consumer',w)
if __name__=='__main__':unittest.main()
