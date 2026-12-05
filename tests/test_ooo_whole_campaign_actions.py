"""Pure report/executor contract regression; no credentials, provider or TG calls."""
import ast,copy,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
class Stop(Exception):pass
def load_definitions(path,names,env):
 tree=ast.parse(path.read_text(encoding='utf8'))
 nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))and n.name in names]
 exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
class WholeCampaignActions(unittest.TestCase):
 def setUp(self):
  self.env={'copy':copy,'Stop':Stop,'ReportNotReady':RuntimeError}
  root=ROOT
  def file(name):
   p=root/'scripts'/name
   return p if p.exists()else root/('dec5_'+name)
  load_definitions(file('ooo_report_executor.py'),{'Executor','validate','project'},self.env)
  load_definitions(file('ooo_daily_review.py'),{'executable_campaign_actions'},self.env)
  load_definitions(file('ooo_daily_reports.py'),{'preflight_proposal_plan'},self.env)
  def cfg(cid,nms,status=9):return {'id':cid,'status':status,'currency':'KGS','bid_type':'manual','settings':{'payment_type':'cpc','placements':{'search':False,'recommendations':True}},'restrictions':{'can_change_nms':True},'nm_settings':[{'nm_id':n,'bids_kopecks':{'recommendations':325}}for n in nms]}
  self.cfg={'101':cfg(101,[1,2]),'202':cfg(202,range(10,26),11)}
  self.actions=[{'kind':'exclude_sku','cid':101,'nm':n}for n in(1,2)]+[{'kind':'exclude_sku','cid':202,'nm':n}for n in(10,11,12)]
 def normalize(self,actions=None,cfg=None):return self.env['executable_campaign_actions'](self.actions if actions is None else actions,self.cfg if cfg is None else cfg)
 def test_original_failure_and_exact_repair(self):
  ex=self.env['Executor'](db=object(),token='unused',request=lambda *a,**k:None)
  manifest={'cabinet':'token_1','currency':'KGS','actions':self.actions,'topups':[],'other_changes':[]}
  with self.assertRaisesRegex(Stop,'Would empty campaign'):ex.prepare(manifest,self.cfg)
  before=copy.deepcopy(self.cfg);actions,checks=self.normalize();self.assertEqual(self.cfg,before)
  self.assertEqual(len(actions),4);self.assertIn({'kind':'pause_campaign','cid':101},actions)
  self.assertEqual(checks[0]['retained_members'],[1,2])
  self.env['preflight_proposal_plan']({'actions':actions,'funding':[]},{'configurations':self.cfg})
  manifest['actions']=actions;s=ex.prepare(manifest,self.cfg)
  self.assertEqual(s['expected']['101']['status'],11);self.assertEqual(len(s['expected']['101']['nm_settings']),2)
  self.assertEqual(len(s['expected']['202']['nm_settings']),13)
 def test_paused_full_removal_becomes_noop(self):
  cfg=copy.deepcopy(self.cfg);cfg['101']['status']=11;actions,_=self.normalize(cfg=cfg)
  self.assertEqual(len(actions),3);self.assertTrue(all(x['cid']==202 for x in actions))
 def test_partial_and_replacement_are_preserved(self):
  self.assertEqual(self.normalize(actions=self.actions[:1])[0],self.actions[:1])
  replacement=self.actions+[{'kind':'add_sku','cid':101,'nm':3,'placement':'recommendations','to_minor':325}]
  self.assertEqual(self.normalize(actions=replacement)[0],replacement)
  self.env['preflight_proposal_plan']({'actions':replacement,'funding':[]},{'configurations':self.cfg})
 def test_publication_rejects_bad_package_and_accepts_empty(self):
  with self.assertRaisesRegex(Stop,'Would empty campaign'):self.env['preflight_proposal_plan']({'actions':self.actions,'funding':[]},{'configurations':self.cfg})
  self.env['preflight_proposal_plan']({'actions':[],'funding':[]},{'configurations':self.cfg})
 def test_last_single_sku_requires_pause(self):
  cfg=copy.deepcopy(self.cfg);cfg['101']['nm_settings']=cfg['101']['nm_settings'][:1]
  self.assertEqual(self.normalize(actions=self.actions[:1],cfg=cfg)[0],[{'kind':'pause_campaign','cid':101}])
if __name__=='__main__':unittest.main()
