import sys,time,json,tempfile,os,resource,contextlib,io
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parent/'review-approval-preparation'))
import psycopg,review_handler_backup as b
import review_approval_backup as baseline
from review_telegram_approval import Repository
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
class Meter:
 def __init__(self,c):self.c=c;self.bytes=0;self.queries=0
 def transaction(self):return self.c.transaction()
 def execute(self,q,args=()):
  cur=self.c.execute(q,args);self.queries+=1;m=self
  class R:
   def fetchall(s):
    rows=cur.fetchall();m.bytes+=sum(len(json.dumps(r,default=str).encode()) for r in rows);return rows
   def fetchone(s):return s.fetchall()[0]
  return R()
phase=sys.argv[1];c=psycopg.connect('host=127.0.0.1 port=55439 user=isolated_test dbname=postgres',autocommit=True)
if phase=='setup':
 c.execute('drop schema if exists review_approval cascade');Repository(c,postgres=True).setup()
 for t in b.TABLES:
  c.execute('insert into review_approval.'+t+" select i::text,json_build_object('data',repeat('synthetic-',400))::text from generate_series(1,1200) i")
 c.execute('create table review_approval.source_cache(cache_key text primary key,payload jsonb,updated_at timestamptz)')
 c.execute("insert into review_approval.source_cache select 'reviews:'||i,jsonb_build_object('data',repeat('synthetic-',400)),null from generate_series(1,1200) i")
 c.execute('create table review_approval.source_journal(feedback_id text primary key,state text,error text)')
 c.execute("insert into review_approval.source_journal select i::text,'done',null from generate_series(1,1200) i")
 key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 Path('benchmark-public.pem').write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo));sys.exit()
m=Meter(c);r=SimpleNamespace(pg=True,conn=m,execute=lambda q,args=():m.execute(q.replace('{p}','review_approval.'),args))
start=time.perf_counter();cpu=time.process_time();before=resource.getrusage(resource.RUSAGE_SELF)
os.environ['REVIEW_HANDLER_CACHE_ROOT']='benchmark-cache'
h=b.HandlerBackup(r,b'synthetic','p','approval',['token_1']) if phase not in ('full','current') else None
pub=Path('benchmark-public.pem').read_bytes();target=Path('benchmark-artifact.json')
current=baseline.IncrementalSnapshot(r)
with contextlib.redirect_stdout(io.StringIO()):
 for i in range(8):
  if phase=='full':b.atomic_write(target,json.dumps(b.encrypt(b.snapshot(r),pub)).encode())
  elif phase=='current':b.atomic_write(target,json.dumps(baseline.encrypt(current.capture(),pub)).encode())
  else:h.preserve(target,pub)
after=resource.getrusage(resource.RUSAGE_SELF)
print(json.dumps(dict(phase=phase,checkpoints=8,wall_s=time.perf_counter()-start,cpu_s=time.process_time()-cpu,peak_rss_kib=after.ru_maxrss,response_json_bytes=m.bytes,queries=m.queries,output_blocks=after.ru_oublock-before.ru_oublock,cache_bytes=sum(p.stat().st_size for p in Path('benchmark-cache').rglob('*') if p.is_file()),artifact_bytes=target.stat().st_size)))

