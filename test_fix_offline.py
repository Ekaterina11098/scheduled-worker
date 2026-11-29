import ast,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from test_persistent_backup import Connection
import review_handler_backup as b
import review_ciphertext_archive as a
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
ROOT=Path(__file__).parent
class Offline(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  cls.pub=cls.key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
 def test_all_nine_scopes_full_artifact_and_restart(self):
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'REVIEW_HANDLER_CACHE_ROOT':d}):
   paths=set()
   for h in ('approval','morning','china-two-hour'):
    for c in ('token_1','token_2','token_3'):
     repo=SimpleNamespace(pg=True,conn=Connection());target=Path(d)/(h+c+'.json')
     first=b.HandlerBackup(repo,b'synthetic','synthetic-project',h,[c]);expected=first.preserve(target,self.pub)
     paths.add(first.capture_source.cache_path)
     second=b.HandlerBackup(repo,b'synthetic','synthetic-project',h,[c]);self.assertEqual(second.capture_source.cache_status,'restored')
     second.preserve(target,self.pub);actual=b.decrypt(json.loads(target.read_text()),self.key)
     self.assertEqual(actual['tables'],expected['tables']);self.assertEqual(actual['format'],'review-approval-supplement-v1')
     repo.conn.data['events'].pop('b');repo.conn.data['events']['c']={'new':True};second.preserve(target,self.pub)
     self.assertEqual([r['id']for r in b.decrypt(json.loads(target.read_text()),self.key)['tables']['events']],['a','c'])
   self.assertEqual(len(paths),9)
 def test_failed_artifact_does_not_replace_cache(self):
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'REVIEW_HANDLER_CACHE_ROOT':d}):
   h=b.HandlerBackup(SimpleNamespace(pg=True,conn=Connection()),b's','p','approval',['token_1']);target=Path(d)/'full'
   h.preserve(target,self.pub);old=target.read_bytes();cache=h.capture_source.cache_path.read_bytes()
   with patch.object(b.os,'replace',side_effect=OSError('synthetic')):
    with self.assertRaises(OSError):h.preserve(target,self.pub)
   self.assertEqual(old,target.read_bytes());self.assertEqual(cache,h.capture_source.cache_path.read_bytes())
 def test_unchanged_cache_is_not_rewritten(self):
  with tempfile.TemporaryDirectory() as d:
   h=b.IncrementalSnapshot(SimpleNamespace(pg=True,conn=Connection()),Path(d)/'cache',b's','p')
   h.capture();h.save_cache();old=h.cache_path.read_bytes();h.capture();h.save_cache();self.assertEqual(old,h.cache_path.read_bytes())
 def test_rate_limit_classification(self):
  self.assertTrue(a.retryable_http(403,{}, {'message':'You have exceeded a secondary rate limit'}))
  self.assertFalse(a.retryable_http(403,{}, {'message':'Resource not accessible by integration'}))
 def test_archive_unknown_write_is_reconciled(self):
  data=b.IncrementalSnapshot(SimpleNamespace(pg=True,conn=Connection())).capture();raw=json.dumps(b.encrypt(data,self.pub)).encode();calls=[]
  def request(method,url,payload):
   calls.append(method)
   if len(calls)==1:return 404,{}
   if len(calls)==2:raise a.ArchiveTransient()
   return 200,{'sha':a.blob_sha(raw)}
  waits=[];self.assertEqual(a.archive(raw,'synthetic/repo',1,request,sleep=waits.append)['status'],'confirmed')
  self.assertEqual(calls,['GET','PUT','GET']);self.assertEqual(waits,[60])
 def test_handler_callbacks_preserve_artifact_and_state_seal(self):
  morning=ast.parse((ROOT/'review_morning.py').read_text(encoding='utf-8'))
  approval=ast.parse((ROOT/'review-approval-preparation/review_approval_process.py').read_text(encoding='utf-8'))
  for tree in (morning,approval):
   body=next(n for n in ast.walk(tree)if isinstance(n,ast.FunctionDef)and n.name=='preserve')
   self.assertIn('backup.preserve',ast.unparse(body))
  body=next(n for n in ast.walk(morning)if isinstance(n,ast.FunctionDef)and n.name=='preserve')
  self.assertIn("seal('reviews-morning', state)",ast.unparse(body))
if __name__=='__main__':unittest.main()

