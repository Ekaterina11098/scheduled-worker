import ast,copy,unittest
from pathlib import Path
from urllib.parse import urlparse
source=ast.parse(Path(__file__).with_name('owner_exclude603_228_29.py').read_text(encoding='utf-8'))
nodes=[n for n in source.body if isinstance(n,ast.FunctionDef)and n.name in('permitted','norm')or isinstance(n,ast.Assign)and all(isinstance(t,ast.Name)and t.id in('CID','NM','ROOT','BODY')for t in n.targets)]
scope={'copy':copy,'urlparse':urlparse};exec(compile(ast.Module(body=nodes,type_ignores=[]),'actual_scope','exec'),scope)
permitted=scope['permitted'];BODY=scope['BODY'];norm=scope['norm']
class Scope(unittest.TestCase):
 def test_exact_only(self):self.assertTrue(permitted('PATCH','https://advert-api.wildberries.ru/adv/v0/auction/nms',BODY))
 def test_wrong_campaign_denied(self):
  v=copy.deepcopy(BODY);v['nms'][0]['advert_id']=40933588
  self.assertFalse(permitted('PATCH','https://advert-api.wildberries.ru/adv/v0/auction/nms',v))
 def test_extra_sku_denied(self):
  v=copy.deepcopy(BODY);v['nms'][0]['nms']['delete'].append(1473243092)
  self.assertFalse(permitted('PATCH','https://advert-api.wildberries.ru/adv/v0/auction/nms',v))
 def test_addition_denied(self):
  v=copy.deepcopy(BODY);v['nms'][0]['nms']['add']=[1473243092]
  self.assertFalse(permitted('PATCH','https://advert-api.wildberries.ru/adv/v0/auction/nms',v))
 def test_bids_funding_prices_telegram_ms_denied(self):
  for url in ('https://advert-api.wildberries.ru/api/advert/v1/bids','https://advert-api.wildberries.ru/adv/v1/budget/deposit','https://discounts-prices-api.wildberries.ru/api/v2/upload/task','https://api.telegram.org/bot/sendMessage','https://api.moysklad.ru/api/remap/1.2/entity/demand'):
   self.assertFalse(permitted('POST',url,{}))
 def test_norm_preserves_all_other_bids_and_settings(self):
  a={'id':42068228,'settings':{'x':1},'nm_settings':[{'nm_id':2,'bids':28},{'nm_id':1,'bids':30}],'timestamps':{'updated':'old','started':'fixed'}}
  b=copy.deepcopy(a);b['nm_settings'].reverse();b['timestamps']['updated']='new';self.assertEqual(norm(a),norm(b))
  b['nm_settings'][0]['bids']=29;self.assertNotEqual(norm(a),norm(b))
if __name__=='__main__':unittest.main()

