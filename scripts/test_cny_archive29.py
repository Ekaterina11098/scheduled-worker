import json,os,unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric import rsa,padding
from cryptography.hazmat.primitives import hashes
import cny_archive29 as a

class ArchiveTests(unittest.TestCase):
 def setUp(self):self.key=b'x'*32;self.name=a.ARCHIVE+'/part-00000.aes'
 def test_roundtrip_and_tampering(self):
  raw='точные исходные данные 0.1234567890123456789'.encode();blob=a.encrypt(raw,self.key,self.name)
  self.assertEqual(raw,a.decrypt(blob,self.key,self.name))
  with self.assertRaises(Exception):a.decrypt(blob[:-1]+bytes([blob[-1]^1]),self.key,self.name)
 def test_wrong_key_and_object_identity_rejected(self):
  blob=a.encrypt(b'data',self.key,self.name)
  with self.assertRaises(Exception):a.decrypt(blob,b'y'*32,self.name)
  with self.assertRaises(Exception):a.decrypt(blob,self.key,self.name+'different')
 def test_both_key_recovery_methods(self):
  private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  envelope=a.seal_keys(self.key,'test-secret',private.public_key())
  self.assertEqual(self.key,a.recover_keys(envelope,'test-secret'))
  self.assertEqual(self.key,private.decrypt(a.unb64(envelope['owner_wrapped']),padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None)))
  with self.assertRaises(Exception):a.recover_keys(envelope,'wrong')
 def fixture(self):
  raw=json.dumps(dict(cache_key=a.PREFIX+'fixture',payload=dict(price='0.12345678901234567890',status='verified',note='text\u2028inside'),updated_at='2026-11-29T00:00:00Z',expires_at='2036-11-29T00:00:00Z'),ensure_ascii=False)
  meta=dict(key=a.PREFIX+'fixture',sha256=a.sha(raw.encode()))
  plain=(raw+'\n').encode();blob=a.encrypt(plain,self.key,self.name)
  manifest=dict(rows=1,root_sha256=a.root_hash([(meta['key'],meta['sha256'])]),parts=[dict(name=self.name,sha256=a.sha(blob),plain_sha256=a.sha(plain),rows=[meta])])
  class MemoryStore:
   def get(self,name):return blob
   def checkpoint(self,v):pass
  return raw,manifest,MemoryStore()
 def test_full_isolated_restore_exact_bytes(self):
  raw,manifest,store=self.fixture();proof=a.restore_test(store,self.key,manifest)
  self.assertEqual(1,proof['restored_count']);self.assertEqual('ok',proof['integrity_check'])
 def test_resume_uses_registered_copy_without_rereading_source(self):
  import tempfile
  from pathlib import Path
  raw,manifest,store=self.fixture();part=manifest['parts'][0]
  with tempfile.TemporaryDirectory()as out:
   store.out=Path(out);calls=[]
   def rpc(op,args=None):
    calls.append(op)
    if op=='inventory':return [dict(name=part['name'],sha256=part['sha256'],rows=part['rows'])]
    if op=='page':
     self.assertEqual(part['rows'][-1]['key'],args['after']);return []
    raise AssertionError(op)
   store.rpc=rpc
   resumed=a.export(store,self.key)
   self.assertEqual(manifest['root_sha256'],resumed['root_sha256'])
   self.assertEqual(['inventory','page'],calls)
 def test_missing_or_duplicate_records_fail(self):
  raw,manifest,store=self.fixture();manifest['rows']=2
  with self.assertRaises(ValueError):a.restore_test(store,self.key,manifest)
 def test_manifest_checksum_mismatch_fails(self):
  raw,manifest,store=self.fixture();manifest['parts'][0]['sha256']='0'*64
  with self.assertRaises(ValueError):a.restore_test(store,self.key,manifest)
 def test_wrong_scope_rejected(self):
  raw=json.dumps(dict(cache_key='other:private',payload={},updated_at='x',expires_at='y'))
  with self.assertRaises(ValueError):a.validate_record(raw,a.sha(raw.encode()))
 def test_cleanup_not_before_all_restore_checks(self):
  import ast
  source=ast.parse(open(a.__file__,encoding='utf-8').read())
  fn=next(n for n in source.body if isinstance(n,ast.FunctionDef)and n.name=='main')
  calls=[n for n in ast.walk(fn)if isinstance(n,ast.Call)]
  restore=min(n.lineno for n in calls if isinstance(n.func,ast.Name)and n.func.id=='restore_test')
  prune=min(n.lineno for n in calls if isinstance(n.func,ast.Attribute)and n.func.attr=='rpc'and n.args and isinstance(n.args[0],ast.Constant)and n.args[0].value=='prune')
  self.assertLess(restore,prune)
 def test_production_transport_cannot_call_business_endpoints(self):
  with patch.dict(os.environ,{'SUPABASE_URL':'https://abxgjoqlddhtcmjcjwxw.supabase.co','SUPABASE_SECRET_KEY':'test','RUNNER_TEMP':os.getcwd()}):
   s=a.Store()
   with self.assertRaises(ValueError):s.request('POST','https://api.moysklad.ru/entity/demand')
   with self.assertRaises(ValueError):s.request('POST','/rest/v1/telegram_api_cache')
 def test_frozen_migration_cache_denies_get_put_claim(self):
  import fbs_document_chain as m
  class Fake:
   def __init__(self):self.calls=[]
   def request(self,*args,**kwargs):self.calls.append((args,kwargs));return [{'payload':{'status':'frozen'}}]
  with patch.dict(os.environ,{'SUPABASE_URL':'https://example.test'}):
   for operation in ('get','put','claim'):
    t=Fake();cache=m.Cache(t)
    with self.assertRaisesRegex(m.Stop,'restart prohibited'):
     getattr(cache,operation)(a.PREFIX+'config',*([{}]if operation!='get'else[]))
    self.assertEqual(1,len(t.calls))
    self.assertEqual('eq.china_agent:cny_archive29:v1:freeze',t.calls[0][1]['params']['cache_key'])
 def test_normal_cache_reads_do_not_touch_migration_guard(self):
  import fbs_document_chain as m
  class Fake:
   def __init__(self):self.calls=0
   def request(self,*args,**kwargs):self.calls+=1;return [{'payload':{'status':'active'}}]
  with patch.dict(os.environ,{'SUPABASE_URL':'https://example.test'}):
   t=Fake();self.assertEqual({'status':'active'},m.Cache(t).get('fbs_document_chain:china:config:v1'));self.assertEqual(1,t.calls)

if __name__=='__main__':unittest.main()

