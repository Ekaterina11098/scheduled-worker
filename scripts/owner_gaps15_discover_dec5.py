"""Read-only missing product evidence discovery; secrets never enter output."""
import os,json,time,requests
from china_cloud_cost_control import Cache,stamp
ROOT='china_agent:owner_gaps15:2026-12-05:v1'
def main():
 c=Cache()
 if c.get(ROOT+':mpstats_discovery'):return
 out=dict(status='reading',observed_at=stamp(),wb_writes=0,telegram_calls=0)
 try:
  secret=os.environ['MPSTATS_API_TOKEN'];assert secret
  url='https://mcp.mpstats.io/mcp';params={'token':secret}
  ses=requests.Session();h={'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
  def call(method,args=None):
   body=dict(jsonrpc='2.0',id=method,method=method)
   if args is not None:body['params']=args
   r=ses.post(url,params=params,json=body,headers=h,timeout=80);assert r.ok,'MCP HTTP '+str(r.status_code)
   if r.headers.get('mcp-session-id'):h['Mcp-Session-Id']=r.headers['mcp-session-id']
   if not r.content:return {}
   try:return r.json()
   except ValueError:
    rows=[json.loads(line[5:].strip())for line in r.text.splitlines()if line.startswith('data:')];return rows[-1]
  init=call('initialize',dict(protocolVersion='2024-11-05',capabilities={},clientInfo=dict(name='veschi-readonly',version='1')))
  assert 'error'not in init
  listing=call('tools/list',{})
  tools=listing.get('result',{}).get('tools',[]);allowed=[t for t in tools if t['name']in('lk_wb_cabinets','lk_wb_products')]
  out['tools']=allowed
  assert {t['name']for t in allowed}=={'lk_wb_cabinets','lk_wb_products'}
  out['cabinets']=call('tools/call',dict(name='lk_wb_cabinets',arguments={'action':'list'}));out.update(status='complete',observed_at=stamp())
 except Exception as ex:out.update(status='unavailable',reason=type(ex).__name__+': '+str(ex).split('http')[0][:140])
 assert c.create(ROOT+':mpstats_discovery',out)
 print(json.dumps(dict(status=out['status'],wb_writes=0)))
if __name__=='__main__':main()
