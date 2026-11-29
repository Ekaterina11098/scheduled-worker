import sys,types,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).parent))
class Base:
 def guard(self,*args,**kw):raise RuntimeError('unapproved')
a=types.ModuleType('china_agent');a.__path__=[];sys.modules['china_agent']=a
s=types.ModuleType('china_agent.scheduled_price_worker');s.ScheduledWorker=Base;sys.modules[s.__name__]=s
o=types.ModuleType('china_agent.order_coverage');o.recover=Mock();o.KEY='test';sys.modules[o.__name__]=o
g=types.ModuleType('china_agent.wb_order_gaps');g.supplement=Mock();sys.modules[g.__name__]=g
from china_coverage_worker import CoverageWorker
class Guards(unittest.TestCase):
 def setUp(self):
  self.w=object.__new__(CoverageWorker);self.w.original_http=Mock(return_value='read')
 def test_read_currency_for_stock_valuation(self):
  self.assertEqual(self.w.guard(None,'GET','https://api.moysklad.ru/api/remap/1.2/entity/currency',params={'limit':100}),'read')
  self.w.original_http.assert_called_once()
 def test_currency_writes_forbidden(self):
  for method in ('POST','PUT','PATCH','DELETE'):
   with self.assertRaises(RuntimeError):self.w.guard(None,method,'https://api.moysklad.ru/api/remap/1.2/entity/currency')
  self.w.original_http.assert_not_called()
 def test_other_hosts_and_documents_remain_forbidden(self):
  for url in ('https://other.example/api/remap/1.2/entity/currency','https://api.moysklad.ru/api/remap/1.2/entity/purchaseorder'):
   with self.assertRaises(RuntimeError):self.w.guard(None,'GET',url)
  self.w.original_http.assert_not_called()
if __name__=='__main__':unittest.main()
