"""Failure injection: stock DB hangs stop the worker, never replay journal writes."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

_TMP=tempfile.TemporaryDirectory()
os.environ.setdefault('RUNNER_TEMP',_TMP.name)
import stock_deploy_support as support

class DatabaseDeadlineTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('psycopg'),'real driver installed in cloud CI')
    def test_real_libpq_blackhole_is_interrupted_by_process_deadline(self):
        # A pooler can accept TCP bytes but never answer SQL; server SQL timeout
        # and TCP keepalives alone cannot bound that case.
        code='''
import os,socket,struct,threading
import stock_deploy_support as s
listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen()
def server():
 c,_=listener.accept()
 def exact(n):
  value=b''
  while len(value)<n:value+=c.recv(n-len(value))
  return value
 length=struct.unpack('!I',exact(4))[0];exact(length-4)
 def frame(kind,data):return kind+struct.pack('!I',len(data)+4)+data
 response=frame(b'R',struct.pack('!I',0))
 for key,value in ((b'server_version',b'17.6'),(b'client_encoding',b'UTF8'),(b'standard_conforming_strings',b'on')):
  response+=frame(b'S',key+b'\\x00'+value+b'\\x00')
 response+=frame(b'K',struct.pack('!II',123,456))+frame(b'Z',b'I')
 c.sendall(response)
 if c.recv(8192):os.write(1,b'sql_received\\n')
 threading.Event().wait()
threading.Thread(target=server,daemon=True).start()
s._DATABASE_DEADLINE=s.DatabaseDeadline(seconds=.3)
c=s.bounded_connect(host='127.0.0.1',port=listener.getsockname()[1],dbname='offline',user='offline',sslmode='disable',connect_timeout=2)
c.execute('select 1')
'''
        result=subprocess.run([sys.executable,'-c',code],cwd=Path(support.__file__).parent,
                              capture_output=True,text=True,timeout=8)
        self.assertEqual(result.returncode,75,result.stderr)
        self.assertIn('sql_received',result.stdout)
        self.assertIn('deadline_exceeded',result.stderr)

    def test_startup_destination_lookup_uses_the_same_database_deadline(self):
        # The pre-journal destination lookup must not hang before runtime_db.
        from unittest.mock import MagicMock
        fake_crypto=SimpleNamespace(AESGCM=object)
        with patch.dict(sys.modules,{'cryptography.hazmat.primitives.ciphers.aead':fake_crypto}):
            import stock_supervision as supervision
        db=MagicMock()
        db.__enter__.return_value=db
        db.execute.return_value.fetchone.return_value=({'enabled':True,'destination_verified':True,'chat_id':'-123'},)
        with patch.dict(sys.modules,{'psycopg':SimpleNamespace(Error=RuntimeError)}), \
             patch.dict(os.environ,{'SUPABASE_SECRET_KEY':'offline-test-value'}), \
             patch.object(supervision,'load_cache',return_value={}), \
             patch.object(supervision,'save_cache'), \
             patch.object(supervision,'bounded_connect',return_value=db) as connect:
            self.assertEqual(supervision.resolve_destination(),'-123')
            self.assertEqual(connect.call_args.kwargs['connect_timeout'],5)
            self.assertIn('statement_timeout=10000',connect.call_args.kwargs['options'])

    def test_runtime_connection_retains_role_schema_ssl_and_adds_network_bounds(self):
        raw=Mock()
        with patch.dict(sys.modules,{'psycopg':SimpleNamespace(connect=Mock(return_value=raw))}), patch.object(support,'password',return_value='test-only'):
            result=support.runtime_db()
            import psycopg
            args=psycopg.connect.call_args.kwargs
        self.assertIs(result.raw,raw)
        self.assertEqual(args['connect_timeout'],15)
        self.assertEqual(args['keepalives_idle'],15)
        self.assertEqual(args['keepalives_interval'],5)
        self.assertEqual(args['keepalives_count'],3)
        self.assertEqual(args['tcp_user_timeout'],30000)
        self.assertEqual(args['sslmode'],'require')
        self.assertEqual(args['user'],support.ROLE+'.'+support.PROJECT)
        self.assertIn('statement_timeout=30000',args['options'])
        self.assertIn('search_path=stock_execution,pg_catalog',args['options'])
        self.assertEqual(psycopg.connect.call_count,1)

    def test_normal_slow_body_and_idle_connection_do_not_trigger_database_timeout(self):
        expired=threading.Event()
        deadline=support.DatabaseDeadline(seconds=.1,expire=expired.set)
        self.assertEqual(deadline.call(lambda:42),42)
        # Deadline covers DB I/O, not healthy HTTP reads/calculation/Retry-After.
        self.assertFalse(expired.wait(.2))
        with self.assertRaisesRegex(RuntimeError,'lost'):
            deadline.call(lambda:(_ for _ in ()).throw(RuntimeError('lost')))
        self.assertFalse(expired.wait(.2))

    def test_second_thread_cannot_renew_a_stalled_calls_deadline(self):
        expired=threading.Event(); release=threading.Event()
        deadline=support.DatabaseDeadline(seconds=.15,expire=expired.set)
        stuck=threading.Thread(target=lambda:deadline.call(release.wait),daemon=True)
        stuck.start()
        try:
            for _ in range(20):
                deadline.call(lambda:None)
                if expired.wait(.02):break
            self.assertTrue(expired.wait(1))
        finally:release.set();stuck.join(1)

    def test_all_used_cursor_and_connection_io_is_bounded_without_retries(self):
        calls=[]
        class Tracking:
            def call(self,fn,*args,**kwargs):
                calls.append(fn.__name__);return fn(*args,**kwargs)
        class Cursor:
            rowcount=1
            def execute(self,*args):return self
            def executemany(self,*args):return self
            def fetchone(self):return (1,)
            def fetchall(self):return [(1,)]
            def __exit__(self,*args):pass
        class Raw:
            info=SimpleNamespace(transaction_status=SimpleNamespace(name='IDLE'))
            def cursor(self):return Cursor()
            def commit(self):pass
            def rollback(self):pass
            def close(self):pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
        conn=support.BoundedConnection(Raw(),Tracking())
        with conn as entered:
            self.assertIs(entered,conn)
            with conn.cursor() as cur:
                self.assertIs(cur.execute('select 1'),cur)
                cur.executemany('select ?',[(1,)])
                self.assertEqual(cur.fetchone(),(1,))
                self.assertEqual(cur.fetchall(),[(1,)])
                self.assertEqual(cur.rowcount,1)
            conn.commit();conn.rollback()
            self.assertEqual(conn.execute('select 1').fetchone(),(1,))
        conn.close()
        for name in ('cursor','execute','executemany','fetchone','fetchall','commit','rollback','close','__enter__','__exit__'):
            self.assertIn(name,calls)

    def test_real_process_exits_on_hung_execute_commit_or_cleanup(self):
        for method in ('execute','commit','rollback','close','context_exit'):
            with self.subTest(method=method):
                code = """
import threading
import stock_deploy_support as s
class Raw:
    def cursor(self):return self
    def execute(self,*a):threading.Event().wait()
    def commit(self):threading.Event().wait()
    def rollback(self):threading.Event().wait()
    def close(self):threading.Event().wait()
    def __exit__(self,*a):threading.Event().wait()
s._DATABASE_DEADLINE=s.DatabaseDeadline(seconds=.15)
c=s.BoundedConnection(Raw(),s._DATABASE_DEADLINE)
method=METHOD
if method=='execute':c.cursor().execute('secret must never be logged')
elif method=='context_exit':c.__exit__(None,None,None)
else:getattr(c,method)()
"""
                code=code.replace('METHOD',repr(method))
                result=subprocess.run([sys.executable,'-c',code],cwd=Path(support.__file__).parent,
                    capture_output=True,text=True,timeout=5)
                self.assertEqual(result.returncode,support.DATABASE_STALL_EXIT,result.stderr)
                self.assertIn('deadline_exceeded',result.stderr)
                self.assertNotIn('secret must never be logged',result.stderr)

class DurableRecoveryTests(unittest.TestCase):
    def test_crash_during_commit_then_resume_never_repeats_confirmed_or_sent(self):
        # Run against the production Store/execute from the pinned private source.
        from stock_operation_store import Store,canonical,digest,POLICY,execute
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            filename=str(Path(directory)/'journal.sqlite')
            store=Store(sqlite3.connect(filename));store.initialize_test_schema()
            ops=[dict(cabinet=cab,before=before,target=target,location={'warehouse':cab+1,'chrtId':cab+1})
                 for cab,before,target in ((0,0,1),(2,0,1),(0,1,2))]
            plan=dict(article='sku',policy=POLICY,before=[0,0,0],target=[2,0,1],operations=ops)
            snapshot=dict(article='sku',complete=True,observed_at=time.time(),moscow_known=True,
                          moscow_source_stock=100,execution_mode='saved-batch-v1')
            with store.transaction():
                store.sql('INSERT INTO stock_runs VALUES(?,?,?,?,?,?)',('same-root-member',canonical(snapshot),canonical(plan),digest(plan),'cloud',time.time()))
                for i,state in enumerate(('confirmed','sent','prepared')):
                    store.sql('INSERT INTO stock_operations VALUES(?,?,?,?,?)',('same-root-member',i,canonical(ops[i]),'prepared',state))
                    if i<2:store.event('same-root-member',i,'dispatch_claimed',{})
                store.event('same-root-member',0,'confirmed',{'actual':1})
            store.db.close()
            # The DB accepted a commit, but the client never received the ACK.
            code="""
import sqlite3, threading, sys
import stock_deploy_support as s
class Raw:
 def __init__(self):self.db=sqlite3.connect(sys.argv[1])
 def commit(self):
  self.db.execute("INSERT INTO stock_events VALUES('commit-proof','same-root-member',NULL,'db_commit_accepted',1,'{}')")
  self.db.commit()
  threading.Event().wait()
d=s.DatabaseDeadline(seconds=.15)
s.BoundedConnection(Raw(),d).commit()
"""
            result=subprocess.run([sys.executable,'-c',code,filename],cwd=Path(support.__file__).parent,
                                  capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,75,result.stderr)
            resumed=Store(sqlite3.connect(filename));writes=[];reads=[]
            adapter=SimpleNamespace(read=lambda op:reads.append(op['cabinet']) or op['target'],
                write=lambda op:writes.append(op['cabinet']),guard=lambda *a:None,
                validate_saved_plan=lambda *a:None,final_check=lambda *a:None)
            execute(resumed,'same-root-member',adapter,digest(plan))
            self.assertEqual(writes,[0])  # only the third prepared operation sent
            self.assertEqual(reads,[2,0]) # reconcile sent, then read back the new write
            self.assertEqual([state for _,_,state,_ in resumed.operations('same-root-member')],['confirmed']*3)
            self.assertEqual(resumed.sql("select count(*) from stock_events where state='dispatch_claimed'").fetchone()[0],2)
            self.assertEqual(resumed.sql("select count(*) from stock_events where id='commit-proof'").fetchone()[0],1)
            execute(resumed,'same-root-member',adapter,digest(plan))
            self.assertEqual(writes,[0])
            resumed.db.close()

if __name__=='__main__':unittest.main()


