"""Archive existing ciphertext only; never import or execute approval/publication."""
import base64,hashlib,json,os,random,re,time,urllib.request,urllib.error
from pathlib import Path

class ArchiveTransient(Exception):
    def __init__(self,message='Archive temporarily unavailable',retry_after=0):
        super().__init__(message);self.retry_after=retry_after
def classify_http(exc,method=None,clock=time.time):
    # Retain only a small, allowlisted diagnosis; never log the body or token.
    try:message=str(json.loads(exc.read(4096)).get('message','')).lower()
    except Exception:message=''
    headers=exc.headers or {}
    retry_after=headers.get('Retry-After')
    remaining=headers.get('X-RateLimit-Remaining')
    request_id=headers.get('X-GitHub-Request-Id','')
    if not re.fullmatch(r'[A-Fa-f0-9:]{1,100}',request_id):request_id=''
    denied=exc.code==403 and any(x in message for x in ('resource not accessible','permission','protected branch','repository rule','suspended','blocked'))
    limited=(exc.code in (403,429) and (remaining=='0' or retry_after or any(x in message for x in ('secondary rate limit','abuse detection','rate limit exceeded')))) and not denied
    category=('permission_or_policy' if denied else 'rate_limit' if limited or exc.code==429 else 'unknown_forbidden' if exc.code==403 else 'http_error')
    details='Archive HTTP '+str(exc.code)+' '+category
    if method in ('GET','PUT'):details+=' method='+method
    if request_id:details+=' request_id='+request_id
    if exc.code in (409,422,429,500,502,503,504) or limited:
        try:delay=max(0,float(retry_after or 0))
        except (ValueError,TypeError):delay=0
        if limited and remaining=='0':
            try:delay=max(delay,int(headers.get('X-RateLimit-Reset') or 0)-clock())
            except (ValueError,TypeError):pass
        if (limited or exc.code==429) and not delay:delay=60
        return ArchiveTransient(details,delay)
    return RuntimeError(details)
def transient_http(exc):
    error=classify_http(exc)
    return error if isinstance(error,ArchiveTransient) else None
def validate_ciphertext(raw):
    if len(raw)>90*1024*1024:raise ValueError('Ciphertext exceeds archive limit')
    obj=json.loads(raw)
    if set(obj)!={'format','wrapped_key','nonce','ciphertext','plaintext_sha256'} or obj['format']!='owner-rsa-aesgcm-v1':raise ValueError('Only owner ciphertext can be archived')
    if len(base64.b64decode(obj['nonce'],validate=True))!=12 or len(base64.b64decode(obj['wrapped_key'],validate=True))<128 or len(base64.b64decode(obj['ciphertext'],validate=True))<16 or not re.fullmatch('[0-9a-f]{64}',obj['plaintext_sha256']):raise ValueError('Invalid ciphertext envelope')
def blob_sha(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def archive(raw,repository,run_id,request,sleep=time.sleep,attempts=6):
    validate_ciphertext(raw)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) or not str(run_id).isdigit():raise ValueError('Invalid archive destination')
    digest=hashlib.sha256(raw).hexdigest()
    path='recovery-output/review-approval/approval-'+str(run_id)+'-'+digest[:16]+'.aes.json'
    url='https://api.github.com/repos/'+repository+'/contents/'+path
    expected=blob_sha(raw)
    payload={'message':'Preserve encrypted review approval supplement','content':base64.b64encode(raw).decode(),'branch':'main'}
    for attempt in range(attempts):
        try:
            # This metadata read also reconciles an unknown previous PUT outcome.
            status,data=request('GET',url+'?ref=main',None)
            if status==200:
                if data.get('sha')!=expected:raise ValueError('Archive content collision')
                return {'status':'confirmed','path':path,'sha256':digest,'already_present':True}
            if status!=404:raise ArchiveTransient('Archive metadata unavailable')
            status,data=request('PUT',url,payload)
            if status not in (200,201):raise ArchiveTransient('Archive write unconfirmed')
            # Read back even after an accepted write. A retry never replays business actions.
            status,data=request('GET',url+'?ref=main',None)
            if status==200 and data.get('sha')==expected:
                return {'status':'confirmed','path':path,'sha256':digest,'already_present':False}
            raise ArchiveTransient('Archive readback not confirmed')
        except (ArchiveTransient,TimeoutError,ConnectionError,urllib.error.URLError) as exc:
            delay=getattr(exc,'retry_after',0)
            if attempt+1==attempts or delay>300:
                suffix=str(exc) if isinstance(exc,ArchiveTransient) else type(exc).__name__
                raise ArchiveTransient('Ciphertext archive deferred: '+suffix,delay) from None
            sleep(max(min(30,2**(attempt+1)),delay))

    raise AssertionError('Unreachable')
def main():
    target=Path(os.environ['RUNNER_TEMP'])/'review-approval-output'/'approval-supplement.aes.json'
    if not target.is_file():
        print(json.dumps({'archive':'not_available','reason':'No ciphertext was produced; decision processing is not replayed'}));return
    raw=target.read_bytes()
    source_run=os.environ.get('ARCHIVE_SOURCE_RUN_ID')
    expected=os.environ.get('ARCHIVE_EXPECTED_SHA256')
    if source_run is not None or expected is not None:
        if not (source_run and expected and re.fullmatch('[0-9a-f]{64}',expected) and hashlib.sha256(raw).hexdigest()==expected):
            raise ValueError('Restoration source digest does not match verified ciphertext')
    token=os.environ['GH_TOKEN']
    unknown_put_retried=False
    def request(method,url,payload):
        nonlocal unknown_put_retried
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
        body=None if payload is None else json.dumps(payload).encode()
        if body is not None:headers['Content-Type']='application/json'
        req=urllib.request.Request(url,data=body,headers=headers,method=method)
        try:
            with urllib.request.urlopen(req,timeout=45) as response:return response.status,json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code==404:return 404,{}
            error=classify_http(exc,method)
            # One quiet retry for an opaque write denial, after readback and
            # enough delay to reduce write contention. Explicit denial is final.
            if method=='PUT' and str(error).startswith('Archive HTTP 403 unknown_forbidden') and not unknown_put_retried:
                unknown_put_retried=True
                raise ArchiveTransient(str(error),60+random.uniform(1,15)) from None
            raise error from None
    result=archive(raw,os.environ['GITHUB_REPOSITORY'],source_run or os.environ['GITHUB_RUN_ID'],request)
    (target.parent/'archive-receipt.json').write_text(json.dumps(result),encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__':main()
