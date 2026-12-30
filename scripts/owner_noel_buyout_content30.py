"""Read-only six Noel cards, feedback and available return claims; no marketplace edits or messages."""
import os,json,time,requests
from datetime import datetime,timezone
KEY='china_agent:owner_noel_buyout_content30:v1'
IDS={1473243910:'58-NoelBag-brown',1473243911:'59-NoelBag-grey',1473243906:'51-NoelBag-green',1473243902:'531-NoelBag-grey',1473243827:'56-NoelBag-cream',1473243894:'044-NoelBag-black'}
def now():return datetime.now(timezone.utc).isoformat()
def run():
 s=requests.Session();token=os.environ['WB_TOKEN_3'];sb=os.environ['SUPABASE_URL'].rstrip('/');secret=os.environ['SUPABASE_SECRET_KEY'];sh={'apikey':secret,**({} if (secret).startswith("sb_secret_") else {"Authorization": "Bearer " + (secret)})};wh={'Authorization':token}
 o=dict(status='reading',started_at=now(),cards=[],reviews={},claims=[],errors=[],wb_writes=0,telegram_calls=0)
 def save():
  r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(sh,Prefer='resolution=merge-duplicates,return=minimal'),json={'cache_key':KEY,'payload':o,'updated_at':now(),'expires_at':'2036-11-30T00:00:00Z'},timeout=50);r.raise_for_status()
 save();cursor={'limit':100}
 for _ in range(12):
  r=s.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers=wh,json={'settings':{'sort':{'ascending':False},'cursor':cursor,'filter':{'withPhoto':-1}}},timeout=50);r.raise_for_status();j=r.json();assert not j.get('error')
  for c in j.get('cards',[]):
   if c.get('nmID')in IDS:
    assert c['vendorCode']==IDS[c['nmID']]
    o['cards'].append({k:c.get(k)for k in ['nmID','imtID','vendorCode','title','description','dimensions','characteristics','photos','video','subjectID']})
  cur=j.get('cursor')or{}
  if cur.get('total',len(j.get('cards',[])))<100:break
  cursor=dict(limit=100,updatedAt=cur['updatedAt'],nmID=cur['nmID'])
 assert len(o['cards'])==6;save()
 for nm in IDS:
  seen={};coverage=[]
  for path,extra in [('/api/v1/feedbacks',{'isAnswered':'false'}),('/api/v1/feedbacks',{'isAnswered':'true'}),('/api/v1/feedbacks/archive',{})]:
   time.sleep(.4)
   r=s.get('https://feedbacks-api.wildberries.ru'+path,headers=wh,params=dict(nmId=nm,take=1000,skip=0,order='dateDesc',**extra),timeout=50)
   if not r.ok:o['errors'].append(dict(nm=nm,path=path,status=r.status_code));continue
   j=r.json()
   if j.get('error'):o['errors'].append(dict(nm=nm,path=path,error=j.get('errorText')));continue
   fs=(j.get('data')or{}).get('feedbacks',[]);coverage.append(dict(path=path,answered=extra.get('isAnswered'),count=len(fs),truncated=len(fs)>=1000))
   for f in fs:
    pd=f.get('productDetails')or{}
    if pd.get('nmId')!=nm:continue
    q={k:f.get(k)for k in ['id','text','pros','cons','productValuation','createdDate','orderStatus','photoLinks','supplierProductValuation','supplierFeedbackValuation','tags']}
    q['productDetails']={k:pd.get(k)for k in ['nmId','imtId','supplierArticle','productName','size']}
    seen[f['id']]=q
  o['reviews'][str(nm)]={'article':IDS[nm],'coverage':coverage,'rows':list(seen.values())};save()
 for archive in ['false','true']:
  r=s.get('https://returns-api.wildberries.ru/api/v1/claims',headers=wh,params={'is_archive':archive,'limit':1000,'offset':0},timeout=50)
  if not r.ok:o['errors'].append(dict(path='claims',archive=archive,status=r.status_code));save();continue
  j=r.json();claims=j.get('claims')or(j.get('data')or{}).get('claims',[])
  if not isinstance(claims,list):o['errors'].append(dict(path='claims',error='unexpected shape'));continue
  o.setdefault('claims_coverage',[]).append(dict(archive=archive,count=len(claims),truncated=len(claims)>=1000))
  for c in claims:
   if (c.get('nm_id')or c.get('nmId'))in IDS:
    o['claims'].append({k:v for k,v in c.items()if k in ['id','nm_id','nmId','imt_name','subject_name','description','reason','status','claim_status','dt','created_at','updated_at','photos','video_paths','seller_comment','user_comment','product_size']})
  save()
 o.update(status='complete',observed_at=now());save();print('Saved six-card review inputs; no changes',len(o['cards']),sum(len(v['rows'])for v in o['reviews'].values()))
if __name__=='__main__':run()
