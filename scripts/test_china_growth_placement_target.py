import unittest
from china_advertising_full_growth import proposed_actions
class PlacementSelectionTests(unittest.TestCase):
 def source(self):
  def cp(cid,zone):
   return dict(id=cid,status=9,bid_type='manual',currency='CNY',settings=dict(payment_type='cpc',placements={zone:True}),timestamps={'started':'2026-11-28T10:00:00+00:00'},nm_settings=[dict(nm_id=101,subject=dict(id=50),bids_kopecks={zone:10})])
  cps=[cp(1,'recommendations'),cp(2,'search')]
  def raw(cid,spend,orders):
   n=dict(nmId=101,sum=spend,sum_price=orders*100,orders=orders,clicks=100,views=1000)
   return dict(advertId=cid,days=[dict(date='2026-11-29',sum=spend,apps=[dict(nms=[n])])])
  e=dict(stock_free=100,published_stock=100,sample_size=100,buyout=.5,seller_price_cny=100,expected_margin_before_ads_cny=50,fx_rub_per_cny=12,logistics_cny=10,commission_pct=20,own_cogs_rub=240,price_observed_at='2026-11-30T06:00:00Z')
  v=dict(campaigns=cps,economics=dict(rows={'101':e}),own=dict(observed_at='2026-11-30T06:00:00Z',rows=[dict(nm_id=101,commentsvaluation=5)]),prices=dict(rows=[dict(nm_id=101,article='test')]),budgets=dict(adverts=[dict(advertId=i,total=1000)for i in [1,2]]),config=dict(cpcStep=1,cpcMaxBid=100),minimums={'1':dict(bids=[dict(nm_id=101,bids=[dict(type='recommendation',currency='CNY',value=10)])]),'2':dict(bids=[dict(nm_id=101,bids=[dict(type='search',currency='CNY',value=10)])])},excluded_nm_ids=[],observed_at='2026-11-30T06:00:00Z')
  return dict(period_to='2026-11-29',target_drr_pct=8,executions=[],full_growth_inputs=v,batches={'b':dict(stats=[raw(1,80,10),raw(2,32,8)])})
 def test_cheaper_placement_survives_rejected_high_volume(self):
  rows,_=proposed_actions(self.source())
  self.assertEqual([(r['campaign_id'],r['target_minor'])for r in rows],[(2,11)])
  self.assertEqual(len({r['nm_id']for r in rows}),1)
 def test_no_placement_above_target(self):
  s=self.source();s['target_drr_pct']=3
  self.assertEqual(proposed_actions(s)[0],[])
 def test_missing_minimum_still_blocks(self):
  s=self.source();s['full_growth_inputs']['minimums']={}
  self.assertEqual(proposed_actions(s)[0],[])
if __name__=='__main__':unittest.main()
