import ast,json,sys,types,unittest
from pathlib import Path
sys.modules.setdefault('china_codex_cloud',types.SimpleNamespace(DB=object,stamp=lambda:None))
import ooo_daily_reports as report
from ooo_daily_review import minimum_bid_exclusions
T=json.loads(Path(__file__).with_name('ooo_report_templates.json').read_text())

class Discovery(unittest.TestCase):
 def config_fn(self):
  tree=ast.parse(T['collector']);run=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='run')
  return next(n for n in ast.walk(run)if isinstance(n,ast.FunctionDef)and n.name=='configurations')
 def test_new_campaign_configuration_requested(self):
  ids=[1];calls=[]
  def raw(host,path,params=None):
   got=list(map(int,params['ids'].split(',')));calls.extend(got)
   return {'adverts':[{'id':cid,'currency':'KGS'}for cid in got]}
  ns={'IDS':ids,'state':{'sources':{'campaign_list':{'data':{'adverts':[{'status':9,'advert_list':[{'advertId':2}]}]}}}},'raw':raw}
  exec(compile(ast.Module(body=[self.config_fn()],type_ignores=[]),'test','exec'),ns)
  self.assertEqual(set(ns['configurations']()),{'1','2'});self.assertEqual(calls,[1,2])
 def test_archived_legacy_campaign_not_requested_for_configuration(self):
  calls=[]
  def raw(host,path,params=None):
   got=list(map(int,params['ids'].split(',')));calls.extend(got)
   return {'adverts':[{'id':cid,'currency':'KGS'}for cid in got]}
  ns={'IDS':[1,3],'state':{'sources':{'campaign_list':{'data':{'adverts':[{'status':7,'advert_list':[{'advertId':1}]},{'status':9,'advert_list':[{'advertId':2}]}]}}}},'raw':raw}
  exec(compile(ast.Module(body=[self.config_fn()],type_ignores=[]),'test','exec'),ns)
  self.assertEqual(set(ns['configurations']()),{'2','3'})
  self.assertEqual(calls,[2,3])
 def test_new_campaign_cannot_be_silently_omitted(self):
  with self.assertRaises(report.ReportNotReady):report.require_complete_statistics([],['2026-11-23'],{'2':{'status':9}})
 def test_precreation_days_do_not_require_fake_zeros(self):
  cfg={'2':{'status':9,'timestamps':{'created':'2026-11-23T10:00:00+03:00'}}}
  rows=[{'advertId':2,'currency':'KGS','days':[{'date':'2026-11-23','sum':585,'sum_price':4577,'orders':1,'clicks':180,'views':6016}]}]
  self.assertEqual(report.require_complete_statistics(rows,['2026-11-21','2026-11-22','2026-11-23'],cfg)['campaign_ids'],[2])
 def test_archived_omission_does_not_block(self):
  report.require_complete_statistics([],['2026-11-23'],{'1':{'status':7}})
 def test_renderers_compile_and_discover_unknown_names(self):
  for key,var in [('renderer','a'),('midrenderer','analysis')]:
   compile(T[key],key,'exec')
   tree=ast.parse(T[key]);nodes=[]
   for n in tree.body:
    if isinstance(n,ast.Assign)and any(isinstance(x,ast.Name)and x.id=='names'for x in n.targets):nodes.append(n)
    elif isinstance(n,ast.Expr)and isinstance(n.value,ast.Call)and ast.unparse(n.value.func)=='names.update':nodes.append(n)
   ns={var:{'configurations':{'42139012':{'status':9,'settings':{'name':'New campaign'if key=='renderer'else'Old morning name'}}}},'source':{'current_configurations':{'42139012':{'settings':{'name':'New campaign'}}}}}
   exec(compile(ast.Module(body=nodes,type_ignores=[]),'names','exec'),ns)
   self.assertEqual(ns['names'][42139012],'New campaign')
 def test_verify_only_selects_complete_dated_source_and_never_delivers(self):
  import os,datetime,contextlib,io
  from unittest.mock import patch,Mock
  today=datetime.datetime.now(report.MSK).date()
  old=(today-datetime.timedelta(days=10)).isoformat()
  current=today.isoformat()
  labels=('campaign_list','prices','moysklad','funnel14','advertising14','configurations','budgets','cohort')
  good=dict(cache_key='ooo_agent:morning:'+old+':evidence',status='finished',**{k:'complete' for k in labels})
  bad=dict(good,cache_key='ooo_agent:morning:'+current+':evidence',configurations='unavailable')
  db=Mock();db.api.side_effect=[[bad,good],[{'cache_key':'ooo_agent:midday:'+old+':1500:read','status':'complete'}]]
  with patch.dict(os.environ,{'OOO_REPORT_VERIFY_ONLY':'1'}),patch.object(report,'DB',return_value=db),patch.object(report,'worker',return_value={'status':'render_verified'})as worker,contextlib.redirect_stdout(io.StringIO()) as out:
   report.run()
  self.assertEqual(worker.call_count,2);self.assertEqual([x.kwargs for x in worker.call_args_list],[{'day':old,'verify':True},{'day':old,'verify':True}])
  results=json.loads(out.getvalue());self.assertFalse(results['morning']['today_source_available']);self.assertFalse(results['midday']['today_source_available'])
 def test_every_template_compiles(self):
  for key,value in T.items():compile(value,key,'exec')
 def minimum_fixture(self):
  cfg={'status':9,'timestamps':{'created':'2026-11-16T10:00:00+03:00'}}
  row={'nm':1,'article':'fixture','members':[{'cid':2,'status':9,'placements':{'search':True,'recommendations':True},'bids':{'search':325,'recommendations':325}}]}
  days=[{'date':'2026-11-'+str(i),'apps':[{'nms':[{'nmId':1,'sum':50,'clicks':16,'orders':0,'sum_price':0}]}]}for i in range(17,24)]
  return {'rows':[row],'configurations':{'2':cfg}}, {'sources':{'advertising14':{'data':[{'advertId':2,'days':days}]}}}
 def test_sustained_minimum_bid_loss_is_a_proposal_even_with_two_placements(self):
  a,e=self.minimum_fixture();actions,_=minimum_bid_exclusions(a,e,'2026-11-24')
  self.assertEqual(actions,[{'kind':'exclude_sku','cid':2,'nm':1,'article':'fixture'}])
 def test_recent_verified_change_prevents_premature_exclusion(self):
  a,e=self.minimum_fixture();a['verified_bid_changes']=[{'cid':2,'nm':1,'at':'2026-11-18T10:00:00+00:00'}]
  self.assertEqual(minimum_bid_exclusions(a,e,'2026-11-24')[0],[])
 def test_costly_new_test_exits_after_full_day_at_minimum(self):
  a,e=self.minimum_fixture();a['configurations']['2']['timestamps']['created']='2026-11-22T10:00:00+03:00'
  a['campaigns']={'2':{'day':{'sum':900,'sum_price':8000},'three':{'sum':1500,'sum_price':13000}}}
  e['sources']['advertising14']['data'][0]['days'][-1]['apps'][0]['nms'][0].update(sum=367.25,clicks=113)
  self.assertEqual(len(minimum_bid_exclusions(a,e,'2026-11-24')[0]),1)
  a['campaigns']['2']['day']['sum_price']=50000
  self.assertEqual(minimum_bid_exclusions(a,e,'2026-11-24')[0],[])
 def test_small_spend_and_missing_day_never_trigger_exclusion(self):
  a,e=self.minimum_fixture();e['sources']['advertising14']['data'][0]['days'].pop()
  self.assertEqual(minimum_bid_exclusions(a,e,'2026-11-24')[0],[])
  a,e=self.minimum_fixture()
  for d in e['sources']['advertising14']['data'][0]['days']:d['apps'][0]['nms'][0].update(sum=3.25,clicks=1)
  self.assertEqual(minimum_bid_exclusions(a,e,'2026-11-24')[0],[])

if __name__=='__main__':unittest.main()
