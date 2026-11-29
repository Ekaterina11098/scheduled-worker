import concurrent.futures,json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from test_persistent_backup import Connection
import review_handler_backup as b
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

class Adversarial(unittest.TestCase):
 def test_process_interruption_before_publication(self):
  import subprocess,sys
  with tempfile.TemporaryDirectory() as d:
   target=Path(d)/'artifact';target.write_bytes(b'previous-complete-artifact')
   script="import sys,time;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import review_handler_backup as b;original=b.os.replace\ndef pause(a,z):\n print('READY',flush=True);time.sleep(60);original(a,z)\nb.os.replace=pause;b.atomic_write(Path(sys.argv[2]),b'new-complete-artifact')"
   child=subprocess.Popen([sys.executable,'-c',script,str(Path(b.__file__).parent),str(target)],stdout=subprocess.PIPE,text=True)
   try:
    self.assertEqual(child.stdout.readline().strip(),'READY');child.terminate();child.wait(timeout=10)
    self.assertEqual(target.read_bytes(),b'previous-complete-artifact')
   finally:
    if child.poll() is None:child.kill();child.wait()
    child.stdout.close()
 def test_concurrent_atomic_publication_and_scope_separation(self):
  key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  pub=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'REVIEW_HANDLER_CACHE_ROOT':d}):
   target=Path(d)/'artifact.json'
   def write(i):
    c=Connection();c.data['events']['a']={'generation':i}
    h=b.HandlerBackup(SimpleNamespace(pg=True,conn=c),b'synthetic','p','approval',['token_1']);h.preserve(target,pub)
   with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(write,range(16)))
   data=b.decrypt(json.loads(target.read_text()),key);b.validate(data)
   h=b.HandlerBackup(SimpleNamespace(pg=True,conn=Connection()),b'synthetic','p','approval',['token_1'])
   self.assertEqual(h.capture_source.cache_status,'restored')
   # A stale complete cache must reconcile DB changes instead of skipping capture.
   self.assertEqual(h.capture_source.capture()['tables'],b.IncrementalSnapshot(SimpleNamespace(pg=True,conn=Connection())).capture()['tables'])
   other=b.HandlerBackup(SimpleNamespace(pg=True,conn=Connection()),b'synthetic','other-project','approval',['token_1'])
   self.assertNotEqual(other.capture_source.cache_path,h.capture_source.cache_path)
 def test_incompatible_cache_falls_back(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'state';h=b.IncrementalSnapshot(SimpleNamespace(pg=True,conn=Connection()),p,b's','scope');expected=h.capture();h.save_cache()
   from cryptography.hazmat.primitives.ciphers.aead import AESGCM
   raw=p.read_bytes();state=json.loads(AESGCM(h._cache_key()).decrypt(raw[:12],raw[12:],b'scope'));state['format']='future-incompatible'
   nonce=os.urandom(12);p.write_bytes(nonce+AESGCM(h._cache_key()).encrypt(nonce,json.dumps(state).encode(),b'scope'))
   new=b.IncrementalSnapshot(h.repo,p,b's','scope');self.assertEqual(new.cache_status,'cold');self.assertEqual(new.capture()['tables'],expected['tables'])
if __name__=='__main__':unittest.main()

