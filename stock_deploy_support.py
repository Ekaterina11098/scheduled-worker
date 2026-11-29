"""Restricted stock deployment support; no Telegram or business queue dispatcher."""
import os,json,hashlib,hmac,base64,secrets,traceback,time
from pathlib import Path
ROLE='stock_executor_20261015'
PROJECT='abxgjoqlddhtcmjcjwxw'
HOST='aws-0-eu-central-1.pooler.supabase.com'
ROOT=Path(os.environ['RUNNER_TEMP'])
OUT=ROOT/'stock-deploy-proof'
OUT.mkdir(exist_ok=True)
OWNER_PUBLIC="-----BEGIN PUBLIC KEY-----\nMIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAst6VhelAueCkrgeGYeMm\nBBn16lRh8KaLjidOXiKiAtzBSRvtvGpcz4JsdOtfs4zi0CHAcs60iD4Kdh+UlJMm\n0z8ekieLrY4DWqmuXyRH63TYGQyqOS+O5gtHpEXo6aHZSW6IooPJC2/rI5NtAVFr\nTV76dCAE+8cQXQGKUerWcRQ1Amb4s5gWcDzg81R9VwhDJgDyttlrlvkmY5BWWjqy\nVCJnrMPgwKVDaoh5KMAHH+O5AZJuGOrjC1exbJ4N7UkglOgGvWGllIeaRNttuPSV\nLmn5epyhasMfeVXyYaVqgoQcDfIexkTWgESr8+xPk663tr5OTbbfYEkWKordC7AD\nyUe9aT73GMnk0rXwCZzGKpw3rOukkHn40CUJPK7NLmSwE5RwSCuyxHpF+WutDzl6\n6ZCXZhgzYh9brD/hvbB6q7xoPxweqfD+71ONlf8WC1S3dWDo8sCKGWToqLncFce8\neAI8KPT+ymfjEqA3/sGKw1z/FkKvcuCMZpfHlTBFbdJjAgMBAAE=\n-----END PUBLIC KEY-----\n"
def password():
    return hmac.new(os.environ['SUPABASE_SECRET_KEY'].encode(),b'veschi:stock-executor:20261015:v1',hashlib.sha256).hexdigest()

# A server-side statement_timeout cannot bound a dead pooler/client socket.
# Terminate this worker (never reconnect/replay inside it) if any DB I/O stalls.
# Durable sent/dispatch claims survive; the existing bot-stock queue reconciles.
from threading import Event, Lock, Thread
from contextlib import contextmanager
DATABASE_IO_SECONDS = 60
DATABASE_STALL_EXIT = 75

class DatabaseDeadline:
    def __init__(self, seconds=DATABASE_IO_SECONDS, clock=time.monotonic, expire=None):
        self.seconds=seconds; self.clock=clock
        self.expire=expire or self._exit_worker
        self.lock=Lock(); self.wake=Event(); self.pending={}; self.thread=None

    @staticmethod
    def _exit_worker():
        # Avoid logging locks, exception formatting, SQL, credentials or cleanup
        # on the broken connection. The next worker owns reconciliation.
        try:os.write(2, b'{"stock_database_io":"deadline_exceeded","resume":"same_journal_no_replay"}\n')
        finally:os._exit(DATABASE_STALL_EXIT)

    @contextmanager
    def operation(self):
        ticket=object()
        with self.lock:
            self.pending[ticket]=self.clock()+self.seconds
            if self.thread is None:
                self.thread=Thread(target=self._watch,daemon=True,name='stock-db-deadline')
                self.thread.start()
        self.wake.set()
        try:yield
        finally:
            with self.lock:self.pending.pop(ticket,None)
            self.wake.set()

    def _watch(self):
        while True:
            self.wake.clear()
            with self.lock:
                next_at=min(self.pending.values(),default=None)
                expired=next_at is not None and next_at<=self.clock()
            if expired:
                self.expire()
                return
            self.wake.wait(None if next_at is None else max(0.001,min(0.25,next_at-self.clock())))

    def call(self, function, *args, **kwargs):
        with self.operation():return function(*args, **kwargs)

_DATABASE_DEADLINE = DatabaseDeadline()

class BoundedCursor:
    def __init__(self, raw, deadline):
        self.raw=raw; self.deadline=deadline
    def __getattr__(self, name):
        value=getattr(self.raw,name)
        if not callable(value):return value
        def invoke(*args,**kwargs):
            result=self.deadline.call(value,*args,**kwargs)
            return self if result is self.raw else result
        return invoke
    def __enter__(self):return self
    def __exit__(self,*args):return self.deadline.call(self.raw.__exit__,*args)
    def __iter__(self):return self
    def __next__(self):return self.deadline.call(next,self.raw)

class BoundedConnection:
    def __init__(self, raw, deadline=_DATABASE_DEADLINE):
        object.__setattr__(self,'raw',raw); object.__setattr__(self,'deadline',deadline)
    def __getattr__(self,name):
        value=getattr(self.raw,name)
        if not callable(value):return value
        return lambda *args,**kwargs:self.deadline.call(value,*args,**kwargs)
    def __setattr__(self,name,value):setattr(self.raw,name,value)
    def cursor(self,*args,**kwargs):
        return BoundedCursor(self.deadline.call(self.raw.cursor,*args,**kwargs),self.deadline)
    def execute(self,*args,**kwargs):
        return BoundedCursor(self.deadline.call(self.raw.execute,*args,**kwargs),self.deadline)
    def __enter__(self):
        self.deadline.call(self.raw.__enter__); return self
    def __exit__(self,*args):
        return self.deadline.call(self.raw.__exit__,*args)

def bounded_connect(**kwargs):
    import psycopg
    for name,value in dict(connect_timeout=15,keepalives=1,keepalives_idle=15,
                           keepalives_interval=5,keepalives_count=3,tcp_user_timeout=30000).items():
        kwargs.setdefault(name,value)
    return BoundedConnection(_DATABASE_DEADLINE.call(psycopg.connect,**kwargs),_DATABASE_DEADLINE)

def runtime_db():
    return bounded_connect(host=HOST,port=5432,dbname='postgres',user=ROLE+'.'+PROJECT,password=password(),sslmode='require',connect_timeout=15,options='-c search_path=stock_execution,pg_catalog -c statement_timeout=30000',application_name='owner_stock_controlled_20261015')
def seal(name,value):
    from cryptography.hazmat.primitives import serialization,hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key=secrets.token_bytes(32);nonce=secrets.token_bytes(12)
    public=serialization.load_pem_public_key(OWNER_PUBLIC.encode())
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,default=str).encode()
    encrypted=AESGCM(key).encrypt(nonce,raw,None)
    b=lambda x:base64.b64encode(x).decode()
    envelope=dict(format='owner-rsa-aesgcm-v1',wrapped_key=b(public.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))),nonce=b(nonce),ciphertext=b(encrypted),plaintext_sha256=hashlib.sha256(raw).hexdigest())
    path=OUT/(name+'.aes.json');path.write_text(json.dumps(envelope))
    return path
def error(exc):
    text=''.join(traceback.format_exception(exc))
    for name,value in os.environ.items():
        if len(value)>5 and any(x in name for x in ('TOKEN','PASSWORD','SECRET','DATABASE_URL')):text=text.replace(value,'[redacted]')
    return dict(type=type(exc).__name__,trace=text)


