import contextlib,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parent/'review-approval-preparation'))
import psycopg
import review_handler_backup as b
from review_telegram_approval import Repository
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
import review_ciphertext_archive as archive

class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  cls.pub=cls.key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
 def setUp(self):
  self.c=psycopg.connect('host=127.0.0.1 port=55439 user=isolated_test dbname=postgres connect_timeout=5',autocommit=True)
  self.addCleanup(self.c.close)
  self.assertEqual(self.c.info.host,'127.0.0.1')
  self.assertEqual(self.c.info.port,55439)
  self.assertEqual(self.c.info.user,'isolated_test')
  self.c.execute('drop schema if exists review_approval cascade')
  self.r=Repository(self.c,postgres=True);self.r.setup()
  self.c.execute('create table review_approval.cache_base(cache_key text primary key,payload jsonb,updated_at timestamptz)')
  self.c.execute('create view review_approval.source_cache as select * from review_approval.cache_base')
  self.c.execute('create table review_approval.journal_base(feedback_id text primary key,state text,error text)')
  self.c.execute('create view review_approval.source_journal as select * from review_approval.journal_base')
  for t in b.TABLES:self.r.put(t,'a',{'value':'synthetic','null':None})
  self.c.execute("insert into review_approval.cache_base values ('reviews:null',null,null),('reviews:json','null',null)")
  self.c.execute("insert into review_approval.journal_base values ('a',null,null)")
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def handler(self,h,c):
  with patch.dict(os.environ,{'REVIEW_HANDLER_CACHE_ROOT':str(self.root/'cache')}):return b.HandlerBackup(self.r,b'synthetic','synthetic-project',h,[c])
 def verify(self,h):
  target=self.root/'full.aes.json';h.preserve(target,self.pub)
  actual=b.decrypt(json.loads(target.read_text()),self.key);expected=b.snapshot(self.r)
  self.assertEqual(actual['tables'],expected['tables']);self.assertEqual(actual['manifest'],expected['manifest'])
  self.assertEqual(actual['format'],'review-approval-supplement-v1')
 def test_all_handlers_cabinets_mutation_restart_and_null(self):
  paths=set()
  for handler in ('approval','morning','china-two-hour'):
   for cabinet in ('token_1','token_2','token_3'):
    with self.subTest(handler=handler,cabinet=cabinet):
     h=self.handler(handler,cabinet);paths.add(str(h.capture_source.cache_path));self.verify(h)
     restored=self.handler(handler,cabinet);self.assertEqual(restored.capture_source.cache_status,'restored');self.verify(restored)
     for value in (None,'null','{}','{"x":null}','{"x":""}'):
      self.c.execute("update review_approval.cache_base set payload=%s::jsonb,updated_at=clock_timestamp() where cache_key='reviews:null'",(value,));self.verify(restored)
     self.c.execute("delete from review_approval.cache_base where cache_key='reviews:null'");self.verify(restored)
     self.c.execute("insert into review_approval.cache_base values ('reviews:null',null,null)");self.verify(restored)
     self.r.put('events','b',{'added':True});self.verify(restored)
     self.c.execute("delete from review_approval.events where id='b'");self.verify(restored)
     restored.capture_source.cache_path.write_bytes(b'broken');self.verify(self.handler(handler,cabinet))
  self.assertEqual(len(paths),9)
 def test_artifact_failure_preserves_prior_artifact_and_cache(self):
  h=self.handler('approval','token_1');self.verify(h)
  target=self.root/'full.aes.json';old=target.read_bytes();cache=h.capture_source.cache_path.read_bytes()
  self.r.put('events','new',{'changed':True})
  with patch.object(b.os,'replace',side_effect=OSError('synthetic write failure')):
   with self.assertRaises(OSError):h.preserve(target,self.pub)
  self.assertEqual(target.read_bytes(),old);self.assertEqual(h.capture_source.cache_path.read_bytes(),cache)
  self.verify(h)
 def test_optional_cache_failure_keeps_valid_full_artifact(self):
  h=self.handler('morning','token_2')
  with patch.object(h.capture_source,'save_cache',side_effect=OSError('synthetic cache failure')):self.verify(h)
 def test_publisher_signature_tracks_nullable_changes(self):
  h=b.IncrementalSnapshot(self.r)
  h.capture();self.c.execute("delete from review_approval.cache_base where cache_key='reviews:null'")
  self.assertEqual(h.capture()['tables'],b.snapshot(self.r)['tables'])
 def test_secondary_limit_without_retry_header(self):
  self.assertTrue(archive.retryable_http(403,{}, {'message':'You have exceeded a secondary rate limit'}))
  self.assertFalse(archive.retryable_http(403,{}, {'message':'Resource not accessible by integration'}))
 def test_archive_retry_reconciles_unknown_put(self):
  raw=json.dumps(b.encrypt(b.snapshot(self.r),self.pub)).encode();calls=[]
  def request(method,url,payload):
   calls.append(method)
   if len(calls)==1:return 404,{}
   if len(calls)==2:raise archive.ArchiveTransient('secondary limit')
   return 200,{'sha':archive.blob_sha(raw)}
  sleeps=[];result=archive.archive(raw,'synthetic/repo',123,request,sleep=sleeps.append)
  self.assertEqual(result['status'],'confirmed');self.assertEqual(calls,['GET','PUT','GET']);self.assertEqual(sleeps,[60])
if __name__=='__main__':unittest.main()

