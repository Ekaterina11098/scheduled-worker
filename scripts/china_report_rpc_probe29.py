import requests,os,time,json
base=os.environ['SUPABASE_URL'].rstrip('/');h={'apikey':os.environ['SUPABASE_SECRET_KEY'],'Content-Type':'application/json'}
for limit in [25,5,1]:
 t=time.monotonic()
 r=requests.post(base+'/rest/v1/rpc/china_advertising_execution_history_v1',headers=h,json={'p_since':'2026-11-15','p_offset':0,'p_limit':limit},timeout=(10,35))
 print(json.dumps({'limit':limit,'http':r.status_code,'seconds':time.monotonic()-t,'bytes':len(r.content),'error':r.text[:1000]if not r.ok else None,'rows':len(r.json())if r.ok else None}),flush=True)
