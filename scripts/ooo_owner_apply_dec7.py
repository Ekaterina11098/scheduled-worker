"""One exact private owner growth package; additions confirmed before last-member cut."""
import copy,datetime,hashlib,json,os,time,requests
from ooo_report_executor import DB as BaseDB,Executor,Stop,Deferred,validate,project,stamp
from ooo_composition_review import observe
ROOT='ooo_agent:owner_apply:2026-12-07:v1'
MH='658fd3670cee1fc50a4c24c68c6948179d16cc22e1f82a1e190431a1735aa01f'
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
class DB(BaseDB):
 def allowed(self,key):
  if key.startswith(ROOT+':')or key.startswith('ooo_agent:campaign_composition:v1:'):return
  super().allowed(key)
def approve(a):
 m=a['manifest'];validate(m)
 if a.get('status')!='approved'or digest(m)!=MH or a.get('manifest_sha256')!=MH or any(a.get(k)is not False for k in('telegram_allowed','funding_allowed','status_changes_allowed'))or a.get('stock_check_required')is not True or m['topups']or m['other_changes']:raise Stop('Exact owner approval required')
 if len(m['actions'])!=6 or len([x for x in m['actions']if x['kind']=='add_sku'])!=3 or len([x for x in m['actions']if x['kind']=='exclude_sku'])!=2 or len([x for x in m['actions']if x['kind']=='raise_bid'])!=1:raise Stop('Exact growth scope differs')
 return m
def member_body(s,phase):
 key='add'if phase=='add'else'delete'
 return {'nms':[{'advert_id':int(cid),'nms':{'add':v['add']if key=='add'else[],'delete':v['delete']if key=='delete'else[]}}for cid,v in sorted(s['members'].items())if v[key]]}
def scope(s,method,path,body,params,ids):
 if(method,path)==('GET','/api/advert/v2/adverts')and params=={'ids':','.join(map(str,ids))}and body is None:return
 if(method,path)==('PATCH','/adv/v0/auction/nms')and params is None and body in(member_body(s,'add'),member_body(s,'delete')):return
 if(method,path)==('PATCH','/api/advert/v1/bids')and params is None and body=={'bids':[{'advert_id':int(k),'nm_bids':v}for k,v in sorted(s['bids'].items())]}:return
 raise Stop('Outside exact additions/exclusions/bids; funding/status/other writes forbidden')
def stock_rows(value,actions):
 expected={x['nm']:x['article']for x in actions if x['kind']=='add_sku'};rows=value['data']['products']
 if len(rows)!=len(expected)or {r['product']['nmId']for r in rows}!=set(expected):raise Stop('Live stock read coverage incomplete')
 out={}
 for r in rows:
  p=r['product'];v=p['stocks'];wb=v.get('wb');mp=v.get('mp')
  if type(wb)is not int or type(mp)is not int or min(wb,mp)<0 or wb+mp<1:raise Stop('No confirmed stock for new SKU')
  if p.get('subjectId')!=50 or p['vendorCode']!=expected[p['nmId']]:raise Stop('Approved article/category mismatch')
  out[str(p['nmId'])]={'article':p['vendorCode'],'wb':wb,'fbs_reported_by_wb':mp}
 return out
def added_confirmed(s):
 wanted={(int(cid),nm)for cid,nms in s['adds'].items()for nm in nms}
 if not wanted:return
 receipt=s['steps'].get('approved_additions',{})
 actual={(x['advert_id'],nm)for x in receipt.get('response',{}).get('nms',[])for nm in x['nms']['added']}
 if receipt.get('status')!='accepted'or actual!=wanted:raise Stop('Additions receipt incomplete; last-member exclusion forbidden')
def main():
 db=DB();a=db.get(ROOT+':authorization')or{};m=approve(a);ids=sorted({x['cid']for x in m['actions']});new_ids={x['nm']for x in m['actions']if x['kind']=='add_sku'};s=db.get(ROOT+':execution')
 if s and s.get('status')=='verified':print('Already verified; never replay');return
 if s and s.get('status')=='attention':raise Stop('Attention retained; read-only reconciliation required')
 if not s:s={'status':'preflight','steps':{},'started_at':stamp(),'run_id':os.environ['GITHUB_RUN_ID'],'manifest_sha256':MH,'funding_calls':0,'status_write_calls':0,'telegram_calls':0,'model_calls':0};db.once(ROOT+':execution',s)
 def save():
  s['wb_writes']=sum(v.get('status')=='accepted'for v in s['steps'].values());db.update(ROOT+':execution',s)
 def guard():
  if db.get(ROOT+':authorization')!=a or datetime.datetime.now(datetime.timezone.utc)>=datetime.datetime.fromisoformat(a['expires_at']):raise Stop('Approval changed or expired')
 def request(method,url,**kw):
  path=url.removeprefix('https://advert-api.wildberries.ru');scope(s,method,path,kw.get('json'),kw.get('params'),ids)
  if method=='PATCH':guard()
  if method=='PATCH'and path=='/adv/v0/auction/nms'and kw.get('json')==member_body(s,'delete'):added_confirmed(s)
  return requests.request(method,url,**kw)
 ex=Executor(db=db,token=os.environ['WB_TOKEN_1'],request=request);ex.identity();deadline=time.time()+130*60
 def stocks():
  host='seller-analytics-api.wildberries.ru';path='/api/analytics/v3/sales-funnel/products';key='wb-pause:'+hashlib.sha256((ex.token+host+path).encode()).hexdigest();until=float((db.get(key)or{}).get('until',0))
  if until>time.time():s.update(resume_after=until,waiting_path=path);save();raise Deferred()
  today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date();yesterday=today-datetime.timedelta(days=1)
  body={'selectedPeriod':{'start':str(today),'end':str(today)},'pastPeriod':{'start':str(yesterday),'end':str(yesterday)},'nmIds':sorted(new_ids),'skipDeletedNm':False,'limit':1000,'offset':0}
  r=requests.post('https://'+host+path,json=body,headers={'Authorization':ex.token},timeout=(10,90),allow_redirects=False)
  raw=r.headers.get('Retry-After')or r.headers.get('X-Ratelimit-Retry')or r.headers.get('X-Ratelimit-Reset')
  try:delay=float(raw or 0)
  except ValueError:delay=60
  if delay>time.time()-86400:delay=max(0,delay-time.time())
  if r.status_code==429 or(r.headers.get('X-Ratelimit-Remaining')=='0'and delay>0):db.put(key,{'until':max(until,time.time()+max(delay,60)+3),'basis':'provider_header'})
  if r.status_code==429:s.update(resume_after=time.time()+max(delay,60)+3,waiting_path=path);save();raise Deferred()
  if r.status_code!=200:raise Stop('Stock read rejected HTTP'+str(r.status_code))
  s.update(stock_before=stock_rows(r.json(),m['actions']),stock_observed_at=stamp());save()
 while time.time()<deadline:
  try:
   guard()
   if not s.get('steps')or all(v.get('status')=='rejected_429'for v in s['steps'].values()):
    if not s.get('stock_observed_at')or time.time()-datetime.datetime.fromisoformat(s['stock_observed_at']).timestamp()>900:stocks()
    if not s.get('before')or time.time()-datetime.datetime.fromisoformat(s['baseline_observed_at']).timestamp()>900:
     before=ex.configs(s,save,ids);prepared=ex.prepare(m,before)
     if prepared['statuses']:raise Stop('Unexpected status mutation')
     s.update(prepared,before=before,baseline_observed_at=stamp());save()
   adds=member_body(s,'add')
   if adds['nms']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',adds,step='approved_additions')
   added_confirmed(s)
   if s['bids']:ex.call(s,save,'PATCH','/api/advert/v1/bids',{'bids':[{'advert_id':int(k),'nm_bids':v}for k,v in sorted(s['bids'].items())]},step='approved_bids')
   cuts=member_body(s,'delete')
   if cuts['nms']:ex.call(s,save,'PATCH','/adv/v0/auction/nms',cuts,step='approved_exclusions_after_additions')
   after=ex.configs(s,save,ids);ex.verify(s,after)
   for action in m['actions']:
    c=after[str(action['cid'])];nm=action['nm'];row=next((x for x in c['nm_settings']if x['nm_id']==nm),None)
    if action['kind']=='exclude_sku':
     if row is not None:raise Stop('Excluded SKU still returned')
    elif row is None or row['bids_kopecks'][action['placement']]!=action['to_minor']or not c['settings']['placements'][action['placement']]:raise Stop('Approved member/placement/bid differs')
   s.update(status='verified',after=after,verified_at=stamp())
   for k in('resume_after','waiting_path','safe_error'):s.pop(k,None)
   save()
   for cid in ids:
    key='ooo_agent:campaign_composition:v1:'+str(cid);db.put(key,observe(db.get(key),after[str(cid)],s['verified_at']))
   print('Exact owner growth package verified; additions precede last-member cut; no funding/status/TG');return
  except Deferred:
   s['status']='waiting_shared_quota';save();until=max(float(s.get('resume_after',0)),time.time()+5)
   while time.time()<until:
    if time.time()>deadline:raise Stop('Window elapsed; durable receipts retained')
    time.sleep(min(30,max(.1,until-time.time())))
  except Exception as err:
   s.update(status='attention',safe_error=str(err)if isinstance(err,Stop)else type(err).__name__);save();raise
 raise Stop('Window elapsed; durable receipts retained')
if __name__=='__main__':main()

