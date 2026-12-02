import base64,hashlib,io,json,unittest,urllib.error
from review_ciphertext_archive import archive,blob_sha,transient_http,ArchiveTransient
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
 def test_collision_never_overwrites_ciphertext(self):
  with self.assertRaises(ValueError):archive(raw(),'owner/repo','123',lambda *a:(200,{'sha':'wrong'}))
if __name__=='__main__':unittest.main()
