"""Owner requested removal of keyboards from two China Dec2 reports only."""
import os,json
from china_cloud_cost_control import Cache,stamp
import requests
ROOT='china_agent:owner_review_apply:2026-12-02:v1:buttons'
c=Cache();auth=c.get(ROOT+':approval')
assert auth and auth['owner_quote']=='И еще в ТГ нужно кнопки сделать неактивными у сегодняшних отчетов'
assert auth['chat_id']==-1004342917488 and auth['message_ids']==[1205,1206]
delivery=c.get('china_agent:advertising_delivery:2026-12-02:v1')
if isinstance(delivery,str):delivery=json.loads(delivery)
assert delivery['chat_id']==auth['chat_id']
for mid in auth['message_ids']:
 part=next(x for x in delivery['parts']if x['message_id']==mid and x['status']=='sent')
 assert part['receipt']['chat']['id']==auth['chat_id']and part['receipt']['from']['id']==8780468043
 key=ROOT+':message:'+str(mid);old=c.get(key)
 if old:
  assert old['status']=='verified','Existing uncertain edit: do not replay'
  continue
 assert c.create(key,dict(status='submitting',message_id=mid,chat_id=auth['chat_id'],submitted_at=stamp()))
 try:
  r=requests.post('https://api.telegram.org/bot'+os.environ['CHINA_TELEGRAM_BOT_TOKEN']+'/editMessageReplyMarkup',json=dict(chat_id=auth['chat_id'],message_id=mid,reply_markup=dict(inline_keyboard=[])),timeout=(10,40))
  j=r.json()
  if not j.get('ok'):
   assert r.status_code==400 and 'message is not modified'in j.get('description','').lower()
   receipt=dict(status='verified',already_empty=True,message_id=mid,chat_id=auth['chat_id'],verified_at=stamp(),telegram_response=j)
  else:
   out=j['result'];assert out['message_id']==mid and out['chat']['id']==auth['chat_id']and not out.get('reply_markup',{}).get('inline_keyboard')
   receipt=dict(status='verified',message_id=mid,chat_id=auth['chat_id'],verified_at=stamp(),receipt=out)
  c.put(key,receipt)
 except Exception as ex:
  c.put(key,dict(status='uncertain',message_id=mid,chat_id=auth['chat_id'],reason=type(ex).__name__,completed_at=stamp()));raise
c.put(ROOT+':execution',dict(status='verified',message_ids=auth['message_ids'],chat_id=auth['chat_id'],verified_at=stamp(),wb_writes=0,telegram_edits=2,new_messages=0))
print(json.dumps(dict(status='verified',message_ids=auth['message_ids'],new_messages=0)))
