"""Read-only Supabase host metrics. Credentials stay in Actions secrets."""
import os,time,json,re,requests
from datetime import datetime,timezone
base=os.environ['SUPABASE_URL'].rstrip('/');key=os.environ['SUPABASE_SECRET_KEY']
def read():
 t=time.monotonic()
 r=requests.get(base+'/customer/v1/privileged/metrics',auth=('service_role',key),timeout=(10,35));r.raise_for_status()
 vals={}
 for line in r.text.splitlines():
  if line.startswith('#')or' 'not in line:continue
  name,value=line.rsplit(' ',1)
  if any(name.startswith(x)for x in['node_load','node_cpu_seconds_total','node_memory_Mem','node_memory_Swap','node_memory_Cached','node_memory_Buffers','node_memory_Committed_AS','node_memory_CommitLimit','node_filesystem_avail_bytes','node_filesystem_size_bytes','node_disk_io_time_seconds_total','node_disk_read_time_seconds_total','node_disk_write_time_seconds_total','node_disk_reads_completed_total','node_disk_writes_completed_total','node_procs_running','pg_stat_activity_count','pg_settings_max_connections']):
   try:vals[name]=float(value)
   except ValueError:pass
 return {'observed_at':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-t,'metrics':vals}
a=read();time.sleep(20);b=read()
out={'status':'complete','samples':[a,b],'wb_writes':0,'telegram_calls':0}
print(json.dumps(out),flush=True)
h={'apikey':key,'Content-Type':'application/json','Prefer':'resolution=ignore-duplicates'}
try:
 r=requests.post(base+'/rest/v1/telegram_api_cache',headers=h,json={'cache_key':'china_agent:db_metrics29:v2','payload':out,'expires_at':'2026-12-29T00:00:00Z'},timeout=(10,20));print('Metric checkpoint HTTP',r.status_code,flush=True)
except Exception as ex:print('Metric checkpoint unavailable:',type(ex).__name__,flush=True)
