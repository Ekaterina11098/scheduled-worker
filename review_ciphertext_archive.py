"""Archive existing ciphertext only; never import or execute approval/publication."""
import base64,datetime,hashlib,json,os,random,re,time,urllib.request,urllib.error,urllib.parse
from pathlib import Path

class ArchiveTransient(Exception):
    def __init__(self,message='Archive temporarily unavailable',retry_after=0):
        super().__init__(message);self.retry_after=retry_after
def classify_http(exc,method=None,clock=time.time):
    # Retain only a small, allowlisted diagnosis; never log the body or token.
    try:
        detail=json.loads(exc.read(4096));message=str(detail.get('message','')).lower()
        codes={str(row.get('code','')).lower() for row in detail.get('errors',[]) if isinstance(row,dict)}
    except Exception:message='';codes=set()
    headers=exc.headers or {}
    retry_after=headers.get('Retry-After')
    remaining=headers.get('X-RateLimit-Remaining')
    request_id=headers.get('X-GitHub-Request-Id','')
    if not re.fullmatch(r'[A-Fa-f0-9:]{1,100}',request_id):request_id=''
    denied=exc.code==403 and any(x in message for x in ('resource not accessible','permission','protected branch','repository rule','suspended','blocked'))
    limited=(exc.code in (403,429) and (remaining=='0' or retry_after or any(x in message for x in ('secondary rate limit','abuse detection','rate limit exceeded')))) and not denied
    size_error=exc.code==422 and (bool(codes&{'too_large','file_too_large'}) or any(x in message for x in ('file is too large','content is too large','exceeds the maximum','exceeds the size limit')))
    invalid=exc.code==422 and bool(codes&{'invalid','missing','missing_field'})
    category=('permission_or_policy' if denied else 'rate_limit' if limited or exc.code==429 else 'unknown_forbidden' if exc.code==403 else 'archive_size_limit' if size_error else 'validation_rejected' if invalid else 'validation_or_spam' if exc.code==422 else 'http_error')
    details='Archive HTTP '+str(exc.code)+' '+category
    if method in ('GET','PUT','POST'):details+=' method='+method
    if request_id:details+=' request_id='+request_id
    if size_error or invalid:return RuntimeError(details)
    if exc.code in (409,422,429,500,502,503,504) or limited:
        try:delay=max(0,float(retry_after or 0))
        except (ValueError,TypeError):delay=0
        if limited and remaining=='0':
            try:delay=max(delay,int(headers.get('X-RateLimit-Reset') or 0)-clock())
            except (ValueError,TypeError):pass
        if (limited or exc.code in (422,429)) and not delay:delay=60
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
def archive(raw,repository,run_id,request,sleep=time.sleep,attempts=6,clock=time.monotonic):
    # Leave room in the 15-minute job for checkout, download, and receipt upload.
    deadline=clock()+600
    validate_ciphertext(raw)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) or not str(run_id).isdigit():raise ValueError('Invalid archive destination')
    digest=hashlib.sha256(raw).hexdigest()
    path='recovery-output/review-approval/approval-'+str(run_id)+'-'+digest[:16]+'.aes.json'
    url='https://api.github.com/repos/'+repository+'/contents/'+path
    expected=blob_sha(raw)
    payload={'message':'Preserve encrypted review approval supplement','content':base64.b64encode(raw).decode(),'branch':'main'}
    opaque_422=0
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
            if isinstance(exc,ArchiveTransient) and 'HTTP 422 validation_or_spam' in str(exc):
                opaque_422+=1
                # One delayed reconciliation/retry, not six uploads of a potentially
                # invalid multi-megabyte request. The 90-day artifact remains intact.
                if opaque_422>=2:raise ArchiveTransient('Ciphertext archive deferred: '+str(exc),exc.retry_after) from None
            delay=getattr(exc,'retry_after',0)
            wait=max(min(30,2**(attempt+1)),delay)
            # At most three API requests of up to 45 seconds per attempt.
            if attempt+1==attempts or delay>300 or clock()+wait+135>deadline:
                suffix=str(exc) if isinstance(exc,ArchiveTransient) else type(exc).__name__
                raise ArchiveTransient('Ciphertext archive deferred: '+suffix,delay) from None
            sleep(wait)
    raise AssertionError('Unreachable')
# Contents API rejects large JSON/base64 uploads. Preserve the exact encrypted
# envelope as an unpublished release asset in the SAME repository. GitHub's
# asset digest is compared with the original SHA-256 on independent readback.
LARGE_ARCHIVE_BYTES=32*1024*1024
def archive_release(raw,repository,run_id,request,sleep=time.sleep,attempts=3,clock=time.monotonic):
    validate_ciphertext(raw)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) or not str(run_id).isdigit():raise ValueError('Invalid archive destination')
    base='https://api.github.com/repos/'+repository
    digest=hashlib.sha256(raw).hexdigest()
    filename='approval-'+str(run_id)+'-'+digest[:16]+'.aes.json'
    deadline=clock()+600
    def read(url):
        status,value=request('GET',url,None)
        if status!=200:raise ArchiveTransient('Release archive metadata HTTP '+str(status))
        return value
    def list_rows(url,limit):
        rows=[]
        for page in range(1,limit+1):
            values=read(url+'?per_page=100&page='+str(page))
            if not isinstance(values,list):raise ValueError('Unexpected release listing')
            rows.extend(values)
            if len(values)<100:return rows
        raise RuntimeError('Release archive listing coverage limit')
    run=read(base+'/actions/runs/'+str(run_id))
    day=datetime.date.fromisoformat(run['created_at'][:10]).isoformat()
    tag='encrypted-review-backup-'+day
    marker='owner-encrypted-review-approval-supplement-v1'
    def release():
        matches=[row for row in list_rows(base+'/releases',10) if row.get('tag_name')==tag]
        if len(matches)>1:raise RuntimeError('Duplicate archive release identity')
        if matches:
            row=matches[0]
            if row.get('draft') is not True or row.get('body')!=marker:raise RuntimeError('Archive release collision or publication')
            return row
        status,row=request('POST',base+'/releases',{'tag_name':tag,'name':'Encrypted review backups '+day,'body':marker,'draft':True,'prerelease':False,'target_commitish':'main'})
        if status not in (200,201):raise ArchiveTransient('Draft release creation HTTP '+str(status))
        if row.get('draft') is not True or row.get('tag_name')!=tag or row.get('body')!=marker:raise RuntimeError('Draft release identity not verified')
        return row
    def confirmed(asset,release_id,already):
        if asset.get('state')!='uploaded' or asset.get('name')!=filename or asset.get('size')!=len(raw) or asset.get('digest')!='sha256:'+digest:
            raise RuntimeError('Encrypted release asset size/digest/state not confirmed')
        asset_id=asset.get('id')
        if type(asset_id)is not int or asset_id<=0:raise ValueError('Invalid asset identity')
        check=read(base+'/releases/assets/'+str(asset_id))
        if any(check.get(k)!=asset.get(k) for k in ('id','name','size','state','digest')):raise RuntimeError('Encrypted release asset readback mismatch')
        return {'status':'confirmed','storage':'draft_release_asset','release_id':release_id,'asset_id':asset_id,'filename':filename,'sha256':digest,'bytes':len(raw),'already_present':already}
    for attempt in range(attempts):
        stage='release_lookup'
        try:
            row=release();release_id=row.get('id')
            if type(release_id)is not int or release_id<=0:raise ValueError('Invalid release identity')
            stage='asset_lookup'
            assets=[a for a in list_rows(base+'/releases/'+str(release_id)+'/assets',10) if a.get('name')==filename]
            if len(assets)>1:raise RuntimeError('Duplicate encrypted asset identity')
            if assets:return confirmed(assets[0],release_id,True)
            upload='https://uploads.github.com/repos/'+repository+'/releases/'+str(release_id)+'/assets?'+urllib.parse.urlencode({'name':filename})
            stage='asset_upload'
            status,asset=request('POST',upload,raw)
            if status not in (200,201):raise ArchiveTransient('Release asset upload HTTP '+str(status))
            stage='asset_verify'
            return confirmed(asset,release_id,False)
        except (ArchiveTransient,TimeoutError,ConnectionError,urllib.error.URLError) as exc:
            wait=max(5*(attempt+1),getattr(exc,'retry_after',0))
            if attempt+1==attempts or clock()+wait+150>deadline:
                reason=str(exc) if isinstance(exc,ArchiveTransient) and re.fullmatch(r'(?:Archive HTTP [0-9]{3} [a-z_]+(?: method=(?:GET|PUT|POST))?(?: request_id=[A-Fa-f0-9:]{1,100})?|(?:Release archive metadata|Draft release creation|Release asset upload) HTTP [0-9]{3})',str(exc)) else type(exc).__name__
                print(json.dumps({'archive_release_stage':stage,'diagnostic':reason}))
                raise ArchiveTransient('Encrypted release archive deferred',wait) from None
            sleep(wait)
    raise AssertionError('Unreachable')
def main():
    target=Path(os.environ['RUNNER_TEMP'])/'review-approval-output'/'approval-supplement.aes.json'
    if not target.is_file():
        print(json.dumps({'archive':'not_available','reason':'No ciphertext was produced; decision processing is not replayed'}));return
    raw=target.read_bytes()
    source_run=os.getenv('ARCHIVE_SOURCE_RUN_ID') or os.environ['GITHUB_RUN_ID']
    if not source_run.isdigit():raise ValueError('Invalid source archive run ID')
    expected=os.getenv('ARCHIVE_EXPECTED_SHA256')
    if expected and hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Source artifact digest mismatch')
    token=os.environ['GH_TOKEN']
    unknown_put_retried=False
    def request(method,url,payload):
        nonlocal unknown_put_retried
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
        body=None if payload is None else payload if isinstance(payload,bytes) else json.dumps(payload).encode()
        if body is not None:headers['Content-Type']='application/octet-stream' if isinstance(payload,bytes) else 'application/json'
        req=urllib.request.Request(url,data=body,headers=headers,method=method)
        try:
            with urllib.request.urlopen(req,timeout=90 if isinstance(payload,bytes) else 45) as response:return response.status,json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code==404:return 404,{}
            error=classify_http(exc,method)
            # One quiet retry for an opaque write denial, after readback and
            # enough delay to reduce write contention. Explicit denial is final.
            if method=='PUT' and str(error).startswith('Archive HTTP 403 unknown_forbidden') and not unknown_put_retried:
                unknown_put_retried=True
                raise ArchiveTransient(str(error),60+random.uniform(1,15)) from None
            raise error from None
    try:
        # Keep the existing branch archive for small envelopes; large envelopes
        # are stored unmodified in a private draft release, never published.
        fn=archive_release if len(raw)>LARGE_ARCHIVE_BYTES else archive
        result=fn(raw,os.environ['GITHUB_REPOSITORY'],source_run,request)
    except Exception as exc:
        # Distinguish an unavailable mirror from an absent encrypted backup.
        result={'status':'deferred' if isinstance(exc,ArchiveTransient) else 'failed',
            'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),
            'error_type':type(exc).__name__,'encrypted_artifact_retained':True}
        diagnostic=str(exc)
        if re.fullmatch(r'(?:Ciphertext archive deferred: )?Archive HTTP [0-9]{3} [a-z_]+(?: method=(?:GET|PUT|POST))?(?: request_id=[A-Fa-f0-9:]{1,100})?',diagnostic):result['diagnostic']=diagnostic
        (target.parent/'archive-receipt.json').write_text(json.dumps(result),encoding='utf-8')
        print(json.dumps(result))
        raise SystemExit(1) from None
    (target.parent/'archive-receipt.json').write_text(json.dumps(result),encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__':main()
