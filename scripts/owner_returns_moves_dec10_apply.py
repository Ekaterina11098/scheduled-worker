"""Post only owner-selected unposted return moves, add full returned units to China once."""
import os,json,time,copy,collections,requests
from datetime import datetime,timezone
from china_cloud_cost_control import Cache,stamp,WB,validate_identity
ROOT='china_agent:owner_returns_moves:2026-12-10:v1'
def main():
 c=Cache();auth=c.get(ROOT+':approval');pre=c.get(ROOT+':preflight')
 assert auth and auth['execution_authorized']and auth['owner_id']==5122667182 and auth['full_quantity']and not auth['recalculate_need']
 assert datetime.now(timezone.utc)<datetime.fromisoformat(auth['expires_at'])
 assert pre and pre['status']=='complete'
 assert {x['document']['id']for x in pre['documents']}==set(auth['document_ids'])
 assert (datetime.now(timezone.utc)-datetime.fromisoformat(pre['completed_at'])).total_seconds()<600
 prior=c.get(ROOT+':execution')
 if prior:print('Existing execution; no replay');return
 e=dict(status='preflight',started_at=stamp(),moysklad_writes=0,wb_writes=0,telegram_calls=0,documents=[],steps={})
 assert c.create(ROOT+':execution',e)
 def save():c.put(ROOT+':execution',copy.deepcopy(e))
 def ms(path,method='GET',body=None,params=None):
  assert path.startswith(('entity/move/','entity/store/'))or path=='entity/move'
  if method!='GET':assert method=='PUT'and body=={'applicable':True}and path in {'entity/move/'+x['document']['id']for x in pre['documents']if not x['document']['applicable']}
  r=requests.request(method,'https://api.moysklad.ru/api/remap/1.2/'+path,json=body,params=params,headers={'Authorization':'Bearer '+os.environ['MOYSKLAD_API_TOKEN']},timeout=55)
  assert r.ok,'MSHTTP'+str(r.status_code);return r.json()
 wh=auth['china_warehouse_id']
 def wb(path,method='GET',body=None):
  assert method=='GET'and path=='/api/v3/warehouses'or method in('POST','PUT')and path=='/api/v3/stocks/'+str(wh)
  r=requests.request(method,'https://marketplace-api.wildberries.ru'+path,json=body,headers={'Authorization':os.environ['WB_TOKEN_3']},timeout=55);assert r.ok,'WBHTTP'+str(r.status_code)
  return r.json()if r.content else None
 def stocks(ids):
  z=wb('/api/v3/stocks/'+str(wh),'POST',{'chrtIds':ids})['stocks'];out={p['chrtId']:p['amount']for p in z}
  assert len(z)==len(out)and set(out)==set(ids)and all(type(x)is int and x>=0 for x in out.values()),'Stock read coverage incomplete'
  return out
 def signature(ps):return sorted((x['assortment']['meta']['href'].split('?')[0],x['quantity'])for x in ps)
 def positions(id):
  z=ms('entity/move/'+id+'/positions',params={'limit':1000,'expand':'assortment'});assert z['meta']['size']==len(z['rows']);return z['rows']
 def claim_step(label,request):
  key=ROOT+':step:'+label;assert c.create(key,dict(status='submitting',request=request,submitted_at=stamp())),'Never replay write'
  e['steps'][label]=key;save();return key
 try:
  validate_identity(c,WB());warehouses=wb('/api/v3/warehouses')
  matched=[x for x in warehouses if x['id']==wh and not x.get('isDeleting')];assert len(matched)==1;assert matched[0]['name']=='МСК-КИТАЙ'
  counts=collections.Counter();docs=[]
  for x in pre['documents']:
   old=x['document'];d=ms('entity/move/'+old['id'])
   assert d['name']in auth['names']and d['moment'][:10]==auth['date_msk']and d['targetStore']['meta']['href'].endswith('/3c67619d-f25d-11ee-0a80-0c6f000a027a')
   assert d['applicable']==old['applicable']and d['updated']==old['updated']and d['sourceStore']==old['sourceStore'],'Document changed since preflight'
   ps=positions(d['id']);assert signature(ps)==signature(x['positions'])
   assert not c.get('china_agent:return_move_stock:v1:doc:'+d['id']),'Source move already allocated or claimed'
   docs.append((d,ps))
   for p in ps:
    assert p['quantity']>0 and p['quantity']==int(p['quantity']);a=p['assortment'].get('article');assert a;counts[a]+=int(p['quantity'])
  if not docs:e.update(status='verified',completed_at=stamp(),quantity_added=0,reason='All selected moves already posted; no stock replay');save();return
  changes=[];issues=[]
  for article,qty in counts.items():
   found=[p for p in pre['cards']if p['vendorCode'].casefold()==article.casefold()]
   if len(found)!=1 or len(found[0]['sizes'])!=1:issues.append(dict(article=article,quantity=qty,matches=len(found)));continue
   card=found[0];changes.append(dict(article=article,delta=qty,nm_id=card['nmID'],chrt_id=card['sizes'][0]['chrtID']))
  assert not issues,'Missing or ambiguous China cards: '+','.join(x['article']for x in issues)
  ids=[x['chrt_id']for x in changes];assert len(ids)==len(set(ids));before=stocks(ids)
  for x in changes:x.update(before=before[x['chrt_id']],after=before[x['chrt_id']]+x['delta'])
  e.update(changes=changes,quantity_added=sum(counts.values()),positions=len(changes),warehouse=matched[0]);save()
  # All mappings validated before posting. Each document and write has a durable once-only claim.
  for d,ps in docs:
   assert c.create('china_agent:return_move_stock:v1:doc:'+d['id'],dict(status='claimed',owner_execution_key=ROOT+':execution',claimed_at=stamp(),quantity=sum(p['quantity']for p in ps)))
   current=ms('entity/move/'+d['id']);assert current['applicable']==d['applicable']and current['updated']==d['updated'];assert signature(positions(d['id']))==signature(ps)
   if current['applicable']:
    e['documents'].append(dict(id=d['id'],name=d['name'],status='already_posted_verified',quantity=sum(p['quantity']for p in ps)));save();continue
   key=claim_step('post:'+d['id'],dict(method='PUT',document_id=d['id'],body={'applicable':True}));e['moysklad_writes']+=1;save()
   ms('entity/move/'+d['id'],'PUT',{'applicable':True});after=ms('entity/move/'+d['id'])
   assert after['applicable']is True and after['sourceStore']==d['sourceStore']and after['targetStore']==d['targetStore']and signature(positions(d['id']))==signature(ps),'Posted move readback mismatch'
   c.put(key,dict(status='verified',before=d,after={str(k):v for k,v in after.items()},verified_at=stamp()));e['documents'].append(dict(id=d['id'],name=d['name'],status='verified_posted',quantity=sum(p['quantity']for p in ps)));save()
  assert stocks(ids)==before,'Stock changed concurrently; do not overwrite or add twice'
  body={'stocks':[{'chrtId':x['chrt_id'],'amount':x['after']}for x in changes]}
  key=claim_step('china_stock',dict(method='PUT',warehouse_id=wh,body=body));e['wb_writes']+=1;save();wb('/api/v3/stocks/'+str(wh),'PUT',body)
  c.put(key,dict(status='accepted',request=body,accepted_at=stamp()))
  for delay in (1,3,6,12):
   time.sleep(delay);after=stocks(ids)
   if all(after[x['chrt_id']]==x['after']for x in changes):break
  assert all(after[x['chrt_id']]==x['after']for x in changes),'WB stock readback mismatch; no repeated write'
  for x in changes:x['verified_amount']=after[x['chrt_id']]
  e.update(status='verified',verified_at=stamp(),completed_at=stamp(),changes=changes);save();c.put(key,dict(status='verified',request=body,after=after,verified_at=stamp()))
  for d,ps in docs:c.put('china_agent:return_move_stock:v1:doc:'+d['id'],dict(status='verified',owner_execution_key=ROOT+':execution',verified_at=stamp(),warehouse_id=wh,quantity=sum(p['quantity']for p in ps)))
  print(json.dumps(dict(status='verified',quantity_added=e['quantity_added'],positions=len(changes),moysklad_writes=e['moysklad_writes'],wb_writes=e['wb_writes'],telegram_calls=0)))
 except Exception as ex:e.update(status='uncertain'if e['moysklad_writes']or e['wb_writes']else'blocked',reason=str(ex)[:350],completed_at=stamp());save();raise
if __name__=='__main__':main()
