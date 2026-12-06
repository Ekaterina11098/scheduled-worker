"""One exact private owner-approved funding and exclusions; no bids/status/TG."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,project,stamp,verify_budgets,valid_deposit_receipt
from ooo_composition_review import observe
ROOT='ooo_agent:owner_apply:2026-12-06:v1'
MH='a7a6718321d16c719dfb413e69f00b24dc6861cd79af26fc28ded309fae7f115'
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or digest(m)!=MH or a.get('manifest_sha256')!=MH or any(a.get(k)is not False for k in('telegram_allowed','bid_changes_allowed','status_changes_allowed')):raise Stop('Exact owner authorization required')
 if len(m['actions'])!=2 or len({x['cid']for x in m['actions']})!=1 or len({x['nm']for x in m['actions']})!=2 or any(x['kind']!='exclude_sku'for x in m['actions'])or len(m['topups'])!=1 or m['topups'][0]['amount_kgs']!=1200 or m['other_changes']:raise Stop('Exact two cuts plus funding only')
 return m
def scope(s,method,path,body,params,ids,cuts,fund):
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,ids))}and body is None:return
 if(method,path)==('GET','/api/advert/v1/config')and body is None and params is None:return
 if(method,path)==('GET','/adv/v1/balance')and body is None and params is None:return
 if(method,path)==('POST','/api/advert/v2/budget')and body=={'advertIds':[fund['cid']]}and params is None:return
 if(method,path)==('PATCH','/adv/v0/auction/nms')and body=={'nms':[{'advert_id':int(k),'nms':v}for k,v in sorted(s['members'].items())]}and params is None:
  actual={(x['advert_id'],n)for x in body['nms']for n in x['nms']['delete']}
  if actual<=cuts and all(x['nms']['add']==[]for x in body['nms']):return
 if(method,path)==('POST','/adv/v1/budget/deposit')and params=={'id':fund['cid']}and isinstance(body,dict)and set(body)=={'sum','type','return'}and body['sum']==fund['amount_kgs']and type(body['type'])is int and body['type']in(0,1)and body['return']is True:return
 raise Stop('Outside exact exclusions/funding; bid/status/other writes forbidden')
def main():
 db=DB();a=db.get(ROOT+':authorization')or{};m=approve(a);fund=m['topups'][0];ids=sorted({x['cid']for x in m['actions']}|{fund['cid']});cuts={(x['cid'],x['nm'])for x in m['actions']};s=db.get(ROOT+':execution')
 if s and s.get('status')=='verified':print('Already verified; never replay');return
 if s and s.get('status')=='attention':raise Stop('Attention retained; read-only reconciliation required')
 if not s:s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':MH,'telegram_calls':0,'model_calls':0,'bid_write_calls':0,'status_write_calls':0};db.once(ROOT+':execution',s)
 def save():
  s['wb_writes']=sum(v.get('status')=='accepted'for v in s['steps'].values());s['funding_calls']=sum(v.get('status')=='accepted'and v.get('path')=='/adv/v1/budget/deposit'for v in s['steps'].values());db.update(ROOT+':execution',s)
 def guard():
  if db.get(ROOT+':authorization')!=a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(a['expires_at']):raise Stop('Approval changed or expired')
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(s,method,path,kw.get('json'),kw.get('params'),ids,cuts,fund)
  if method=='PATCH'or path=='/adv/v1/budget/deposit':guard()
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 while time.time()<deadline:
  try:
   guard()
   if not s.get('before'):
    before=ex.configs(s,save,ids);s.update(ex.prepare(m,before),before=before,baseline_observed_at=stamp());save()
    if s['bids']or s['statuses']or s['adds']:raise Stop('Unexpected nonapproved changes')
   if not s.get('steps')and time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()>1800:
    fresh=ex.configs(s,save,ids)
    if {k:project(v)for k,v in fresh.items()}!={k:project(v)for k,v in s['before'].items()}:raise Stop('Baseline changed during quota wait')
    s['baseline_observed_at']=stamp();save()
   if s['members']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',{'nms':[{'advert_id':int(k),'nms':v}for k,v in sorted(s['members'].items())]},step='two_approved_exclusions')
   ex.fund(s,save,fund,'approved_deposit_1200')
   if not s.get('funding_verified_at'):
    receipt=s['steps']['approved_deposit_1200']
    if receipt['status']!='accepted'or not valid_deposit_receipt(receipt.get('response',{})):raise Stop('Funding receipt needs read-only reconciliation')
    value=ex.call(s,save,'POST','/api/advert/v2/budget',{'advertIds':[fund['cid']]});verify_budgets(value,[fund['cid']]);s.update(funding_after=value,funding_verified_at=stamp());save()
   after=ex.configs(s,save,ids);ex.verify(s,after)
   if any(n['nm_id']==nm for cid,nm in cuts for n in after[str(cid)]['nm_settings']):raise Stop('Excluded member still returned')
   s.update(status='verified',after=after,verified_at=stamp())
   for k in('resume_after','waiting_path','safe_error'):s.pop(k,None)
   save()
   for cid in ids:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Exact funding and two exclusions verified; zero bid/status/TG calls');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':main()

