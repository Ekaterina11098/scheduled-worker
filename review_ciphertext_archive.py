"""Archive existing ciphertext only; never import or execute approval/publication."""
import base64,hashlib,json,os,random,re,time,urllib.request,urllib.error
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
    invalid=exc.code==422 and method!='PATCH' and bool(codes&{'invalid','missing','missing_field'})
    category=('permission_or_policy' if denied else 'rate_limit' if limited or exc.code==429 else 'unknown_forbidden' if exc.code==403 else 'archive_size_limit' if size_error else 'validation_rejected' if invalid else 'validation_or_spam' if exc.code==422 else 'http_error')
    details='Archive HTTP '+str(exc.code)+' '+category
    if method in ('GET','PUT','POST','PATCH'):details+=' method='+method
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
# Contents API rejects large JSON/base64 uploads.
LARGE_ARCHIVE_BYTES=32*1024*1024
# Large backups are split only at the encrypted byte layer. All parts and the
# manifest enter one non-force commit on a dedicated branch; main remains clean.
ARCHIVE_BRANCH='encrypted-review-archive'
def segmented_manifest(raw,run_id,part_size=6*1024*1024):
    validate_ciphertext(raw)
    if not str(run_id).isdigit() or part_size<=0:raise ValueError('Invalid segmented archive identity')
    digest=hashlib.sha256(raw).hexdigest()
    directory='recovery-output/review-approval-segmented/approval-'+str(run_id)+'-'+digest[:16]
    parts={}
    for offset in range(0,len(raw),part_size):parts['part-%05d.bin'%(offset//part_size)]=raw[offset:offset+part_size]
    manifest={'format':'owner-encrypted-review-approval-parts-v1','sha256':digest,'bytes':len(raw),
        'parts':[{'name':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest(),'git_sha':blob_sha(data)} for name,data in parts.items()]}
    encoded=json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()
    return directory,encoded,parts
def reconstruct_segmented(manifest,parts):
    """Given manifest.json bytes and a {part_name: encrypted_bytes} mapping, recover the original .aes.json exactly; no private key required for checksum validation."""
    m=json.loads(manifest)
    if m.get('format')!='owner-encrypted-review-approval-parts-v1':raise ValueError('Unknown segmented archive format')
    if set(parts)!={row['name'] for row in m['parts']} or len(parts)!=len(m['parts']):raise ValueError('Missing or duplicate archive parts')
    for row in m['parts']:
        data=parts[row['name']]
        if len(data)!=row['size'] or hashlib.sha256(data).hexdigest()!=row['sha256'] or blob_sha(data)!=row['git_sha']:raise ValueError('Archive part digest mismatch')
    raw=b''.join(parts[row['name']] for row in m['parts'])
    if len(raw)!=m['bytes'] or hashlib.sha256(raw).hexdigest()!=m['sha256']:raise ValueError('Complete archive digest mismatch')
    validate_ciphertext(raw);return raw
def archive_segmented(raw,repository,run_id,request,sleep=time.sleep,attempts=4,clock=time.monotonic):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository):raise ValueError('Invalid archive repository')
    directory,manifest,parts=segmented_manifest(raw,run_id)
    content=dict(parts,**{'manifest.json':manifest})
    base='https://api.github.com/repos/'+repository
    ref_url=base+'/git/ref/heads/'+ARCHIVE_BRANCH
    deadline=clock()+700
    expected={name:(blob_sha(data),len(data)) for name,data in content.items()}
    def checked(method,url,body=None,allowed=(200,201)):
        status,value=request(method,url,body)
        if status not in allowed:raise ArchiveTransient('Segmented archive HTTP '+str(status))
        return value
    def sha(obj):
        value=obj.get('sha')
        if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{40}',value):raise RuntimeError('Invalid Git object SHA')
        return value
    def branch():
        status,ref=request('GET',ref_url,None)
        if status==404:
            main=checked('GET',base+'/git/ref/heads/main')
            checked('POST',base+'/git/refs',{'ref':'refs/heads/'+ARCHIVE_BRANCH,'sha':sha(main['object'])})
            ref=checked('GET',ref_url)
        elif status!=200:raise ArchiveTransient('Archive branch unavailable')
        if ref.get('ref')!='refs/heads/'+ARCHIVE_BRANCH:raise RuntimeError('Archive branch identity mismatch')
        return sha(ref['object'])
    def observed():
        status,rows=request('GET',base+'/contents/'+directory+'?ref='+ARCHIVE_BRANCH,None)
        if status==404:return False
        if status!=200 or not isinstance(rows,list):raise ArchiveTransient('Segmented archive metadata unavailable')
        found={row.get('name'):(row.get('sha'),row.get('size')) for row in rows}
        if len(rows)!=len(expected) or found!=expected:raise RuntimeError('Segmented archive collision or incomplete manifest')
        return True
    def receipt(already):
        return {'status':'confirmed','storage':'segmented_git_branch','branch':ARCHIVE_BRANCH,'path':directory+'/manifest.json',
            'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'parts':len(parts),'already_present':already}
    uploaded={}
    for attempt in range(attempts):
        stage='branch'
        try:
            head=branch()
            if observed():return receipt(True)
            stage='blobs'
            for name,data in content.items():
                if name in uploaded:continue
                obj=checked('POST',base+'/git/blobs',{'content':base64.b64encode(data).decode(),'encoding':'base64'})
                if sha(obj)!=expected[name][0]:raise RuntimeError('Segmented archive blob checksum mismatch')
                uploaded[name]=sha(obj)
            stage='tree'
            git_commit=checked('GET',base+'/git/commits/'+head)
            tree=checked('POST',base+'/git/trees',{'base_tree':sha(git_commit['tree']),
                'tree':[{'path':directory+'/'+name,'mode':'100644','type':'blob','sha':value} for name,value in uploaded.items()]})
            commit=checked('POST',base+'/git/commits',{'message':'Preserve encrypted review supplement '+str(run_id),
                'tree':sha(tree),'parents':[head]})
            stage='ref_update'
            checked('PATCH',base+'/git/refs/heads/'+ARCHIVE_BRANCH,{'sha':sha(commit),'force':False})
            stage='readback'
            if observed():return receipt(False)
            raise ArchiveTransient('Segmented archive readback unavailable')
        except (ArchiveTransient,TimeoutError,ConnectionError,urllib.error.URLError) as exc:
            wait=max(5*(attempt+1),getattr(exc,'retry_after',0))
            if attempt+1==attempts or clock()+wait+150>deadline:
                diagnostic=str(exc) if isinstance(exc,ArchiveTransient) and re.fullmatch(r'(?:Archive HTTP [0-9]{3} [a-z_]+(?: method=(?:GET|PUT|POST|PATCH))?(?: request_id=[A-Fa-f0-9:]{1,100})?|Segmented archive HTTP [0-9]{3})',str(exc)) else type(exc).__name__
                print(json.dumps({'archive_segmented_stage':stage,'diagnostic':diagnostic}))
                raise ArchiveTransient('Segmented ciphertext archive deferred',wait) from None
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
        # Keep the existing format for small envelopes; large encrypted payloads
        # use one atomic segmented commit on a dedicated non-main branch.
        fn=archive_segmented if len(raw)>LARGE_ARCHIVE_BYTES else archive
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
