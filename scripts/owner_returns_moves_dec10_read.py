"""Read the owner-selected return movements and map to China seller stock. No writes."""
import os,json,time,requests
from datetime import datetime,timezone
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
from china_moysklad_read import read_stock
ROOT='china_agent:owner_returns_moves:2026-12-10:v1'
def main():
 c=Cache();scope=c.get(ROOT+':approval');assert scope and scope['owner_id']==5122667182 and scope['names']==['00314','00315']
 prior=c.get(ROOT+':preflight')
 if prior:c.create(ROOT+':preflight:attempt1',prior)
 e=dict(status='reading',created_at=stamp(),moysklad_writes=0,wb_writes=0,telegram_calls=0)
 def save():c.put(ROOT+':preflight',e)
 def ms(path,params=None):
  r=requests.get('https://api.moysklad.ru/api/remap/1.2/'+path,params=params,headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN']},timeout=55);assert r.ok,'MSreadHTTP'+str(r.status_code);return r.json()
 def wb(host,path,method='GET',body=None):
  r=requests.request(method,'https://'+host+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55);assert r.ok,'WBreadHTTP'+str(r.status_code);time.sleep(.7);return r.json()
 try:
  validate_identity(c,WB());save()
  stores=ms('entity/store',{'limit':1000});assert stores['meta']['size']==len(stores['rows']);e['stores']=[dict(id=x['id'],name=x['name'],archived=x.get('archived',False))for x in stores['rows']]
  docs=ms('entity/move',{'filter':'moment>=2026-12-10 00:00:00;moment<=2026-12-10 23:59:59','limit':1000,'expand':'sourceStore,targetStore,organization'})
  assert docs['meta']['size']==len(docs['rows']);selected=[x for x in docs['rows']if x['name']in scope['names']]
  assert {x['id']for x in selected}==set(scope['document_ids'])
  assert len(selected)==2 and {x['name']for x in selected}==set(scope['names'])
  e['documents']=[]
  for d in selected:
   assert d['sourceStore']['meta']['href'].endswith('/c599b096-a784-11f1-0a80-15f1000f8193')
   assert not c.get('china_agent:return_move_stock:v1:doc:'+d['id']), 'Return already claimed or allocated'
   assert d['targetStore'].get('id',d['targetStore']['meta']['href'].rsplit('/',1)[-1])=='3c67619d-f25d-11ee-0a80-0c6f000a027a'and not d.get('deleted')
   ps=ms('entity/move/'+d['id']+'/positions',{'limit':1000,'expand':'assortment'})
   assert ps['meta']['size']==len(ps['rows']);assert all(x['quantity']>0 and x['quantity']==int(x['quantity'])for x in ps['rows'])
   e['documents'].append(dict(document=d,positions=ps['rows']))
  save()
  cards=[];cursor={'limit':100}
  for page in range(100):
   ans=wb('content-api.wildberries.ru','/content/v2/get/cards/list','POST',{'settings':{'cursor':cursor,'filter':{'withPhoto':-1}}});cards+=ans['cards']
   if ans['cursor']['total']<100:break
   cursor={k:ans['cursor'][k]for k in ('updatedAt','nmID')};cursor['limit']=100
  else:raise ValueError('Contentpagination')
  e['cards']=cards;e['warehouses']=wb('marketplace-api.wildberries.ru','/api/v3/warehouses')
  wanted={p['assortment'].get('article')for x in e['documents']for p in x['positions']}
  assert None not in wanted
  e['physical_before']=read_stock(sorted(wanted),'msk')if wanted else None
  e['status']='complete';e['completed_at']=stamp();save();print(json.dumps(dict(status='complete',documents=len(selected),unposted=sum(not x['document']['applicable']for x in e['documents']),wb_writes=0,moysklad_writes=0)))
 except Exception as ex:e.update(status='failed',reason=str(ex)[:250],completed_at=stamp());save();raise
if __name__=='__main__':main()
