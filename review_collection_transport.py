"""Bounded retries only for China WB reads that never established a connection."""
import time
from urllib.parse import urlsplit
from requests.exceptions import ConnectTimeout
def china_read_request(original,session,method,url,*args,sleep=time.sleep,**kwargs):
    if method.upper()!='GET' or urlsplit(str(url)).hostname!='feedbacks-api.wildberries.ru':
        return original(session,method,url,*args,**kwargs)
    kwargs['timeout']=(10,20)
    for attempt in range(3):
        try:return original(session,method,url,*args,**kwargs)
        except ConnectTimeout:
            if attempt==2:raise
            sleep(attempt+1)
