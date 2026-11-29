import unittest
from unittest.mock import patch
from china_advertising_economic_review import model_rows

class CurrencyTests(unittest.TestCase):
 def evaluate(self,currency,cost,fx):
  inputs={'products':{'rows':[{'nm_id':1,'total_commission_without_spp_in_sales':20}],'observed_at':'2026-11-29T09:00:00Z','period_from':'2026-11-15','period_to':'2026-11-28'},
   'prices':{'rows':[{'nm_id':1,'article':'test','seller_price':200}],'observed_at':'2026-11-29T09:00:00Z'},
   'stock':{'rows':[{'article':'test','price':cost*100,'stock':10,'reserve':0}],'cost_currency':currency,'observed_at':'2026-11-29T09:00:00Z'},
   'fx':{'rub_per_cny':fx}}
  policy={'commission_pct':20,'tax_pct':5,'payment_reserve_pct':3,'handling_rub':0}
  with patch('china_expected_order_profit.buyout_from_product',return_value={'source':'own','sample_size':30,'probability':.5}):
   return model_rows(inputs,policy,{'rows':{'test':{'delivery_cny':12,'route':'Moscow_FBS'}}})['rows']['1']
 def test_native_cny_not_divided_by_fx(self):
  a=self.evaluate('CNY',70,10)
  self.assertAlmostEqual(a['expected_margin_before_ads_cny'],25)
  self.assertEqual(a['own_cogs_rub'],700)
  self.assertEqual(a['own_cogs_cny'],70)
 def test_rub_and_cny_are_equivalent(self):
  self.assertEqual(self.evaluate('CNY',70,10)['expected_margin_before_ads_cny'],self.evaluate('RUB',700,10)['expected_margin_before_ads_cny'])
 def test_native_cny_profit_invariant_to_fx(self):
  self.assertEqual(self.evaluate('CNY',70,10)['expected_margin_before_ads_cny'],self.evaluate('CNY',70,12)['expected_margin_before_ads_cny'])
