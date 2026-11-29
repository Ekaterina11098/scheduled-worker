"""One owner-authorized archival operation. No WB/MS/TG libraries or credentials."""
import ast,base64,gzip,hashlib,hmac,json,os,secrets,sqlite3,tempfile,time,threading
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from pathlib import Path
import requests
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ARCHIVE='cny-migration-20261129-v1'
BUCKET='owner-cny-migration-archive'
PREFIX='ms_currency_cny_migration:'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def b64(v):return base64.b64encode(v).decode()
def unb64(v):return base64.b64decode(v,validate=True)
def root_hash(pairs):return sha('\n'.join(k+':'+v for k,v in sorted(pairs)).encode())
def wrapping_key(secret):return hmac.new(secret.encode(),('veschi:archive-wrap:v1:'+ARCHIVE).encode(),hashlib.sha256).digest()
def seal_keys(key,secret,public):
 nonce=secrets.token_bytes(12)
 return dict(format='cny-archive-keys-v1',archive_id=ARCHIVE,nonce=b64(nonce),
  recovery_wrapped=b64(AESGCM(wrapping_key(secret)).encrypt(nonce,key,ARCHIVE.encode())),
  owner_wrapped=b64(public.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))),
  owner_public_sha256=sha(public.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)))
def recover_keys(envelope,secret):
 if envelope.get('archive_id')!=ARCHIVE or envelope.get('format')!='cny-archive-keys-v1':raise ValueError('Key scope')
 return AESGCM(wrapping_key(secret)).decrypt(unb64(envelope['nonce']),unb64(envelope['recovery_wrapped']),ARCHIVE.encode())
def encrypt(raw,key,name):
 nonce=secrets.token_bytes(12)
 return b'CNYARCH1'+nonce+AESGCM(key).encrypt(nonce,gzip.compress(raw,mtime=0),(ARCHIVE+':'+name).encode())
def decrypt(blob,key,name):
 if blob[:8]!=b'CNYARCH1':raise ValueError('Archive format')
 return gzip.decompress(AESGCM(key).decrypt(blob[8:20],blob[20:],(ARCHIVE+':'+name).encode()))
def validate_record(raw,expected):
 if sha(raw.encode())!=expected:raise ValueError('Record checksum mismatch')
 value=json.loads(raw)
 if set(value)!={'cache_key','payload','updated_at','expires_at'} or not value['cache_key'].startswith(PREFIX):raise ValueError('Record scope mismatch')
 return value

class Store:
 def __init__(self):
  self.base=os.environ['SUPABASE_URL'].rstrip('/');self.secret=os.environ['SUPABASE_SECRET_KEY']
  if self.base!='https://abxgjoqlddhtcmjcjwxw.supabase.co':raise ValueError('Wrong project')
  self.local=threading.local()
  self.out=Path(os.environ['RUNNER_TEMP'])/'cny-encrypted-archive';self.out.mkdir(exist_ok=True)
 def request(self,method,path,**kw):
  if not(path.startswith('/storage/v1/') or path=='/rest/v1/rpc/cny_archive29'):raise ValueError('Non-archive destination denied')
  # No business hosts exist in this transport. Safe GET and idempotent RPC/storage
  # operations reconcile retries against immutable objects / exact row hashes.
  if not hasattr(self.local,'session'):
   self.local.session=requests.Session()
   self.local.session.headers.update(apikey=self.secret,Authorization='Bearer '+self.secret)
  for attempt in range(4):
   try:
    r=self.local.session.request(method,self.base+path,timeout=120,**kw)
    if (r.status_code==429 or r.status_code>=500) and attempt<3:time.sleep(2*(attempt+1));continue
    return r
   except requests.RequestException:
    if attempt==3:raise RuntimeError('Archive transport unavailable') from None
    time.sleep(2*(attempt+1))
 def rpc(self,op,args=None):
  r=self.request('POST','/rest/v1/rpc/cny_archive29',json=dict(op=op,args=args or{}))
  if not r.ok:raise RuntimeError('Archive RPC '+op+' HTTP '+str(r.status_code))
  return r.json()
 def bucket(self):
  path='/storage/v1/bucket/'+BUCKET;r=self.request('GET',path)
  if r.status_code in (400,404):
   created=self.request('POST','/storage/v1/bucket',json=dict(id=BUCKET,name=BUCKET,public=False,file_size_limit=52428800,allowed_mime_types=['application/octet-stream']))
   if not created.ok and created.status_code not in (400,409):raise RuntimeError('Private bucket creation failed')
   r=self.request('GET',path)
  if not r.ok or r.json().get('public')is not False:raise ValueError('Private bucket required')
 def get(self,name,missing=False):
  r=self.request('GET','/storage/v1/object/authenticated/'+BUCKET+'/'+name)
  if missing and r.status_code in (400,404):return None
  if not r.ok:raise RuntimeError('Archive object read HTTP '+str(r.status_code))
  return r.content
 def put(self,name,blob):
  old=self.get(name,True)
  if old is None:
   r=self.request('POST','/storage/v1/object/'+BUCKET+'/'+name,data=blob,headers={'Content-Type':'application/octet-stream','x-upsert':'false'})
   if not r.ok and r.status_code not in (400,409):raise RuntimeError('Archive object upload HTTP '+str(r.status_code))
   old=self.get(name)
  if old!=blob:raise ValueError('Immutable external object mismatch')
  local=self.out/Path(name).name;local.write_bytes(old)
  return sha(old)
 def checkpoint(self,value):
  # Keep progress in Actions logs as counts only; no source documents or secrets.
  print(json.dumps(value),flush=True)

def fetched_parts(store,parts):
 # At most two read-only object downloads in flight; source export remains serial.
 with ThreadPoolExecutor(max_workers=2)as pool:
  iterator=iter(parts);pending=deque()
  def submit():
   part=next(iterator,None)
   if part is None:return
   if not part['name'].startswith(ARCHIVE+'/part-')or '..'in part['name']:raise ValueError('Object scope')
   pending.append((part,pool.submit(store.get,part['name'])))
  submit();submit()
  while pending:
   part,future=pending.popleft()
   yield part,future.result()
   submit()

def export(store,key):
 after='';parts=[];pairs=[];index=0
 # Resume immutable registered chunks, not source document reads or old actions.
 for part,blob in fetched_parts(store,store.rpc('inventory')):
  if part['name']!=ARCHIVE+'/part-'+str(index).zfill(5)+'.aes':raise ValueError('Resume sequence gap')
  if sha(blob)!=part['sha256']:raise ValueError('Resume object checksum')
  plain=decrypt(blob,key,part['name']);raws=plain.decode().split('\n')
  if raws[-1]!='' or len(raws)-1!=len(part['rows']):raise ValueError('Resume chunk composition')
  for raw,meta in zip(raws[:-1],part['rows']):
   value=validate_record(raw,meta['sha256'])
   if value['cache_key']!=meta['key']or meta['key']<=after:raise ValueError('Resume order')
   after=meta['key'];pairs.append((after,meta['sha256']))
  part['plain_sha256']=sha(plain);parts.append(part);index+=1
  (store.out/Path(part['name']).name).write_bytes(blob)
 store.checkpoint(dict(stage='resumed',rows=len(pairs),parts=index))
 while True:
  page=store.rpc('page',dict(after=after,limit=25))
  if not page:break
  for row in page:
   value=validate_record(row['record'],row['sha256'])
   if value['cache_key']!=row['key'] or row['key']<=after:raise ValueError('Export ordering')
  plain=('\n'.join(r['record']for r in page)+'\n').encode()
  name=ARCHIVE+'/part-'+str(index).zfill(5)+'.aes'
  existing=store.get(name,True)
  blob=existing if existing is not None else encrypt(plain,key,name)
  if decrypt(blob,key,name)!=plain:raise ValueError('Existing chunk differs from frozen source')
  blobsha=store.put(name,blob)
  rows=[dict(key=r['key'],sha256=r['sha256'])for r in page]
  store.rpc('register',dict(object=name,sha256=blobsha,rows=rows))
  parts.append(dict(name=name,sha256=blobsha,plain_sha256=sha(plain),rows=rows))
  pairs.extend((r['key'],r['sha256'])for r in page);after=page[-1]['key'];index+=1
  if index%10==0:store.checkpoint(dict(stage='export',rows=len(pairs),parts=index))
 return dict(format='cny-migration-full-archive-v1',archive_id=ARCHIVE,rows=len(pairs),root_sha256=root_hash(pairs),parts=parts)

def restore_test(store,key,manifest):
 # Fresh download of every immutable object; recover exact original JSON text
 # into an isolated local SQL database, never into the production cache.
 fd,path=tempfile.mkstemp(suffix='.sqlite',prefix='cny-restore-',dir=os.environ.get('RUNNER_TEMP'));os.close(fd);os.chmod(path,0o600)
 con=None
 try:
  con=sqlite3.connect(path);con.execute('CREATE TABLE restored(cache_key TEXT PRIMARY KEY,record TEXT NOT NULL,row_sha TEXT NOT NULL)')
  for index,(part,blob) in enumerate(fetched_parts(store,manifest['parts'])):
   if sha(blob)!=part['sha256']:raise ValueError('Downloaded object checksum')
   plain=decrypt(blob,key,part['name'])
   if sha(plain)!=part['plain_sha256']:raise ValueError('Restored chunk checksum')
   raws=plain.decode().split('\n')
   if raws[-1]!='':raise ValueError('Chunk delimiter')
   raws=raws[:-1]
   if len(raws)!=len(part['rows']):raise ValueError('Restored chunk count')
   for raw,meta in zip(raws,part['rows']):
    value=validate_record(raw,meta['sha256'])
    if value['cache_key']!=meta['key']:raise ValueError('Restored identity')
    con.execute('INSERT INTO restored VALUES(?,?,?)',(meta['key'],raw,meta['sha256']))
   con.commit()
   if index%10==0:store.checkpoint(dict(stage='restore',parts=index+1))
  if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Isolated restore integrity')
  pairs=[]
  for name,raw,recordsha in con.execute('SELECT cache_key,record,row_sha FROM restored ORDER BY cache_key COLLATE BINARY'):
   validate_record(raw,recordsha);pairs.append((name,recordsha))
  if len(pairs)!=manifest['rows']or root_hash(pairs)!=manifest['root_sha256']:raise ValueError('Full restored manifest mismatch')
  return dict(restored_count=len(pairs),root_sha256=root_hash(pairs),integrity_check='ok',all_downloaded=True,keys_recovered=True)
 finally:
  if con:con.close()
  Path(path).unlink(missing_ok=True)

def main():
 store=Store();status=store.rpc('freeze')
 if status['status']=='complete':store.checkpoint(dict(stage='already_complete',proof=status['proof']));return
 store.bucket()
 module=ast.parse(Path('stock_deploy_support.py').read_text())
 pem=next(ast.literal_eval(n.value)for n in module.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='OWNER_PUBLIC'for t in n.targets))
 public=serialization.load_pem_public_key(pem.encode());keysname=ARCHIVE+'/keys.json'
 envelope=store.get(keysname,True)
 if envelope is None:envelope=dump(seal_keys(secrets.token_bytes(32),store.secret,public))
 store.put(keysname,envelope);key=recover_keys(json.loads(store.get(keysname)),store.secret)
 manifestname=ARCHIVE+'/manifest.aes'
 if status['status']=='frozen':
  manifest=export(store,key)
  if manifest['rows']!=status['source_count']:raise ValueError('Complete source count required')
  old=store.get(manifestname,True);blob=old if old is not None else encrypt(dump(manifest),key,manifestname)
  if decrypt(blob,key,manifestname)!=dump(manifest):raise ValueError('Immutable manifest differs')
  manifestsha=store.put(manifestname,blob)
  # Read the manifest and key envelope back independently before restoring.
  restoredkey=recover_keys(json.loads(store.get(keysname)),store.secret)
  downloaded=json.loads(decrypt(store.get(manifestname),restoredkey,manifestname))
  proof=restore_test(store,restoredkey,downloaded)
  proof.update(bucket=BUCKET,manifest_object=manifestname,manifest_cipher_sha256=manifestsha,key_object=keysname,parts=len(manifest['parts']),key_owner_fingerprint=json.loads(envelope)['owner_public_sha256'])
  store.rpc('verify',proof);store.checkpoint(dict(stage='restore_verified',rows=manifest['rows'],root_sha256=manifest['root_sha256']))
 # No source payload is pruned until the entire downloaded archive restores.
 while True:
  result=store.rpc('prune');store.checkpoint(dict(stage='prune',**result))
  if result.get('remaining',0)==0:break
  time.sleep(.15)
 final=store.rpc('finish');(store.out/'receipt.json').write_bytes(dump(final))
 store.checkpoint(dict(stage='complete',proof=final['proof'],wb_writes=0,ms_writes=0))

if __name__=='__main__':main()

