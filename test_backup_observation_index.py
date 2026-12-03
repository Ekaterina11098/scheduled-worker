import copy,hashlib,io,json,os,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent/'review-approval-preparation'))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from review_telegram_approval import sha
from review_approval_backup import TABLES,encrypt,decrypt,data_fingerprint,observe_snapshot_index
from verify_backup_observation import verify

def refresh(data):
    data['manifest']={t:{'count':len(rows),'sha256':sha(rows)} for t,rows in data['tables'].items()}
    return data

def fixture():
    tables={t:[{'id':'one','payload':{'secret':'SYNTHETIC_SECRET_MARKER','version':1}}] for t in TABLES}
    tables['source_cache']=[{'cache_key':'reviews:test','payload':{'version':1},'updated_at':'2026-12-03T00:00:00Z'}]
    tables['source_journal']=[{'feedback_id':'one','state':'ready','error':None}]
    return refresh({'format':'review-approval-supplement-v1','tables':tables,'point':['snapshot-a','time-a'],
                    'code_commit':'code-a','private_wb_commit':'private-code-a'})

class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.public=cls.key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/'review-approval-output'/'approval-supplement.aes.json'
        self.path.parent.mkdir()
    def preserve(self,data):
        envelope=encrypt(data,self.public)
        self.path.write_text(json.dumps(envelope),encoding='utf-8')
        return envelope
    def test_metadata_changes_do_not_change_table_identity(self):
        a=fixture();b=copy.deepcopy(a)
        b.update(point=['snapshot-b','time-b'],code_commit='code-b',private_wb_commit='private-code-b')
        ea=encrypt(a,self.public);eb=encrypt(b,self.public)
        self.assertNotEqual(ea['plaintext_sha256'],eb['plaintext_sha256'])
        self.assertEqual(data_fingerprint(a),data_fingerprint(b))
        self.assertEqual(decrypt(ea,self.key),a);self.assertEqual(decrypt(eb,self.key),b)
    def test_change_add_and_delete_in_every_table_changes_identity(self):
        original=fixture();fingerprint=data_fingerprint(original)
        for table in original['tables']:
            for operation in ('change','add','delete'):
                with self.subTest(table=table,operation=operation):
                    data=copy.deepcopy(original);rows=data['tables'][table]
                    if operation=='change':rows[0]['state' if table=='source_journal' else 'payload']={'changed':True}
                    elif operation=='delete':rows.clear()
                    else:
                        row=copy.deepcopy(rows[0]);key='cache_key' if table=='source_cache' else 'feedback_id' if table=='source_journal' else 'id'
                        row[key]='two';rows.append(row)
                    self.assertNotEqual(data_fingerprint(refresh(data)),fingerprint)
    def test_row_timestamp_is_restoration_data_and_is_not_ignored(self):
        a=fixture();b=copy.deepcopy(a);b['tables']['source_cache'][0]['updated_at']='2026-12-03T01:00:00Z'
        self.assertNotEqual(data_fingerprint(a),data_fingerprint(refresh(b)))
    def test_manifest_corruption_is_rejected(self):
        data=fixture();data['tables']['items'][0]['payload']={'tampered':True}
        with self.assertRaises(ValueError):data_fingerprint(data)
    def test_manifest_dictionary_order_is_irrelevant(self):
        a=fixture();b=copy.deepcopy(a);b['manifest']=dict(reversed(list(b['manifest'].items())))
        self.assertEqual(data_fingerprint(a),data_fingerprint(b))
    def test_index_is_opt_in(self):
        data=fixture();envelope=self.preserve(data)
        with patch.dict(os.environ,{},clear=True):self.assertFalse(observe_snapshot_index(data,envelope,self.path))
        self.assertFalse(self.path.with_suffix('.index.json').exists())
    def test_index_binds_complete_unchanged_encrypted_backup_without_plaintext(self):
        data=fixture();envelope=self.preserve(data);before=self.path.read_bytes()
        with patch.dict(os.environ,{'REVIEW_BACKUP_OBSERVE_INDEX':'1'}):
            self.assertTrue(observe_snapshot_index(data,envelope,self.path))
        sidecar=self.path.with_suffix('.index.json');text=sidecar.read_text()
        self.assertNotIn('SYNTHETIC_SECRET_MARKER',text);self.assertNotIn('tables',json.loads(text))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(decrypt(json.loads(before),self.key),data)
        self.assertEqual(set(envelope),{'format','wrapped_key','nonce','ciphertext','plaintext_sha256'})
        self.assertEqual(verify(self.root),{'mode':'observe_only','complete_backups':1,'verified_indexes':1,'index_failures':0})
    def test_repeated_preserve_keeps_only_matching_latest_index(self):
        data=fixture()
        with patch.dict(os.environ,{'REVIEW_BACKUP_OBSERVE_INDEX':'1'}):
            for _ in range(3):self.assertTrue(observe_snapshot_index(data,self.preserve(data),self.path))
        self.assertEqual(len(list(self.path.parent.glob('*.index.json'))),1)
        self.assertEqual(verify(self.root)['verified_indexes'],1)
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
    def test_index_failure_retains_complete_backup_and_hides_error_details(self):
        data=fixture();envelope=self.preserve(data);before=self.path.read_bytes();messages=io.StringIO()
        with patch.dict(os.environ,{'REVIEW_BACKUP_OBSERVE_INDEX':'1'}),redirect_stdout(messages),patch('review_approval_backup.os.replace',side_effect=OSError('SYNTHETIC_SECRET_MARKER')):
            self.assertFalse(observe_snapshot_index(data,envelope,self.path))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(decrypt(json.loads(before),self.key),data)
        self.assertNotIn('SYNTHETIC_SECRET_MARKER',messages.getvalue())
        self.assertIn('warning',messages.getvalue());self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
    def test_stale_index_is_rejected_after_backup_changes(self):
        data=fixture()
        with patch.dict(os.environ,{'REVIEW_BACKUP_OBSERVE_INDEX':'1'}):observe_snapshot_index(data,self.preserve(data),self.path)
        self.preserve(data)
        self.assertEqual(verify(self.root)['index_failures'],1)
    def test_wrong_envelope_does_not_get_an_index(self):
        data=fixture();envelope=self.preserve(data);wrong=encrypt(data,self.public)
        with patch.dict(os.environ,{'REVIEW_BACKUP_OBSERVE_INDEX':'1'}),redirect_stdout(io.StringIO()):
            self.assertFalse(observe_snapshot_index(data,wrong,self.path))
        self.assertFalse(self.path.with_suffix('.index.json').exists())
    def test_missing_index_is_reported_without_reading_business_payload(self):
        self.preserve(fixture());self.assertEqual(verify(self.root)['index_failures'],1)

if __name__=='__main__':unittest.main()
