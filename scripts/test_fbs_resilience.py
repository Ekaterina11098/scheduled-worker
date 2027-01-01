"""Regression tests for FBS daily self-recovery. All API traffic mocked."""
import io,json,os,unittest,urllib.error
from unittest.mock import patch
import fbs_wb_cabinets as wb
import fbs_ozon_api as api

class FakeDb:
 def __init__(self,result=None):self.result=result
 def get(self,key):return self.result

class RetryClassificationTests(unittest.TestCase):
 def test_only_transient_wb_errors_get_same_run_retry(self):
  self.assertTrue(wb.transient_error("API transport outcome uncertain"))
  self.assertTrue(wb.transient_error("HTTP_503 GET api/v3/supplies"))
  self.assertFalse(wb.transient_error("HTTP_401 GET api/v3/supplies"))
  self.assertFalse(wb.transient_error("Insufficient available stock; shipment blocked pending owner decision"))
  self.assertFalse(wb.transient_error("Product article missing, duplicated or has variants: 0-NoelBag-green1"))
 def test_failed_chain_retries_only_if_every_error_is_transient(self):
  text="One or more supply chains require attention; see private run journal"
  self.assertTrue(wb.retryable_daily_failure(text,FakeDb({"errors":[{"error":"API transport outcome uncertain"}]})))
  self.assertFalse(wb.retryable_daily_failure(text,FakeDb({"errors":[{"error":"API transport outcome uncertain"},{"error":"Product article missing"}]})))
  self.assertFalse(wb.retryable_daily_failure(text,FakeDb({"errors":[]})))

class OzonGatewayReadTests(unittest.TestCase):
 def test_retries_allowlisted_read_only_post(self):
  body=json.dumps({"upstream_status":200,"data":{"result":[]}}).encode()
  with patch.dict(os.environ,{"SUPABASE_URL":"https://private.example","SUPABASE_SECRET_KEY":"fake"}), \
       patch("fbs_ozon_api.urllib.request.urlopen",side_effect=[urllib.error.URLError("temporary"),io.BytesIO(body)]) as call, \
       patch("fbs_ozon_api.time.sleep") as sleep:
   self.assertEqual(api.ozon("/v2/posting/fbs/act/list",{"limit":50}),{"result":[]})
   self.assertEqual(call.call_count,2);self.assertEqual(sleep.call_count,1)
 def test_401_is_not_replayed(self):
  error=urllib.error.HTTPError("https://private.example",401,"denied",None,None)
  with patch.dict(os.environ,{"SUPABASE_URL":"https://private.example","SUPABASE_SECRET_KEY":"fake"}), \
       patch("fbs_ozon_api.urllib.request.urlopen",side_effect=error) as call, \
       patch("fbs_ozon_api.time.sleep") as sleep:
   with self.assertRaisesRegex(Exception,"HTTP_401"):api.ozon("/v2/posting/fbs/act/list",{})
   self.assertEqual(call.call_count,1);sleep.assert_not_called()
 def test_never_allow_marketplace_mutation(self):
  with self.assertRaisesRegex(Exception,"read-only"):api.ozon("/v3/posting/fbs/cancel",{})

if __name__=="__main__":unittest.main()
