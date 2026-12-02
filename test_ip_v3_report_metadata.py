"""V3 configuration metadata must survive the daily-report normalization."""
import ast,copy,pathlib,unittest
from test_full_retained_review import fixture,review
namespace={'copy':copy}
tree=ast.parse(pathlib.Path(__file__).with_name('ip_daily_png_contract.py').read_text(encoding='utf8'))
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='canonical_configuration'],type_ignores=[]),'ip_daily_png_contract.py','exec'),namespace)
normalize=namespace['canonical_configuration']
def v3(c):
 return dict(advertId=c['id'],status=c['status'],currency=c['currency'],
  settings=dict(paymentType='cpc',placements=['search'],name='campaign'),
  restrictions=c['restrictions'],timestamps={'started':'2026-11-03T08:00:00+03:00'},
  nms=[dict(nmId=n['nm_id'],subject=copy.deepcopy(n['subject']),bids=[dict(type=k,value=v)for k,v in n['bids_kopecks'].items()])for n in c['nm_settings']])
class Metadata(unittest.TestCase):
 def test_v3_review_keeps_subject_and_change_window(self):
  store,view,configs,_,_=fixture()
  converted={k:normalize(v3(v))for k,v in configs.items()}
  self.assertEqual(converted[1]['nm_settings'][0]['subject'],{'id':50})
  self.assertEqual(converted[1]['timestamps']['started'],'2026-11-03T08:00:00+03:00')
  actions,_=review(store,view,converted,set(),{107})
  self.assertIn(('raise_bid',101),{(a['kind'],a['nm'])for a in actions})
  converted[1]['timestamps']['started']='2026-11-04T08:00:00+03:00'
  actions,_=review(store,view,converted,set(),{107})
  self.assertNotIn(101,[a['nm']for a in actions])
 def test_unavailable_subject_is_gap_not_crash_or_category_guess(self):
  store,view,configs,_,_=fixture();configs[1]['nm_settings'][0].pop('subject')
  actions,coverage=review(store,view,configs,set(),{107})
  self.assertNotIn(101,[a['nm']for a in actions])
  self.assertIn('verified_subject_missing',[r['status']for r in coverage['restriction_audit']])
 def test_metadata_is_detached_from_source(self):
  _,_,configs,_,_=fixture();original=v3(configs[1]);out=normalize(original)
  out['nm_settings'][0]['subject']['id']=99;out['timestamps']['started']='changed'
  self.assertEqual(original['nms'][0]['subject']['id'],50)
  self.assertNotEqual(original['timestamps']['started'],'changed')
if __name__=='__main__':unittest.main()
