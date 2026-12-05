"""One approved gray scarf price increase, exact API scope, no replay."""
import sys,json,datetime
sys.path.insert(0,'scripts')
import ip_fur_fbs9_prices_20261205_v2 as base
from owner_ad_tests23 import stamp
ROOT='ip_agent:fur_gray1810:2026-12-05:v1'
APPROVAL=json.loads("{\"status\":\"approved\",\"cabinet\":\"token_2\",\"targets\":[{\"nm\":493953815,\"sku\":\"21-FurBigScarf-gray\",\"seller_rub\":1810}],\"advertising\":false,\"funding\":false,\"telegram\":false,\"api_only\":true,\"owner_instruction\":\"Поднять только21-FurBigScarf-gray до1810RUB через API; проверить применение; остальные цены оставить; рекламу не запускать\",\"expires_at\":\"2026-12-05T20:59:59+00:00\"}")
BODY={'data':[{'nmID':493953815,'price':3620,'discount':50}]}
base.ROOT=ROOT
base.APPROVAL=APPROVAL
base.FIRST=BODY
EXPECTED={493938316:1730,493938318:1730,493938320:1730,493938322:1730,493938326:1890,493953813:1670,493953814:1810,493953815:1540,493953816:1810}
def verify(rows,prior,done=False):
 if len(rows)!=9:raise ValueError('Nine price coverage')
 for r in rows:
  p=prior[r['nm']]
  target=1810 if done and r['nm']==493953815 else EXPECTED[r['nm']]
  if r['seller_rub']!=target:raise ValueError('Unexpected seller price')
  if r['nm']!=493953815 and r!=p:raise ValueError('Other item changed')
  if r['nm']==493953815:
   if r['discount']!=50 or r['club_discount']!=0 or r['size_id']!=p['size_id']:raise ValueError('Scarf discount/club/size changed')
   if r['base_rub']!=(3620 if done else 3080):raise ValueError('Scarf base mismatch')
class Runner(base.Runner):
 def execute(self):
  self.guard();self.wb.identity()
  previous=self.db.get('ip_agent:fur_fbs9_prices:2026-12-05:v2:execution')or{}
  if previous.get('status')!='verified_all9_no_quarantine':raise ValueError('Previous run incomplete')
  prior={r['nm']:r for r in previous['after']}
  data=self.call('baseline_readback','/api/v2/list/goods/filter','POST',{'nmList':base.NMS})
  rows=base.project(data)
  self.s.update(before=rows,baseline_at=self.s['baseline_readback']['observed_at']);self.save()
  # Never write if already at target or any other price differs.
  if next(r for r in rows if r['nm']==493953815)['seller_rub']==1810:
   verify(rows,prior,True)
   self.s.update(status='verified_already1810',after=rows,readback_at=self.s['baseline_readback']['observed_at'],finished_at=stamp());self.save()
  else:
   verify(rows,prior)
   upload=self.call('first','/api/v2/upload/task','POST',BODY)
   uid=(upload.get('data')or{}).get('id')
   if not isinstance(uid,int)or uid<=0:raise ValueError('Missing uploadID; no replay')
   self.s['upload_id']=uid;self.save()
   data=self.call('final_readback','/api/v2/list/goods/filter','POST',{'nmList':base.NMS})
   rows=base.project(data);verify(rows,prior,True)
   self.s.update(status='verified_gray1810_other8_unchanged',after=rows,readback_at=self.s['final_readback']['observed_at'],finished_at=stamp());self.save()
  self.db.put(ROOT+':verified_summary',dict(status=self.s['status'],items=self.s['after'],readback_at=self.s['readback_at'],wb_write_attempts=self.s['wb_write_attempts'],advertising_requests=0,budget_requests=0,telegram_sends=0))
  self.db.put(ROOT+':approval',dict(APPROVAL,status='fulfilled',fulfilled_at=stamp()))
if __name__=='__main__':Runner().run()
