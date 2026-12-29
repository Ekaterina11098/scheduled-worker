import base64,hashlib,io,json,unittest,urllib.error
from review_ciphertext_archive import archive,archive_release,blob_sha,transient_http,classify_http,ArchiveTransient
def raw():
 return json.dumps(dict(format='owner-rsa-aesgcm-v1',wrapped_key=base64.b64encode(b'x'*128).decode(),nonce=base64.b64encode(b'x'*12).decode(),ciphertext=base64.b64encode(b'x'*16).decode(),plaintext_sha256='0'*64)).encode()
class ArchiveRecoveryTests(unittest.TestCase):
 def error(self,code,message,headers=None):
  return urllib.error.HTTPError('https://api.github.com',code,'failure',headers or {},io.BytesIO(json.dumps({'message':message}).encode()))
 def test_legacy_no_argument_exception_remains_supported(self):
  self.assertEqual(ArchiveTransient().retry_after,0)
 def test_secondary_403_without_headers_waits_one_minute(self):
  exc=transient_http(self.error(403,'You have exceeded a secondary rate limit'))
  self.assertIsInstance(exc,ArchiveTransient);self.assertEqual(exc.retry_after,60)
 def test_permission_denial_never_becomes_retry_loop(self):
  self.assertIsNone(transient_http(self.error(403,'Resource not accessible by integration')))
 def test_provider_retry_after_is_not_capped_at_thirty_seconds(self):
  self.assertEqual(transient_http(self.error(429,'rate limited',{'Retry-After':'120'})).retry_after,120)
 def test_primary_403_respects_reset_and_safe_request_id(self):
  exc=classify_http(self.error(403,'API rate limit exceeded',{'X-RateLimit-Remaining':'0','X-RateLimit-Reset':'140','X-GitHub-Request-Id':'AB12:CD34'}),'PUT',clock=lambda:100)
  self.assertIsInstance(exc,ArchiveTransient);self.assertEqual(exc.retry_after,40);self.assertIn('method=PUT request_id=AB12:CD34',str(exc))
 def test_denial_body_never_appears_in_diagnostics(self):
  exc=classify_http(self.error(403,'Resource not accessible by integration internal-material'), 'PUT')
  self.assertIn('permission_or_policy',str(exc));self.assertNotIn('internal-material',str(exc))
 def test_long_provider_wait_defers_instead_of_exceeding_job_budget(self):
  calls=[]
  def request(*args):raise ArchiveTransient('Archive HTTP 429 rate_limit',900)
  with self.assertRaisesRegex(ArchiveTransient,'rate_limit'):
   archive(raw(),'owner/repo','123',request,sleep=calls.append)
  self.assertEqual(calls,[])
 def test_cumulative_budget_defers_even_if_retry_after_is_short(self):
  start=iter([100,640]); waits=[]
  def request(*args):raise ArchiveTransient('Archive HTTP 429 rate_limit',60)
  with self.assertRaisesRegex(ArchiveTransient,'rate_limit'):
   archive(raw(),'owner/repo','123',request,sleep=waits.append,clock=lambda:next(start))
  self.assertEqual(waits,[])
 def test_lost_put_response_is_read_back_without_second_put(self):
  data=raw();saved={};puts=[]
  def request(method,url,body):
   if method=='GET':return (200,{'sha':blob_sha(data)}) if saved else (404,{})
   puts.append(1);saved['yes']=True;raise TimeoutError()
  result=archive(data,'owner/repo','123',request,sleep=lambda _:None)
  self.assertEqual(result['status'],'confirmed');self.assertEqual(puts,[1])
 def test_secondary_limit_retries_ciphertext_only_with_server_wait(self):
  data=raw();puts=[];saved={};waits=[]
  def request(method,url,body):
   if method=='GET':return (200,{'sha':blob_sha(data)}) if saved else (404,{})
   puts.append(1)
   if len(puts)==1:raise ArchiveTransient('403',60)
   saved['yes']=True;return 201,{}
  self.assertEqual(archive(data,'owner/repo','123',request,sleep=waits.append)['status'],'confirmed')
  self.assertEqual(waits,[60]);self.assertEqual(len(puts),2)
 def test_generic_422_has_bounded_delayed_retry(self):
  self.assertEqual(transient_http(self.error(422,'Validation Failed')).retry_after,60)
  puts=[];waits=[]
  def request(method,url,body):
   if method=='GET':return 404,{}
   puts.append(1)
   raise classify_http(self.error(422,'Validation Failed'),'PUT')
  with self.assertRaisesRegex(ArchiveTransient,'validation_or_spam'):archive(raw(),'owner/repo','123',request,sleep=waits.append)
  self.assertEqual(puts,[1,1]);self.assertEqual(waits,[60])
 def test_explicit_archive_size_error_is_not_retried(self):
  error=classify_http(self.error(422,'File is too large (private)'),'PUT')
  self.assertIsInstance(error,RuntimeError)
  self.assertIn('archive_size_limit',str(error));self.assertNotIn('private',str(error))
 def test_collision_never_overwrites_ciphertext(self):
  with self.assertRaises(ValueError):archive(raw(),'owner/repo','123',lambda *a:(200,{'sha':'wrong'}))
class ReleaseArchiveTests(unittest.TestCase):
 def fixture(self,lose_response=False,mismatch=False,published=False):
  ciphertext=raw();digest=hashlib.sha256(ciphertext).hexdigest();calls=[];state={}
  release={'tag_name':'encrypted-review-backup-2026-12-29','draft':not published,'body':'owner-encrypted-review-approval-supplement-v1','id':5}
  name='approval-123-'+digest[:16]+'.aes.json'
  asset={'id':7,'name':name,'size':len(ciphertext),'state':'uploaded','digest':'sha256:'+digest}
  if published:state['release']=release
  def request(method,url,body):
   calls.append((method,url))
   if url.endswith('/actions/runs/123'):return 200,{'created_at':'2026-12-29T00:01:00Z'}
   if '/releases?' in url:return 200,[state['release']] if 'release' in state else []
   if method=='POST' and url.endswith('/releases'):
    self.assertTrue(body['draft']);state['release']=release;return 201,release
   if '/releases/5/assets?' in url and method=='GET':return 200,[state['asset']] if 'asset' in state else []
   if method=='POST' and 'uploads.github.com' in url:
    self.assertEqual(body,ciphertext);state['asset']=asset
    if lose_response:raise TimeoutError()
    return 201,asset
   if url.endswith('/releases/assets/7'):
    return 200,dict(asset,digest='sha256:wrong') if mismatch else asset
   raise AssertionError((method,url))
  return ciphertext,request,calls
 def test_confirmed_draft_archive_has_independent_digest_readback(self):
  data,request,calls=self.fixture()
  result=archive_release(data,'owner/repo','123',request,sleep=lambda _:None)
  self.assertEqual(result['storage'],'draft_release_asset')
  self.assertEqual(result['sha256'],hashlib.sha256(data).hexdigest())
  self.assertEqual(result['asset_id'],7)
  self.assertEqual(sum(m=='POST' and 'uploads.github.com' in u for m,u in calls),1)
 def test_uncertain_upload_reconciled_without_second_upload(self):
  data,request,calls=self.fixture(lose_response=True)
  self.assertTrue(archive_release(data,'owner/repo','123',request,sleep=lambda _:None)['already_present'])
  self.assertEqual(sum(m=='POST' and 'uploads.github.com' in u for m,u in calls),1)
 def test_digest_mismatch_never_reports_confirmation(self):
  data,request,calls=self.fixture(mismatch=True)
  with self.assertRaises(RuntimeError):archive_release(data,'owner/repo','123',request,sleep=lambda _:None)
 def test_published_release_never_receives_backup(self):
  data,request,calls=self.fixture(published=True)
  with self.assertRaises(RuntimeError):archive_release(data,'owner/repo','123',request,sleep=lambda _:None)
  self.assertTrue(all(m=='GET' for m,u in calls))
if __name__=='__main__':unittest.main()
