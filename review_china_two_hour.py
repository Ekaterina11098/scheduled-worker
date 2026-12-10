"""China collection with independent, checkpointed recovery; no WB writes."""
import contextlib,io,json,time,traceback
DONE=frozenset(('complete','already_complete'))

def safe_failure(kind,exc):
    """Public diagnostics contain code locations and types, never exception values."""
    return dict(kind=kind,error_type=type(exc).__name__,
                frames=[dict(file=x.filename.replace('\\','/').rsplit('/',1)[-1],
                             line=x.lineno,function=x.name)
                        for x in traceback.extract_tb(exc.__traceback__)])

def _run(collect,kinds,sleep,clock,on_error):
    deadline=clock()+35*60
    results={}
    while clock()<deadline:
        for kind in kinds:
            if results.get(kind,{}).get('status') in DONE:continue
            if clock()>=deadline:break
            try:
                results[kind]=collect(kind=kind,china_two_hour=True)
            except Exception as exc:
                # main releases DB/UI locks in its context managers. Resume its
                # durable checkpoint; never create a separate delivery path.
                record=safe_failure(kind,exc)
                results[kind]=dict(status='retryable_error',**record)
                try:on_error(record)
                except Exception:
                    # Diagnostics must not prevent the other scope from running.
                    pass
        if all(results.get(k,{}).get('status') in DONE for k in kinds):
            return dict(status='complete',scopes=results)
        if clock()>=deadline:break
        sleep(min(60,max(0,deadline-clock())))
    return dict(status='incomplete',scopes=results)

def run(collect,sleep=time.sleep,clock=time.monotonic,on_error=lambda record:None):
    return _run(collect,('feedbacks',),sleep,clock,on_error)['scopes'].get('feedbacks',dict(status='not_started'))

def run_all(collect,sleep=time.sleep,clock=time.monotonic,on_error=lambda record:None):
    """Never repoll a completed scope; exceptions do not suppress the other one."""
    return _run(collect,('feedbacks','questions'),sleep,clock,on_error)

def record_failure(record):
    print(json.dumps(dict(event='china_collection_retry',**record)),flush=True)
    # Durable small diagnostic, without tokens, exception text or buyer content.
    import os,sys,hmac,hashlib
    import psycopg
    sys.path.insert(0,'review-approval-preparation')
    from review_telegram_approval import Repository
    root=os.environ['SUPABASE_SECRET_KEY'].encode()
    password=hmac.new(root,b'veschi:review-approval-login:20261015:v1',hashlib.sha256).hexdigest()
    with psycopg.connect(host='aws-0-eu-central-1.pooler.supabase.com',port=5432,dbname='postgres',
         user='review_approval_login_20261015.abxgjoqlddhtcmjcjwxw',password=password,
         sslmode='require',autocommit=True,connect_timeout=15,options='-c statement_timeout=15000') as conn:
        repo=Repository(conn,postgres=True)
        key='china-collection-failure:'+os.environ.get('GITHUB_RUN_ID','manual')+':'+record['kind']
        with repo.transaction():
            old=repo.get('events',key) or {}
            repo.put('events',key,dict(record,attempts=old.get('attempts',0)+1,checked_at=time.time()))

if __name__=='__main__':
    from review_morning import main
    output=io.StringIO()
    try:
        def report(record):
            with contextlib.redirect_stdout(public_output):record_failure(record)
        import sys
        public_output=sys.stdout
        with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
            result=run_all(main,on_error=report)
        print(json.dumps(result))
        if result.get('status') not in DONE:
            raise RuntimeError('China collection remains incomplete; durable checkpoints retained')
    except Exception as exc:
        from stock_deploy_support import seal,error
        seal('reviews-china-two-hour-error',dict(error=error(exc),private_log=output.getvalue()))
        print(json.dumps(dict(event='china_collection_failed',**safe_failure('runner',exc))))
        raise SystemExit(1)
