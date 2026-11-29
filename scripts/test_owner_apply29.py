import unittest
from ooo_owner_apply29 import scope,Executor,Stop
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
 def test_no_pause_or_archive_endpoint(self):
  for path in('/adv/v0/pause','/adv/v0/stop'):
   with self.assertRaises(Stop):scope(self.auth,self.state,'GET',path,None,{'id':1})
if __name__=='__main__':unittest.main()

