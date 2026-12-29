import unittest
from requests.exceptions import ConnectTimeout,ReadTimeout
from review_collection_transport import china_read_request
class TransportTests(unittest.TestCase):
    def test_connect_timeout_recovers_read_with_bounded_waits(self):
        calls=[];waits=[]
        def send(*a,**kw):
            calls.append(kw['timeout'])
            if len(calls)<3:raise ConnectTimeout()
            return 'ok'
        self.assertEqual(china_read_request(send,None,'GET','https://feedbacks-api.wildberries.ru/api/v1/feedbacks',sleep=waits.append),'ok')
        self.assertEqual(calls,[(10,20)]*3);self.assertEqual(waits,[1,2])
    def test_read_timeout_is_not_blindly_retried(self):
        calls=[]
        def send(*a,**kw):calls.append(1);raise ReadTimeout()
        with self.assertRaises(ReadTimeout):china_read_request(send,None,'GET','https://feedbacks-api.wildberries.ru/api/v1/questions')
        self.assertEqual(len(calls),1)
    def test_write_and_other_hosts_are_unchanged(self):
        for method,url in [('POST','https://feedbacks-api.wildberries.ru/api/v1/feedbacks/answer'),('GET','https://api.telegram.org/test')]:
            seen=[]
            def send(*a,**kw):seen.append(kw['timeout']);raise ConnectTimeout()
            with self.assertRaises(ConnectTimeout):china_read_request(send,None,method,url,timeout=(4,12))
            self.assertEqual(seen,[(4,12)])
    def test_rate_limit_response_is_returned_once(self):
        response=object();calls=[]
        def send(*a,**kw):calls.append(1);return response
        self.assertIs(china_read_request(send,None,'GET','https://feedbacks-api.wildberries.ru/api/v1/feedbacks'),response)
        self.assertEqual(len(calls),1)
