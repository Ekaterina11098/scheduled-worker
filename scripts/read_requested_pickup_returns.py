"""Read seller return reports only; retain address-matching records privately."""
import sys,os,json,gzip,urllib.request,urllib.error,urllib.parse,time,datetime as dt,concurrent.futures,collections,re
sys.path.insert(0,'scripts')
import fbs_document_chain as m
ROOT=os.environ['PICKUP_REVIEW_ROOT'];assert ROOT.startswith('return_pickup_review:') and ROOT.endswith(':')
def dbnew():return m.Cache(m.Transport())
cfg=dbnew().get(ROOT+'request:v1');assert cfg['status']=='authorized_read_only' and cfg['wb_writes'] is False
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise RuntimeError('Redirect blocked')
def candidate(address):
 words=re.findall(r'[а-яё0-9]+',str(address).casefold().replace('ё','е'))
 return 'киров' in words and 'люксембург' in words
def readcab(cab):
 db=dbnew();token=os.environ['WB_TOKEN_'+{'ip':'2','ooo':'1','china':'3'}[cab]]
 opener=urllib.request.build_opener(NoRedirect);previous=db.get(ROOT+cab+':source:v1') or {}
 if previous.get('status')=='complete':return {'cabinet':cab,'status':'complete'}
 out=previous or {'cabinet':cab,'started_at':m.now(),'reports':{},'address_candidates':{},'page_keys':[]}
 next_at=0
 if previous.get('http')==429:
  rh={k.lower():v for k,v in previous.get('rate_headers',{}).items()};retry=max(float(rh.get('x-ratelimit-retry',0)),float(rh.get('x-ratelimit-reset',0)))
  next_at=m.stamp(previous['at']).timestamp()+retry+5
 out.update(status='reading',run_id=os.environ.get('GITHUB_RUN_ID'))
 def save():db.put(ROOT+cab+':source:v1',out)
 def progress(stage,**extra):db.put(ROOT+cab+':progress:v1',{'at':m.now(),'stage':stage,**extra,'run_id':os.environ.get('GITHUB_RUN_ID')})
 save()
 try:
  for typ in cfg['statuses']:
   if out.get('reports',{}).get(typ,{}).get('complete'):continue
   offset=0;total=None;matches=[];byaddress=collections.Counter();page_number=0
   while True:
    delay=next_at-time.time()
    if delay>0:
     progress('respecting_api_limit',seconds_remaining=int(delay)+1,report=typ,offset=offset)
     while next_at>time.time():time.sleep(min(20,next_at-time.time()))
    progress('reading_'+typ,offset=offset,total=total)
    params={'dateFrom':cfg['read_from'],'dateTo':cfg['read_to'],'status':typ,'limit':1000,'offset':offset}
    url='https://seller-analytics-api.wildberries.ru/api/analytics/v1/item-returns?'+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={'Authorization':token,'Accept':'application/json','Accept-Encoding':'gzip'})
    try:
     with opener.open(req,timeout=90) as response:
      raw=response.read();http=response.status;headers={k.lower():v for k,v in response.headers.items() if k.lower().startswith(('x-ratelimit','retry-after'))}
      if response.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
      data=json.loads(raw) if raw else {'count':0,'report':[]}
    except urllib.error.HTTPError as error:
     out.update(status='source_error',http=error.code,failed_status=typ,failed_offset=offset,at=m.now(),rate_headers={k:v for k,v in error.headers.items() if k.lower().startswith(('x-ratelimit','retry-after'))});save();progress('source_error',http=error.code,report=typ,offset=offset);return {'cabinet':cab,'status':'source_error'}
    assert http in (200,204) and isinstance(data.get('report'),list) and isinstance(data.get('count'),int),'Unexpected report schema'
    page=data['report'];count=data['count']
    if total is None:total=count
    assert count==total,'Report changed during pagination; refresh required'
    selected=[r for r in page if candidate(r.get('dstOfficeAddress'))]
    for r in selected:byaddress[r.get('dstOfficeAddress','')]+=1
    matches+=selected;key=ROOT+cab+':'+typ+':page:'+str(page_number)
    db.put(key,{'at':m.now(),'request':params,'http':http,'count':count,'page_rows':len(page),'matching_rows':selected,'rate_headers':headers})
    out['page_keys'].append(key);offset+=len(page);page_number+=1;out['reports'][typ]={'count':total,'fetched':offset,'matching_count':len(matches),'complete':offset==total,'pages':page_number,'status_counts':dict(collections.Counter(str(r.get('returnStatus')) for r in matches)),'rate_headers':headers};save()
    remaining=float(headers.get('x-ratelimit-remaining','0') or 0)
    reset=float(headers.get('x-ratelimit-reset','60') or 60)
    if reset>time.time()-86400:reset=max(0,reset-time.time())
    interval=1805 if cab in ('ip','ooo') and headers.get('x-ratelimit-limit')=='1' else max(reset,1)+1
    next_at=time.time()+(1 if remaining>0 else interval)
    if offset==total:break
    assert page and offset<total and page_number<300,'Incomplete or oversized report'
   out['address_candidates'][typ]=dict(byaddress)
  out.update(status='complete',completed_at=m.now());save();progress('complete');return {'cabinet':cab,'status':'complete'}
 except Exception as e:
  out.update(status='error',error_type=type(e).__name__,error=str(e),at=m.now());save();progress('error',error_type=type(e).__name__);return {'cabinet':cab,'status':'error'}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 results=list(pool.map(readcab,cfg['cabinets']))
dbnew().put(ROOT+'read_result:v1',{'at':m.now(),'results':results,'status':'complete' if all(x['status']=='complete' for x in results) else 'incomplete'})
print('Requested return report read finished; private source records retained.')
