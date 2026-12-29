import os
import unittest
from unittest.mock import patch
import requests
from china_advertising_v2 import stats_rows
from china_morning_readiness import assess
from china_advertising_midday import prepare_midday, covered_totals
from china_wb_evidence import ROOT, Reports, FINANCE, FUNNEL
from test_china_wb_evidence import Worker, Response, row, token

class HolidayTransportTests(unittest.TestCase):
 def test_null_stats_are_unavailable_not_zero(self):
  self.assertEqual(stats_rows(None),[])
  self.assertEqual(stats_rows({}),[])
  with self.assertRaises(ValueError):stats_rows({'error':'unexpected'})
  campaigns=[dict(id=1,status=9,settings={'name':'test','placements':{'search':True}},nm_settings=[]),
             dict(id=2,status=9,settings={'name':'test2','placements':{'search':True}},nm_settings=[])]
  source=dict(catalogue={'rows':[]},observed_at='2026-12-29T08:00:00Z',
              batches={'0':{'campaigns':{'adverts':[campaigns[0]]},'stats':None},
                       '1':{'campaigns':{'adverts':[campaigns[1]]},'stats':[dict(advertId=2,days=[])]}})
  with patch('china_advertising_midday.current_report_context',return_value=([],{})):
   result=prepare_midday(None,'2026-12-29',source)
  self.assertIsNone(result['campaigns'][0]['today'])
  self.assertEqual(result['campaigns'][0]['attention'],[])
  self.assertEqual(result['campaigns'][1]['today']['spend'],0)
  self.assertEqual(covered_totals(result['campaigns'])['missing'],[1])
  self.assertIsNone(source['batches']['0']['stats'])

 def test_null_readiness_still_rejects_lost_positive_spend(self):
  source={'ids':[1],'batches':{'0':{'stats':None}}}
  known=[('reference',[{'advertId':1,'days':[{'date':'2026-12-28T00:00:00Z','sum':3,'views':5,'clicks':1}]}])]
  result=assess(source,'2026-12-28',known)
  self.assertFalse(result['usable'])
  self.assertEqual(result['regressed_campaigns'],[1])

 def test_finance_timeout_retains_cursor_and_respects_cooldown(self):
  w=Worker()
  calls=[]
  results=iter([Response(200,[row()]),requests.ConnectTimeout('synthetic timeout'),Response(204,[])])
  def send(url,**kw):
   calls.append((url,kw['json']))
   result=next(results)
   if isinstance(result,Exception):raise result
   return result
  with patch.dict(os.environ,{'WB_TOKEN_3':token(),'WB_FINANCE_TOKEN_3':token()}):
   r=Reports(w,send)
   a=r.finance('2026-10-21','2026-10-22')
   self.assertEqual(a['rrd_id'],1)
   w.save(ROOT+'rate:finance',{})
   b=r.finance('2026-10-21','2026-10-22')
   self.assertEqual(b['status'],'WB_TRANSPORT_UNAVAILABLE')
   self.assertEqual(b['rrd_id'],1)
   self.assertFalse(b['complete'])
   self.assertEqual(len(b['rows']),1)
   self.assertEqual(r.finance('2026-10-21','2026-10-22')['status'],'cooldown')
   self.assertEqual(len(calls),2)
   w.save(ROOT+'rate:finance',{})
   c=r.finance('2026-10-21','2026-10-22')
   self.assertTrue(c['complete'])
   self.assertEqual(calls[-1][1]['rrdId'],1)

 def test_funnel_can_continue_after_finance_timeout(self):
  w=Worker();calls=[]
  def send(url,**kw):
   calls.append(url)
   if url==FINANCE:raise requests.ConnectionError('synthetic')
   return Response(200,{'data':{'products':[],'currency':'CNY'}})
  with patch.dict(os.environ,{'WB_TOKEN_3':token(),'WB_FINANCE_TOKEN_3':token()}):
   r=Reports(w,send)
   self.assertEqual(r.finance('2026-10-21','2026-10-22')['status'],'WB_TRANSPORT_UNAVAILABLE')
   self.assertTrue(r.funnel('2026-10-22','2026-10-22')['complete'])
   self.assertEqual(calls,[FINANCE,FUNNEL])

if __name__=='__main__':unittest.main()
