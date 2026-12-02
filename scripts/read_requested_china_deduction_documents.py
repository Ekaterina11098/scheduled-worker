import os,sys,json,datetime as dt,urllib.request,urllib.error,gzip,base64,io,zipfile,shutil,tempfile,subprocess
sys.path.insert(0,'scripts')
import fbs_document_chain as m
db=m.Cache(m.Transport());ROOT=os.environ['DEDUCTION_ROOT'];assert ROOT.startswith('wb_deductions:china:')
cfg=db.get(ROOT+'request:v1');assert cfg['authorized_read_only']
source=db.get(ROOT+'documents_list:v1');assert source['status']=='complete'
selected=[d for d in source['response']['data']['documents'] if (d['category']=='УПД' and any(date in d['name'] for date in cfg['document_dates'])) or d['serviceName']=='weekly-implementation-report-'+cfg['report_id']]
assert 1<=len(selected)<=50
now=dt.datetime.now(dt.timezone.utc);access_key='weekly_report_review:china:documents_batch_download_access:v1';access=db.get(access_key) or {}
if access.get('next_allowed_at') and m.stamp(access['next_allowed_at'])>now:
 db.put(ROOT+'download:v1',{'status':'cooldown','next_allowed_at':access['next_allowed_at']});sys.exit(0)
old=db.get(ROOT+'download:v1') or {}
if old.get('status')=='complete':print('Private source already retained.');sys.exit(0)
body={'params':[{'serviceName':d['serviceName'],'extension':'zip'} for d in selected]}
assert all('zip' in d['extensions'] for d in selected)
db.put(access_key,{'status':'requesting','at':m.now(),'next_allowed_at':(now+dt.timedelta(days=1,seconds=5)).isoformat()})
db.put(ROOT+'progress:v1',{'stage':'reading_supporting_documents','at':m.now(),'run_id':os.environ.get('GITHUB_RUN_ID')})
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise RuntimeError('Redirect blocked')
try:
 req=urllib.request.Request('https://documents-api.wildberries.ru/api/v1/documents/download/all',data=json.dumps(body).encode(),method='POST',headers={'Authorization':os.environ['WB_TOKEN_3'],'Content-Type':'application/json','Accept-Encoding':'gzip'})
 with urllib.request.build_opener(NoRedirect).open(req,timeout=120) as response:
  raw=response.read()
  if response.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
  data=json.loads(raw)['data']
 db.put(ROOT+'download_response:v1',data)
 out={'status':'extracting','at':m.now(),'selected':selected,'files':[]}
 def readzip(raw,parent='',depth=0):
  assert depth<5
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   assert sum(x.file_size for x in z.infolist())<50_000_000
   for info in z.infolist():
    if info.is_dir():continue
    value=z.read(info);name=parent+'/'+info.filename
    if info.filename.lower().endswith('.zip'):
     readzip(value,name,depth+1);continue
    if info.filename.lower().endswith(('.sig','.p7s')):continue
    entry={'name':name,'bytes':len(value),'base64':base64.b64encode(value).decode()}
    if info.filename.lower().endswith('.xml'):
     try:entry['text']=value.decode('utf-8-sig')
     except UnicodeDecodeError:entry['text']=value.decode('windows-1251')
    elif info.filename.lower().endswith('.pdf') and shutil.which('pdftotext'):
     with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
      f.write(value);f.flush();entry['text']=subprocess.check_output(['pdftotext','-layout',f.name,'-'],timeout=60).decode()
    out['files'].append(entry)
 readzip(base64.b64decode(data['document']))
 out['status']='complete';out['completed_at']=m.now();db.put(ROOT+'download:v1',out)
 db.put(ROOT+'progress:v1',{'stage':'documents_read','at':m.now()});print('Requested supporting documents retained privately.')
except urllib.error.HTTPError as e:
 db.put(ROOT+'download:v1',{'status':'source_error','http':e.code,'at':m.now()});print('Supporting documents unavailable; private status retained.')
