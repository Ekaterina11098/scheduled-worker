"""Owner: remove two Dec6 report keyboards, revoke old plans, send one completion notice. No WB."""
import os,copy,json,requests
from datetime import datetime,timezone
from urllib.parse import urlparse
from china_cloud_cost_control import Cache,stamp
ROOT='china_agent:owner_close_reports:2026-12-06:v1'
CHAT=-1004342917488
BOT=8780468043
TEXT='Изменения по рекламным кампаниям и бюджетам выполнены после детального разбора и проверены в WB. Кнопки утренних отчётов отключены.'
TARGETS=[(1225,'d9ce93d7133b843b8c401c2d','daily-2026-12-06-drr-0'),(1226,'9d22302c096dff5a6c9adaa5','daily-2026-12-06-budgets-1')]
def main():
 assert os.environ.get('GITHUB_REPOSITORY')=='Ekaterina11098/scheduled-worker'and os.environ.get('GITHUB_REF')=='refs/heads/main'
 c=Cache();a=c.get(ROOT+':approval')
 assert a and a['owner_id']==5122667182 and a['telegram_authorized']is True and a['message_ids']==[1225,1226]and a['text']==TEXT
 assert datetime.now(timezone.utc)<datetime.fromisoformat(a['expires_at'])
 execution=c.get('china_agent:owner_package_apply:2026-12-06:v1:execution')
 assert execution['status']=='verified'and execution['total_funded_cny']==3150
 if c.get(ROOT+':execution'):print('Existing Telegram journal; no blind retry');return
 e=dict(status='working',created_at=stamp(),parts=[],wb_writes=0,telegram_calls=0)
 assert c.create(ROOT+':execution',e)
 original=requests.sessions.Session.request;permit=None;token=os.environ['CHINA_TELEGRAM_BOT_TOKEN']
 def guard(session,method,url,*args,**kw):
  u=urlparse(url);m=method.upper()
  private=url.startswith(c.url)and m in('GET','POST','PATCH')
  telegram=permit is not None and u.hostname=='api.telegram.org'and m=='POST'and u.path.rsplit('/',1)[-1]==permit[0]and kw.get('json')==permit[1]
  assert private or telegram,'Outside owner Telegram-only scope'
  return original(session,method,url,*args,**kw)
 requests.sessions.Session.request=guard
 def save():c.put(ROOT+':execution',e)
 def tg(label,method,body):
  nonlocal permit
  assert c.get(ROOT+':approval')==a
  key=ROOT+':step:'+label;j=dict(status='submitting',method=method,request=body,submitted_at=stamp())
  assert c.create(key,j),'Telegram step exists; do not resend'
  e['parts'].append(key);e['telegram_calls']+=1;save();permit=(method,body)
  try:
   rr=requests.post('https://api.telegram.org/bot'+token+'/'+method,json=body,timeout=(10,45));result=rr.json()
   if method=='editMessageReplyMarkup'and rr.status_code==400 and 'message is not modified'in str(result.get('description','')).lower():
    j.update(status='verified_already_absent',receipt=result,verified_at=stamp());c.put(key,j);return result
   assert rr.ok and result.get('ok')is True,'Telegram request rejected'
   msg=result['result'];assert msg['chat']['id']==CHAT and msg['from']['id']==BOT
   if method=='editMessageReplyMarkup':assert msg['message_id']==body['message_id']and not msg.get('reply_markup',{}).get('inline_keyboard')
   else:assert msg['text']==TEXT and isinstance(msg['message_id'],int)
   j.update(status='verified',receipt=result,verified_at=stamp());c.put(key,j);return result
  except Exception as ex:
   j.update(status='uncertain',reason=type(ex).__name__);c.put(key,j);raise
  finally:permit=None
 try:
  for mid,t,pid in TARGETS:
   binding=c.get('china_agent:report_buttons:v1:message:'+str(mid))
   assert binding['chat_id']==CHAT and binding['bot_id']==BOT and binding['token']==t and binding['plan_id']==pid
   parentkey='china_agent:loss_plan:v1:'+pid;parent=c.get(parentkey);assert parent['plan_id']==pid
   parent.update(status='revoked',invalidated_at=stamp(),invalidated_reason='Owner: execution completed after detailed review; obsolete report actions must not repeat',resolved_by_execution='china_agent:owner_package_apply:2026-12-06:v1:execution');c.put(parentkey,parent)
   pk='china_agent:report_buttons:v1:plan:'+t;p=c.get(pk);assert p['plan_id']==pid
   p.update(status='closed',closed_at=stamp(),closed_reason='Owner requested removal after detailed review and verified execution');c.put(pk,p)
   tg('keyboard:'+str(mid),'editMessageReplyMarkup',dict(chat_id=CHAT,message_id=mid,reply_markup=dict(inline_keyboard=[])))
   binding.update(buttons_disabled_at=stamp(),buttons_disabled_receipt=ROOT+':step:keyboard:'+str(mid));c.put('china_agent:report_buttons:v1:message:'+str(mid),binding)
  result=tg('notice','sendMessage',dict(chat_id=CHAT,text=TEXT,disable_web_page_preview=True))
  e.update(status='verified',notice_message_id=result['result']['message_id'],message_ids=[1225,1226],verified_at=stamp());save()
  print(json.dumps(dict(status=e['status'],notice_message_id=e['notice_message_id'],keyboards_removed=[1225,1226],wb_writes=0)))
 except Exception as ex:
  e.update(status='needs_reconciliation',reason=type(ex).__name__,completed_at=stamp());save();raise
 finally:requests.sessions.Session.request=original
if __name__=='__main__':main()
