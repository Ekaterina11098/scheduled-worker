"""One-time owner-requested warm-cache probe. No database or business writes."""
import hashlib
import hmac
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).parent/'review-approval-preparation'))
from review_approval_backup import IncrementalSnapshot,validate


def result_bytes(rows):
    # Approximation of decoded SQL result bytes, not provider billing.
    return len(json.dumps(rows,default=str,ensure_ascii=False).encode())


class MeasuredCursor:
    def __init__(self,cursor,meter,payload):
        self.cursor=cursor
        self.meter=meter
        self.payload=payload

    def fetchall(self):
        rows=self.cursor.fetchall()
        self.meter.bytes+=result_bytes(rows)
        if self.payload:
            self.meter.changed_payload_rows+=len(rows)
        return rows

    def fetchone(self):
        row=self.cursor.fetchone()
        self.meter.bytes+=result_bytes(row)
        return row


class MeasuredConnection:
    def __init__(self,conn):
        self.conn=conn
        self.bytes=0
        self.changed_payload_rows=0

    def transaction(self):
        return self.conn.transaction()

    def execute(self,sql,args=()):
        payload=sql.startswith(('SELECT id,payload FROM ',
                                'SELECT cache_key,payload,updated_at FROM ',
                                'SELECT feedback_id,state,error FROM '))
        return MeasuredCursor(self.conn.execute(sql,args),self,payload)


def full_result_estimate(tables):
    # Reconstruct the shape of the previous full-read SQL results in memory.
    # No extra SQL query or payload logging is needed.
    total=0
    for table,rows in tables.items():
        if table=='source_cache':
            raw=[(r['cache_key'],r['payload'],r['updated_at']) for r in rows]
        elif table=='source_journal':
            raw=[(r['feedback_id'],r['state'],r['error']) for r in rows]
        else:
            raw=[(r['id'],json.dumps(r['payload'],ensure_ascii=False,sort_keys=True)) for r in rows]
        total+=result_bytes(raw)
    return total


def measure(backup,conn):
    if backup.cache_status!='restored':
        raise ValueError('Authenticated cache required before database reads')
    meter=MeasuredConnection(conn)
    backup.repo.conn=meter
    data=validate(backup.capture())
    baseline=full_result_estimate(data['tables'])
    count=sum(map(len,data['tables'].values()))
    return dict(status='verified',cache_status=backup.cache_status,
                code_commit=os.getenv('GITHUB_SHA'),
                full_read_estimate_bytes=baseline,
                warm_read_estimate_bytes=meter.bytes,
                estimated_reduction_pct=round(100*(1-meter.bytes/max(1,baseline)),2),
                changed_payload_rows=meter.changed_payload_rows,
                total_rows=count,reused_payload_rows=count-meter.changed_payload_rows,
                table_counts={k:len(v) for k,v in data['tables'].items()},
                measurement='Approximate decoded SQL results; not provider billing',
                wb_calls=0,telegram_calls=0,database_writes=0,cache_writes=0)


def main():
    root=os.environ['SUPABASE_SECRET_KEY'].encode()
    repo=SimpleNamespace(pg=True,conn=None)
    backup=IncrementalSnapshot(repo,os.environ['REVIEW_BACKUP_CACHE_PATH'],root,
                               os.environ.get('SUPABASE_URL','')+':approval-ui-v1')
    if backup.cache_status!='restored':
        print(json.dumps(dict(status='deferred_no_verified_cache',database_reads=0,
                              database_writes=0,wb_calls=0,telegram_calls=0)))
        return 2
    import psycopg
    opts=dict(sslmode='require',autocommit=True,connect_timeout=15,
              options='-c default_transaction_read_only=on -c statement_timeout=30000')
    if os.getenv('REVIEW_APPROVAL_DSN'):
        conn=psycopg.connect(os.environ['REVIEW_APPROVAL_DSN'],**opts)
    else:
        pw=hmac.new(root,b'veschi:review-approval-login:20261015:v1',hashlib.sha256).hexdigest()
        conn=psycopg.connect(host='aws-0-eu-central-1.pooler.supabase.com',port=5432,
                             dbname='postgres',user='review_approval_login_20261015.abxgjoqlddhtcmjcjwxw',
                             password=pw,**opts)
    with conn:
        print(json.dumps(measure(backup,conn)))
    return 0


if __name__=='__main__':
    try:
        code=main()
    except Exception as error:
        # Never log connection strings, SQL values, cache contents or credentials.
        print(json.dumps(dict(status='probe_failed',error_type=type(error).__name__)))
        code=1
    sys.exit(code)
