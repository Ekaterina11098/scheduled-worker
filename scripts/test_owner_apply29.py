import unittest
from ooo_owner_apply29 import scope,Executor,Stop,funding_readback_matches,can_reconcile_funding,available_wallet,ExactExecutor,TASK
class Scope(unittest.TestCase):
 def setUp(self):
  self.auth={'readback_ids':[1,2,3],'resume_ids':[1,2],'manifest':{'topups':[{'cid':1,'amount_kgs':1200},{'cid':2,'amount_kgs':1200}]}}
  self.state={'members':{'1':{'add':[],'delete':[101,102]},'2':{'add':[],'delete':[201]}},'bids':{'2':[{'nm_id':202,'placement':'recommendations','bid_kopecks':325}]}}
 def test_only_exact_exclusions_not_keepers_or_additions(self):
  body={'nms':[{'advert_id':1,'nms':{'add':[],'delete':[101,102]}},{'advert_id':2,'nms':{'add':[],'delete':[201]}}]}
  scope(self.auth,self.state,'PATCH','/adv/v0/auction/nms',body,None)
  body['nms'][0]['nms']['delete'].append(103)
  with self.assertRaises(Stop):scope(self.auth,self.state,'PATCH','/adv/v0/auction/nms',body,None)
 def test_exact_funding_and_resume_only(self):
  scope(self.auth,self.state,'POST','/adv/v1/budget/deposit',{'sum':1200,'type':0,'return':True},{'id':1})
  for amount,cid in [(2400,1),(1200,3)]:
   with self.assertRaises(Stop):scope(self.auth,self.state,'POST','/adv/v1/budget/deposit',{'sum':amount,'type':0,'return':True},{'id':cid})
  with self.assertRaises(Stop):scope(self.auth,self.state,'GET','/adv/v0/start',None,{'id':3})
 def test_zero_deposit_response_is_not_funding_proof(self):
  s={'funding_before_by_campaign':{'1':{'total':0,'currency':'KGS'}},'steps':{'deposit_1_1200':{'status':'accepted','params':{'id':1},'body':{'sum':1200},'response':{'total':0}}}}
  self.assertFalse(funding_readback_matches(s,{'adverts':[{'advertId':1,'currency':'KGS','total':0}]},[1]))
  self.assertTrue(funding_readback_matches(s,{'adverts':[{'advertId':1,'currency':'KGS','total':1200}]},[1]))
  s['steps']['deposit_1_1200']['status']='uncertain'
  self.assertFalse(funding_readback_matches(s,{'adverts':[{'advertId':1,'currency':'KGS','total':1200}]},[1]))
 def test_reconciliation_does_not_allow_uncertain_or_other_attention(self):
  s={'safe_error':'Accepted funding requires reconciliation; never repeat','composition_verified_at':'known','steps':{'deposit_'+str(cid)+'_1200':{'status':'accepted'}for cid in(40385586,42139012)}}
  self.assertTrue(can_reconcile_funding(s));s['steps']['deposit_40385586_1200']['status']='uncertain';self.assertFalse(can_reconcile_funding(s))
 def test_accepted_transfers_reserved_and_uncertain_not_replayed(self):
  wallet={'currency':'KGS','balance':0,'net':5000}
  steps={'first':{'path':'/adv/v1/budget/deposit','status':'accepted','body':{'sum':1200,'type':1}}}
  self.assertEqual(available_wallet(wallet,steps),{0:0,1:3800})
  steps['first']['status']='uncertain'
  with self.assertRaises(Stop):available_wallet(wallet,steps)
 def test_staged_funding_uses_reserved_wallet_once_even_when_receipt_total_zero(self):
  import datetime
  snapshot={'wallet':{'currency':'KGS','balance':0,'net':5000},'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
  class Memory:
   def get(self,key):return snapshot if key==TASK+':funding_wallet_snapshot'else {'currency':'KGS','min_topup_kgs':1200}
  ex=ExactExecutor.__new__(ExactExecutor);ex.db=Memory();calls=[]
  s={'budgets_before':{'adverts':[{'advertId':2,'currency':'KGS','total':0}]},'steps':{'first':{'path':'/adv/v1/budget/deposit','status':'accepted','body':{'sum':1200,'type':1}}}}
  def request(state,save,method,path,body=None,params=None,step=None):
   calls.append((method,path,body,params));state['steps'][step]={'status':'accepted','path':path,'body':body};return {'total':0}
  ex.call=request
  ex.fund(s,lambda:None,{'cid':2,'amount_kgs':1200},'second')
  ex.fund(s,lambda:None,{'cid':2,'amount_kgs':1200},'second')
  self.assertEqual(calls,[('POST','/adv/v1/budget/deposit',{'sum':1200,'type':1,'return':True},{'id':2})]);self.assertNotIn('funding_verified_at',s)
 def test_no_pause_or_archive_endpoint(self):
  for path in('/adv/v0/pause','/adv/v0/stop'):
   with self.assertRaises(Stop):scope(self.auth,self.state,'GET',path,None,{'id':1})
if __name__=='__main__':unittest.main()

