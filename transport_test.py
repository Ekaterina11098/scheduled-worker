import json,os,sys,contextlib,io
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parent/'review-approval-preparation'))
import review_handler_backup as b
from test_persistent_backup import Connection
phase,handler,cabinet=sys.argv[1:]
root=Path('synthetic-cache');root.mkdir(exist_ok=True)
os.environ['REVIEW_HANDLER_CACHE_ROOT']=str(root)
h=b.HandlerBackup(SimpleNamespace(pg=True,conn=Connection()),b'synthetic-only','synthetic-project',handler,[cabinet])
if phase in ('restore','seed'):assert h.capture_source.cache_status=='restored','Transport did not provide a decryptable cache'
data=h.capture_source.capture();h.capture_source.save_cache()
assert len(data['tables'])==6
print(json.dumps(dict(phase=phase,handler=handler,cabinet=cabinet,cache_status=h.capture_source.cache_status,manifest=data['manifest'])))

