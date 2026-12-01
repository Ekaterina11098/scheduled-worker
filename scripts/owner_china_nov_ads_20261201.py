"""Read calendar advertising expense once; never deposits or mutations."""
import os,requests
from owner_china_nov_costs_20261201 import IO,now
def main():
 io=IO()
 if io.db('advertising_expense'):print('Already recorded');return
 r=requests.get('https://advert-api.wildberries.ru/adv/v1/upd',headers={'Authorization':os.environ['WB_TOKEN_3']},params={'from':'2026-11-02','to':'2026-11-29'},timeout=60,allow_redirects=False)
 p=dict(observed_at=now(),run_id=os.environ.get('GITHUB_RUN_ID'),period_from='2026-11-02',period_to='2026-11-29',http=r.status_code,wb_writes=0,source='/adv/v1/upd')
 if r.ok:p.update(status='received',rows=r.json())
 else:p.update(status='unavailable',reason=r.text[:400])
 io.db('advertising_expense',p);print('Advertising expense read:',p['status'])
if __name__=='__main__':main()
