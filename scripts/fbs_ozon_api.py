"""Ozon FBS read-only API adapter; retries only safe reads, never document writes."""
import os,json,urllib.request,urllib.error,time,socket
from fbs_document_chain import Stop

_READ_ENDPOINTS={"/v2/posting/fbs/act/list","/v2/posting/fbs/act/get-postings","/v3/posting/fbs/get"}
_TRANSIENT={429,500,502,503,504}
def ozon(path,body):
 if path not in _READ_ENDPOINTS:raise Stop("Ozon endpoint is not read-only allowlisted")
 url=os.environ["SUPABASE_URL"].rstrip("/")+"/functions/v1/fbs-ozon-read"
 headers={"x-fbs-backend-key":os.environ["SUPABASE_SECRET_KEY"],"Content-Type":"application/json"}
 payload=json.dumps({"path":path,"body":body}).encode()
 for attempt in range(3):
  req=urllib.request.Request(url,method="POST",headers=headers,data=payload)
  try:
   with urllib.request.urlopen(req,timeout=40) as response:answer=json.load(response)
  except urllib.error.HTTPError as error:
   if error.code not in _TRANSIENT or attempt==2:
    raise Stop("Ozon gateway HTTP_"+str(error.code)) from None
  except (urllib.error.URLError,TimeoutError,socket.timeout):
   if attempt==2:raise Stop("Ozon read-only gateway transport uncertain") from None
  else:
   if answer.get("upstream_status")==200:
    return answer["data"]
   code=answer.get("upstream_status")
   if code not in _TRANSIENT or attempt==2:
    raise Stop("Ozon API HTTP_"+str(code)+" "+str(answer.get("data",{}).get("message","validation failure")))
  time.sleep(2*(attempt+1))
