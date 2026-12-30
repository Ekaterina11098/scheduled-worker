"""Supplement: corrected read-only claims and contact sheets from public card images."""
import os,json,requests,time,base64
from io import BytesIO
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageDraw
BASEKEY='china_agent:owner_noel_buyout_content30:v1'
def run():
 s=requests.Session();sb=os.environ['SUPABASE_URL'].rstrip('/');key=os.environ['SUPABASE_SECRET_KEY'];h={'apikey':key,**({} if (key).startswith("sb_secret_") else {"Authorization": "Bearer " + (key)})}
 r=s.get(sb+'/rest/v1/telegram_api_cache',headers=h,params={'cache_key':'eq.'+BASEKEY,'select':'payload'},timeout=50);r.raise_for_status();d=r.json()[0]['payload'];out={'status':'reading','claims':[],'claim_reads':[],'images':[],'wb_writes':0,'telegram_calls':0}
 def save():
  r=s.post(sb+'/rest/v1/telegram_api_cache?on_conflict=cache_key',headers=dict(h,Prefer='resolution=merge-duplicates,return=minimal'),json={'cache_key':BASEKEY+':supplement','payload':out,'updated_at':datetime.now(timezone.utc).isoformat(),'expires_at':'2026-12-02T00:00:00Z'},timeout=50);r.raise_for_status()
 ids={c['nmID']for c in d['cards']}
 for archive in ['false','true']:
  r=s.get('https://returns-api.wildberries.ru/api/v1/claims',headers={'Authorization':os.environ['WB_TOKEN_3']},params={'is_archive':archive,'limit':200,'offset':0},timeout=50);out['claim_reads'].append(dict(archive=archive,status=r.status_code))
  if r.ok:
   j=r.json();out['claim_reads'][-1].update(total=j.get('total'),count=len(j.get('claims',[])))
   for c in j.get('claims',[]):
    if c.get('nm_id')in ids:out['claims'].append({k:c.get(k)for k in ['id','nm_id','claim_type','status','status_ex','user_comment','wb_comment','dt','created_at','updated_at','photos','video_paths','delivery_dt']})
  else:out['claim_reads'][-1]['error']=r.text[:500]
  time.sleep(3)
 save()
 def fetch(url):
  r=requests.get(url,timeout=30);r.raise_for_status();im=Image.open(BytesIO(r.content)).convert('RGB');im.thumbnail((238,300));return im
 for c in d['cards']:
  with ThreadPoolExecutor(max_workers=4)as pool:ims=list(pool.map(fetch,[p['big']for p in c['photos']]))
  canvas=Image.new('RGB',(1440,((len(ims)+5)//6)*325),'white');draw=ImageDraw.Draw(canvas)
  for i,im in enumerate(ims):
   x=i%6*240;y=i//6*325;canvas.paste(im,(x,y+20));draw.text((x+5,y+3),str(i+1),fill='black')
  b=BytesIO();canvas.save(b,format='JPEG',quality=78);out['images'].append({'article':c['vendorCode'],'base64':base64.b64encode(b.getvalue()).decode(),'bytes':b.tell()});save()
 out.update(status='complete',observed_at=datetime.now(timezone.utc).isoformat());save();print('Six contact sheets and corrected claims read saved privately, expiry2Dec')
if __name__=='__main__':run()
