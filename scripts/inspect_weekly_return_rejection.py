import os,sys
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT=os.environ['MANUAL_WEEKLY_ROOT'];assert ROOT.startswith('weekly_report_review:china:')
class Scoped(m.Transport):
 def request(self,base,path,method='GET',body=None,params=None):
  if base==m.WB or (base==m.MS and method!='GET' and not(method=='PUT' and path=='entity/salesreturn/new')):raise m.Stop('Read-only diagnosis')
  return super().request(base,path,method,body,params)
t=Scoped();db=m.Cache(t);w=m.Worker(t,db,{})
plan=db.get(ROOT+'manual_plan:v1');prep=db.get(ROOT+'manual_prepare:v1');result=db.get(ROOT+'documents:v1');assert result['status']=='write_outcome_requires_reconciliation'
out={'at':m.now(),'run_id':os.environ.get('GITHUB_RUN_ID'),'bases':{},'returns_found':[]}
prefix='weekly-china-'+plan['report_ids'][0]+'-'
for uid in dict.fromkeys(x['id'] for x in prep['basis'].values()):
 ext=prefix+'return-'+uid;found=w.ms_rows('entity/salesreturn',{'filter':'externalCode='+ext});out['returns_found'] += found
 d=t.request(m.MS,'entity/demand/'+uid);tmp=t.request(m.MS,'entity/salesreturn/new','PUT',{'demand':m.meta(d)})
 out['bases'][uid]={'demand':{k:d.get(k) for k in ('id','name','rate','vatEnabled','vatIncluded','sum')},'template':tmp}
out['status']='diagnosed';db.put(ROOT+'return_diagnosis:v1',out);print('Return rejection diagnosis saved privately; no accounting changes.')
