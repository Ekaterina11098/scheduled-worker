import unittest,sys,types,hashlib,json,copy
from datetime import datetime,timezone,timedelta
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
try:
 from china_loss_control import digest
except ModuleNotFoundError:
 sys.modules['china_loss_control']=types.SimpleNamespace(digest=digest)
import china_owner_cash30_contract as c
class IO:
 def __init__(self):
  self.item={'id':'topup:41332083','kind':'topup_campaign','campaign_id':41332083,'amount_cny':100,'owner_cash30_contract':c.ROOT+':contract:41332083','budget_evidence':{'expected_bids':{'1':{'search':28}},'member_inputs':{},'modeled_after_ads_cny':-72}}
  self.daily_report_plan={'items':[copy.deepcopy(self.item)]};self.daily_report_approval={'sender_id':5122667182}
  self.record={'status':'ready_for_human_confirmation','grants_action_permission':False,'action_sha256':digest([self.item]),'maximum_funding_cny':100,'campaign_id':41332083,'risk_disclosed_before_confirmation':True,'period_to':'2026-11-29','expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),'required_actions':[]}
  self.request={'status':'approved_for_publication_only','total_cny':1300}
 def get(self,k):
  if k==c.ROOT+':input':return self.request
  if k==c.ROOT+':contract:41332083':return self.record
  return {}
before={'id':41332083,'status':9,'currency':'CNY','nm_settings':[{'nm_id':1,'bids_kopecks':{'search':28}}]}
class Tests(unittest.TestCase):
 def test_negative_risk_is_not_fabricated_profit(self):
  io=IO();r,e=c.check(io,io.item,before);self.assertEqual(e['modeled_after_ads_cny'],-72)
 def test_no_human_confirmation(self):
  io=IO();io.daily_report_approval={};self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_amount_changed(self):
  io=IO();io.item['amount_cny']=200;self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_hash_changed(self):
  io=IO();io.record['action_sha256']='x';self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_not_publication_request(self):
  io=IO();io.request={};self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_no_auto_permission(self):
  io=IO();io.record['grants_action_permission']=True;self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_expired(self):
  io=IO();io.record['expires_at']='2020-01-01T00:00:00+00:00';self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_missing_companion_verification(self):
  io=IO();io.record['required_actions']=[{'id':'cut','kind':'ad_exclude_sku','nm_id':2}];self.assertRaises(ValueError,c.check,io,io.item,before)
 def test_inactive_not_restarted(self):
  io=IO();v=copy.deepcopy(before);v['status']=11;self.assertRaises(ValueError,c.check,io,io.item,v)
 def test_protected_not_allowed(self):
  io=IO();io.item['campaign_id']=42088552;self.assertRaises(ValueError,c.check,io,io.item,before)
if __name__=='__main__':unittest.main()
