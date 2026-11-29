import unittest
from china_advertising_v2 import read_execution_history,compact_execution_records,history
class IO:
 def __init__(self,rows):self.rows=rows;self.calls=[]
 def db(self,path,method,body):
  assert path=='rpc/china_advertising_execution_history_v1'and method=='POST'
  self.calls.append(body.copy());return self.rows[body['p_offset']:body['p_offset']+body['p_limit']]
class ExecutionProjection29Tests(unittest.TestCase):
 def test_complete_history_beyond_old_page_size_and_exact_order(self):
  rows=[dict(cache_key='china_agent:x:'+str(i),payload=dict(status='verified',after=dict(id=i)))for i in range(137)]
  io=IO(rows);self.assertEqual(read_execution_history(io,'2026-11-15',page_size=25),rows)
  self.assertEqual([x['p_offset']for x in io.calls],[0,25,50,75,100,125])
 def test_date_and_scope_are_passed_without_mutating_receipts(self):
  rows=[dict(cache_key='china_agent:owner:execution',payload=dict(status='verified',before={'id':1},after={'id':1},groups=[{'status':'verified','before':{'id':2},'after':{'id':2}}]))]
  io=IO(rows);out=compact_execution_records(read_execution_history(io,'2026-11-15'))
  self.assertEqual(io.calls[0]['p_since'],'2026-11-15');self.assertEqual(out,rows)
 def test_incomplete_bound_is_error_not_truncated_success(self):
  io=IO([dict(cache_key=str(i),payload={})for i in range(50)])
  with self.assertRaisesRegex(ValueError,'exceeds'):read_execution_history(io,'2026-11-15',page_size=25,max_pages=2)
 def test_timeout_shrinks_same_offset_without_losing_rows(self):
  rows=[dict(cache_key=str(i),payload={})for i in range(9)]
  class ShrinkingIO(IO):
   def db(self,path,method,body):
    if body['p_limit']>2:raise RuntimeError('State HTTP 500')
    return super().db(path,method,body)
  io=ShrinkingIO(rows);self.assertEqual(read_execution_history(io,'2026-11-15'),rows)
  self.assertEqual([c['p_offset']for c in io.calls],[0,2,4,6,8])
 def test_price_card_compaction_preserves_detected_price_change(self):
  before={'nmID':42,'vendorCode':'42-test','currencyIsoCode4217':'CNY','sizes':[{'sizeID':1,'price':100,'discountedPrice':50}],'photos':['large-unused-content']}
  after=dict(before,sizes=[{'sizeID':1,'price':98,'discountedPrice':49}])
  raw=[{'status':'verified','verified_at':'2026-11-28T12:00:00+00:00','before':before,'after':after}]
  slim=compact_execution_records(raw)
  self.assertNotIn('photos',slim[0]['before'])
  self.assertEqual(history(raw),history(slim))
  self.assertTrue(history(slim))
 def test_malformed_page_rejected(self):
  io=IO([{'payload':{}}])
  with self.assertRaisesRegex(ValueError,'malformed'):read_execution_history(io,'2026-11-15')
if __name__=='__main__':unittest.main()
