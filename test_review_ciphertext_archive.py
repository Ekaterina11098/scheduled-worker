import base64,hashlib,io,json,unittest,urllib.error
from review_ciphertext_archive import archive,archive_segmented,segmented_manifest,reconstruct_segmented,ARCHIVE_BRANCH,blob_sha,transient_http,classify_http,ArchiveTransient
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
class SegmentedArchiveTests(unittest.TestCase):
 def test_exact_reconstruction_and_checksum(self):
  data=raw();_,manifest,parts=segmented_manifest(data,'123',part_size=16)
  self.assertGreater(len(parts),1);self.assertEqual(reconstruct_segmented(manifest,parts),data)
  name=next(iter(parts));parts[name]=b'bad'
  with self.assertRaises(ValueError):reconstruct_segmented(manifest,parts)
 def test_one_atomic_nonforce_commit_and_unknown_ref_readback(self):
  data=raw();directory,manifest,parts=segmented_manifest(data,'123')
  contents=dict(parts,**{'manifest.json':manifest})
  expected=[{'name':name,'sha':blob_sha(value),'size':len(value)} for name,value in contents.items()]
  state={'head':'a'*40,'committed':False};calls=[]
  def request(method,url,body):
   calls.append((method,url))
   if url.endswith('/git/ref/heads/'+ARCHIVE_BRANCH):return 200,{'ref':'refs/heads/'+ARCHIVE_BRANCH,'object':{'sha':state['head']}}
   if '/contents/'+directory in url:return (200,expected) if state['committed'] else (404,{})
   if url.endswith('/git/blobs'):return 201,{'sha':blob_sha(base64.b64decode(body['content']))}
   if '/git/commits/' in url:return 200,{'tree':{'sha':'b'*40}}
   if url.endswith('/git/trees'):return 201,{'sha':'c'*40}
   if url.endswith('/git/commits'):return 201,{'sha':'d'*40}
   if method=='PATCH':
    self.assertFalse(body['force']);state.update(head='d'*40,committed=True);raise TimeoutError()
   raise AssertionError((method,url))
  result=archive_segmented(data,'owner/repo','123',request,sleep=lambda _:None)
  self.assertEqual(result['status'],'confirmed');self.assertEqual(result['storage'],'segmented_git_branch')
  self.assertTrue(result['already_present'])
  self.assertEqual(sum(m=='PATCH' for m,u in calls),1)
 def test_mismatching_readback_does_not_overwrite(self):
  def request(method,url,body):
   if '/git/ref/' in url:return 200,{'ref':'refs/heads/'+ARCHIVE_BRANCH,'object':{'sha':'a'*40}}
   if '/contents/' in url:return 200,[{'name':'bad','sha':'a'*40,'size':1}]
   raise AssertionError('unexpected write')
  with self.assertRaises(RuntimeError):archive_segmented(raw(),'owner/repo','123',request,sleep=lambda _:None)
if __name__=='__main__':unittest.main()
