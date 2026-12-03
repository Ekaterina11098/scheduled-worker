"""Read-only acceptance check for optional backup fingerprint sidecars."""
import hashlib,json,os,re,sys
from pathlib import Path

def verify(root):
    root=Path(root)
    backups=[root/'review-approval-output'/'approval-supplement.aes.json',
             root/'stock-deploy-proof'/'approved-publication-backup.aes.json']
    available=verified=failures=0
    for target in backups:
        if not target.is_file():continue
        available+=1
        try:
            sidecar=target.with_suffix('.index.json')
            if sidecar.stat().st_size>8192:raise ValueError('Index too large')
            data=json.loads(sidecar.read_text(encoding='utf-8'))
            if data['format']!='review-backup-observation-index-v1' or data['mode']!='observe_only':
                raise ValueError('Index mode mismatch')
            if data['backup_file']!=target.name:raise ValueError('Backup identity mismatch')
            for key in ('data_sha256','plaintext_sha256','encrypted_file_sha256'):
                if not re.fullmatch('[0-9a-f]{64}',data[key]):raise ValueError('Invalid digest')
            with target.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
            if actual!=data['encrypted_file_sha256']:raise ValueError('Stale or corrupt sidecar')
            verified+=1
        except Exception:failures+=1
    return {'mode':'observe_only','complete_backups':available,
            'verified_indexes':verified,'index_failures':failures}

if __name__=='__main__':
    result=verify(os.environ['RUNNER_TEMP'])
    print(json.dumps(result,sort_keys=True))
    if result['index_failures']:raise SystemExit(1)
