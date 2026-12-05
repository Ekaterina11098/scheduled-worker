"""Read own China completed outcomes and official WB packed dimensions; no writes to business apps."""
import os,json,time,io,requests
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
from pypdf import PdfReader
ROOT='china_agent:owner_gaps15:2026-12-05:v1'
IDS={1473242587,1473242760,1473243239,1473243439,1473243907,1473244000,1473244335,1473244344,1473244353,1473244989,1473245000,1594295903,1900202932,1900197978,2344552267}
def unpack(v):
 result=v.get('result',v)
 if 'error'in v or result.get('isError'):raise ValueError('MCP tool error')
 texts=[x['text']for x in result.get('content',[])if x.get('type')=='text']
 return json.loads(texts[0])if texts else result
def main():
 c=Cache()
 if c.get(ROOT+':live'):return
 validate_identity(c,WB());out=dict(status='reading',created_at=stamp(),data={},errors={},wb_writes=0,telegram_calls=0)
 def save():c.put(ROOT+':live',out)
 save()
 try:
  ses=requests.Session();h={'Accept':'application/json, text/event-stream','Content-Type':'application/json'};url='https://mcp.mpstats.io/mcp';params={'token':os.environ['MPSTATS_API_TOKEN']}
  def call(method,args):
   r=ses.post(url,params=params,json=dict(jsonrpc='2.0',id=str(time.time()),method=method,params=args),headers=h,timeout=85);assert r.ok,'MCP HTTP '+str(r.status_code)
   if r.headers.get('mcp-session-id'):h['Mcp-Session-Id']=r.headers['mcp-session-id']
   try:return r.json()
   except ValueError:return [json.loads(z[5:].strip())for z in r.text.splitlines()if z.startswith('data:')][-1]
  call('initialize',dict(protocolVersion='2024-11-05',capabilities={},clientInfo=dict(name='veschi-readonly',version='1')))
  cabinets=unpack(call('tools/call',dict(name='lk_wb_cabinets',arguments=dict(action='list'))))
  assert len([r for r in cabinets if r['id']==10026946 and r['name']=='VESCHI Гонконг'and r['valid']])==1
  selection=unpack(call('tools/call',dict(name='lk_wb_cabinets',arguments=dict(action='select',id=10026946))));out['data']['scope_selection']=selection;save()
  args=dict(date_from='2026-10-01',date_to='2026-12-04',start_row=0,end_row=1500)
  for attempt in range(3):
   raw=unpack(call('tools/call',dict(name='lk_wb_products',arguments=args)));out['data']['products_attempt']=raw;save()
   def find(node):
    if isinstance(node,dict):
     if isinstance(node.get('data'),list)and all(isinstance(z,dict)and'nm_id'in z for z in node['data']):return node
     for z in node.values():
      found=find(z)
      if found is not None:return found
    return None
   block=find(raw)
   if block is not None:
    scope=raw.get('cabinet_scope')or block.get('cabinet_scope')
    assert scope and '10026946'in json.dumps(scope),'China cabinet_scope absent'
    rows=block['data'];total=block.get('total',len(rows));assert total<=len(rows),'MPStats pagination incomplete'
    out['data']['own']=dict(rows=[r for r in rows if r['nm_id']in IDS],period_from=args['date_from'],period_to=args['date_to'],observed_at=stamp(),cabinet_scope=scope,complete=True,total=total,source='MPStats lk_wb_products');save();break
   time.sleep(25)
  else:raise ValueError('MPStats report not ready')
 except Exception as ex:out['errors']['own']=type(ex).__name__+': '+str(ex).split('http')[0][:140];save()
 try:
  url='https://static-basket-02.wbbasket.ru/vol20/offers/prd/product_cn/latest.pdf'
  r=requests.get(url,timeout=65);assert r.ok
  pdf=PdfReader(io.BytesIO(r.content));pages=[]
  for i,page in enumerate(pdf.pages):
   txt=page.extract_text()or''
   if '13.1.11'in txt or 'стоимость доставки первого'in txt or 'объем упаковки'in txt and 'Юан'in txt:pages.append(dict(page=i+1,text=txt))
  out['data']['official_tariff']=dict(url=url,observed_at=stamp(),pages=pages);save()
 except Exception as ex:out['errors']['tariff']=type(ex).__name__;save()
 try:
  cards=[]
  for nm in(1900197978,2344552267):
   r=requests.post('https://content-api.wildberries.ru/content/v2/get/cards/list',headers={'Authorization':os.environ['WB_TOKEN_3']},json=dict(settings=dict(cursor=dict(limit=100),filter=dict(textSearch=str(nm),withPhoto=-1))),timeout=55);assert r.ok
   found=[x for x in r.json()['cards']if x['nmID']==nm];assert len(found)==1
   cards.append({k:found[0].get(k)for k in('nmID','vendorCode','dimensions','sizes')});time.sleep(1)
  out['data']['cards']=dict(rows=cards,observed_at=stamp());save()
 except Exception as ex:out['errors']['cards']=type(ex).__name__;save()
 out.update(status='complete'if not out['errors']else'partial',observed_at=stamp());save()
 print(json.dumps(dict(status=out['status'],errors=out['errors'],wb_writes=0)))
if __name__=='__main__':main()
