"""Private WB China photo export. No WB mutations, models or public artifacts."""
import collections
import datetime as dt
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
import requests
from PIL import Image
from content_photo_drive import Delivery as DriveDelivery

PROJECT = 'abxgjoqlddhtcmjcjwxw'
ROOT = 'content_photo_bridge:v1:'
BUCKET = 'owner-media-recovery'
STORAGE_ROOT = 'content-photo-bridge/v1/'
MAX_FILES = 600
MAX_BYTES = 100 * 1024 * 1024
URL_TTL = 3600
STORAGE_BUDGET = 256 * 1024 * 1024

class Stop(Exception):
    pass

def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def valid_request(value):
    if value.get('operation','source') not in ('source','gallery'):
        raise Stop('operation_not_supported')
    if value.get('cabinet') != 'china':
        raise Stop('cabinet_not_supported')
    articles, family = value.get('articles') or [], value.get('family')
    if bool(articles) == bool(family):
        raise Stop('choose_articles_or_family')
    if not isinstance(articles,list) or len(articles)>60 or any(not isinstance(s,str) or not re.fullmatch(r'[\w .-]{1,120}',s) for s in articles):
        raise Stop('invalid_articles')
    if family and (not isinstance(family,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{1,39}',family)):
        raise Stop('invalid_family')
    limit = value.get('max_photos',24)
    if type(limit) is not int or not 1 <= limit <= 24:
        raise Stop('invalid_photo_limit')
    return articles,family,limit

def select_cards(cards, request):
    articles,family,limit = valid_request(request)
    by_nm = {}
    for card in cards:
        nm = card.get('nmID')
        if type(nm) is not int or nm <= 0 or nm in by_nm:
            raise Stop('invalid_or_duplicate_card_identity')
        by_nm[nm]=card
    wanted={s.casefold() for s in articles}
    selected=[c for c in cards if str(c.get('vendorCode','')).casefold() in wanted] if articles else [c for c in cards if len(str(c.get('vendorCode','')).split('-'))>1 and c['vendorCode'].split('-')[1].casefold()==family.casefold()]
    counts=collections.Counter(str(c['vendorCode']).casefold() for c in selected)
    if any(n!=1 for n in counts.values()):
        raise Stop('ambiguous_article')
    if articles and set(counts) != {s.casefold() for s in articles}:
        raise Stop('requested_articles_missing')
    if not selected or len(selected)>60:
        raise Stop('selection_empty_or_too_large')
    selected.sort(key=lambda c:(c['vendorCode'].casefold(),c['nmID']))
    if any(not isinstance(c.get('photos'),list) or not c['photos'] for c in selected):
        raise Stop('card_without_photos')
    if sum(min(limit,len(c['photos'])) for c in selected)>MAX_FILES:
        raise Stop('photo_count_limit_select_smaller_batch')
    return selected,limit

def photo_url(photo):
    url=photo.get('big') or photo.get('c516x688')
    parsed=urllib.parse.urlsplit(url or '')
    if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port or not re.fullmatch(r'basket-\d+\.(?:wbbasket\.ru|wbcontent\.net)',parsed.hostname or ''):
        raise Stop('unexpected_photo_host')
    if not re.fullmatch(r'/vol\d+/part\d+/\d+/images/(?:big|c516x688)/\d+\.(?:webp|jpg|jpeg|png)',parsed.path) or parsed.query or parsed.fragment:
        raise Stop('unexpected_photo_path')
    return url

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise Stop('redirect_prohibited')

class Client:
    def __init__(self):
        self.base=os.environ['SUPABASE_URL'].rstrip('/')
        if self.base!='https://'+PROJECT+'.supabase.co':raise Stop('project_mismatch')
        self.key=os.environ['SUPABASE_SECRET_KEY']
        self.opener=urllib.request.build_opener(NoRedirect())
        self.last_wb=0
    def call(self,url,method='GET',body=None,headers=None,limit=MAX_BYTES,auth=True):
        headers=dict(headers or {})
        if auth and url.startswith(self.base+'/'):
            headers['apikey']=self.key
            if not self.key.startswith('sb_secret_'):headers['Authorization']='Bearer '+self.key
        data=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else None
        if body is not None and not isinstance(body,bytes):headers['Content-Type']='application/json'
        req=urllib.request.Request(url,data=data,headers=headers,method=method)
        wb_read = url == 'https://content-api.wildberries.cn/content/v2/get/cards/list'
        storage = url.startswith(self.base+'/storage/v1/object/')
        storage_upsert = storage and method == 'POST' and headers.get('x-upsert') == 'true'
        storage_sign = url.startswith(self.base+'/storage/v1/object/sign/') and method == 'POST'
        retryable = method=='GET' or wb_read or storage_upsert or storage_sign
        if wb_read:
            transport_code = 'transport_error_wb_catalog'
        elif storage and method == 'POST':
            transport_code = 'transport_error_storage_post'
        elif storage:
            transport_code = 'transport_error_storage_read'
        elif url.startswith(self.base+'/'):
            transport_code = 'transport_error_private_queue'
        elif method == 'GET':
            transport_code = 'transport_error_media_read'
        else:
            transport_code = 'transport_error'
        for attempt in range(3):
            try:
                with requests.request(method,url,data=data,headers=headers,timeout=(20,90),allow_redirects=False,stream=True) as response:
                    if 300<=response.status_code<400:raise Stop('redirect_prohibited')
                    if response.status_code in (429,500,502,503,504) and retryable and attempt<2:
                        time.sleep(2*(attempt+1));continue
                    if response.status_code>=400:raise Stop('http_'+str(response.status_code))
                    chunks=[];size=0
                    for chunk in response.iter_content(65536):
                        size+=len(chunk)
                        if size>limit:raise Stop('response_size_limit')
                        chunks.append(chunk)
                    return b''.join(chunks)
            except urllib.error.HTTPError as error:
                if error.code in (429,500,502,503,504) and retryable and attempt<2:
                    time.sleep(2*(attempt+1));continue
                raise Stop('http_'+str(error.code)) from None
            except (TimeoutError,urllib.error.URLError,http.client.IncompleteRead,ConnectionError,requests.exceptions.RequestException):
                if retryable and attempt<2:time.sleep(2*(attempt+1));continue
                raise Stop(transport_code) from None
    def cache(self,query,method='GET',body=None,prefer='return=representation'):
        raw=self.call(self.base+'/rest/v1/telegram_api_cache?'+urllib.parse.urlencode(query),method,body,{'Prefer':prefer})
        return json.loads(raw) if raw else []
    def get(self,key):
        rows=self.cache({'cache_key':'eq.'+key,'select':'payload'})
        if len(rows)>1:raise Stop('duplicate_cache_record')
        return rows[0]['payload'] if rows else None
    def put(self,key,payload):
        if not key.startswith(ROOT):raise Stop('cache_scope')
        expiry='2030-01-01T00:00:00Z' if key.startswith((ROOT+'artifact:',ROOT+'gallery_asset:')) else (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=8)).isoformat()
        body={'cache_key':key,'payload':payload,'updated_at':stamp(),'expires_at':expiry}
        self.cache({'on_conflict':'cache_key'},'POST',body,'resolution=merge-duplicates,return=representation')
        if self.get(key)!=payload:raise Stop('cache_readback_mismatch')
    def claim(self,ident):
        body={'cache_key':ROOT+'claim:'+ident,'payload':{'at':stamp(),'run_id':os.environ.get('GITHUB_RUN_ID')},'updated_at':stamp(),'expires_at':'2030-01-01T00:00:00Z'}
        return bool(self.cache({'on_conflict':'cache_key'},'POST',body,'resolution=ignore-duplicates,return=representation'))
    def catalog(self, text_search=None):
        filters={'withPhoto':-1}
        if text_search is not None:filters['textSearch']=text_search
        cursor={'limit':100};cards=[];seen=set()
        for page in range(40):
            time.sleep(max(0,1-(time.monotonic()-self.last_wb)));self.last_wb=time.monotonic()
            body={'settings':{'sort':{'ascending':True},'cursor':cursor,'filter':filters}}
            raw=self.call('https://content-api.wildberries.cn/content/v2/get/cards/list','POST',body,{'Authorization':os.environ['WB_TOKEN_3']},limit=8_000_000)
            data=json.loads(raw);data=data.get('data',data) if 'cards' not in data else data
            rows=data['cards']
            if not isinstance(rows,list):raise Stop('invalid_card_page')
            cards.extend(rows)
            if len(rows)<100:return cards
            marker=(data['cursor']['updatedAt'],data['cursor']['nmID'])
            if marker in seen:raise Stop('pagination_loop')
            seen.add(marker);cursor={'limit':100,'updatedAt':marker[0],'nmID':marker[1]}
        raise Stop('incomplete_catalog')
    def storage_upload(self,path,raw,mime):
        if not path.startswith(STORAGE_ROOT):raise Stop('storage_scope')
        encoded=urllib.parse.quote(BUCKET+'/'+path,safe='/')
        self.call(self.base+'/storage/v1/object/'+encoded,'POST',raw,{'Content-Type':mime,'x-upsert':'true'},limit=10000)
    def signed_url(self,path):
        raw=self.call(self.base+'/storage/v1/object/sign/'+urllib.parse.quote(BUCKET+'/'+path,safe='/'),'POST',{'expiresIn':URL_TTL},limit=10000)
        value=json.loads(raw)['signedURL']
        if not value.startswith('/object/sign/'+BUCKET+'/'):raise Stop('unexpected_signed_path')
        return self.base+'/storage/v1'+value
    def drive_upload(self,ident,raw):
        credentials=json.loads(self.call(self.base+'/rest/v1/rpc/content_photo_drive_credentials','POST',{}))
        def transport(method,url,**kwargs):
            try:return requests.request(method,url,**kwargs)
            except requests.exceptions.RequestException:raise ConnectionError('drive_transport') from None
        return DriveDelivery(credentials,transport).upload(ident,raw)
    def reserve_archive(self,ident,path,size,images=None):
        rows=self.cache({'cache_key':'like.'+ROOT+'artifact:*','payload->>status':'neq.deleted','select':'cache_key,payload','limit':1000})
        if len(rows)>=1000:raise Stop('artifact_inventory_limit')
        used=0
        for row in rows:
            item=row['payload']
            if item.get('status')=='deleted':continue
            old=dt.datetime.fromisoformat(item['created_at'].replace('Z','+00:00'))
            if dt.datetime.now(dt.timezone.utc)-old>dt.timedelta(days=7):
                old_paths=[item['path']]+item.get('images',[])
                if any(not re.fullmatch(re.escape(STORAGE_ROOT)+r'requests/[a-f0-9-]{36}/(?:sources\.zip|\d+/\d+\.(?:webp|jpg|png))',p) for p in old_paths):raise Stop('cleanup_scope')
                for offset in range(0,len(old_paths),100):
                    self.call(self.base+'/storage/v1/object/'+BUCKET,'DELETE',{'prefixes':old_paths[offset:offset+100]},limit=10000)
                self.put(row['cache_key'],{**item,'status':'deleted','deleted_at':stamp()})
            else:used+=item['bytes']
        if used+size>STORAGE_BUDGET:raise Stop('photo_cache_budget_reached_select_smaller_batch')
        self.put(ROOT+'artifact:'+ident,{'path':path,'images':images or [],'bytes':size,'status':'reserved','created_at':stamp()})
    def finish_archive(self,ident):
        key=ROOT+'artifact:'+ident;item=self.get(key)
        self.put(key,{**item,'status':'stored','stored_at':stamp()})

def export(client,request,ident,cards):
    selected,limit=select_cards(cards,request)
    if request.get('operation')=='gallery':
        from content_gallery_pipeline import build_gallery
        return {**build_gallery(client,request,ident,selected,photo_url),'request':request,'ready_at':stamp(),'observed_at':stamp()}
    files=[];total_bytes=0;archive=io.BytesIO();card_info=[]
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as z:
        for card in selected:
            item={'article':card['vendorCode'],'nmID':card['nmID'],'total_photos':len(card['photos']),'photos':[]}
            for n,photo in enumerate(card['photos'][:limit],1):
                url=photo_url(photo);raw=client.call(url,limit=5_000_000)
                with Image.open(io.BytesIO(raw)) as image:
                    size=image.size;fmt=image.format;image.verify()
                if fmt not in ('WEBP','JPEG','PNG') or min(size)<=0:raise Stop('invalid_image')
                total_bytes+=len(raw)
                if total_bytes>MAX_BYTES:raise Stop('export_size_limit_select_smaller_batch')
                digest=hashlib.sha256(raw).hexdigest();ext={'WEBP':'webp','JPEG':'jpg','PNG':'png'}[fmt]
                filename=str(card['nmID'])+'/'+str(n).zfill(2)+'.'+ext
                z.writestr(filename,raw)
                info={'file':filename,'photo':n,'bytes':len(raw),'width':size[0],'height':size[1],'sha256':digest,'source_url':url}
                item['photos'].append(info);files.append(info)
            card_info.append(item)
        manifest={'request_id':ident,'observed_at':stamp(),'cabinet':'china','cards':card_info,'image_count':len(files),'wb_writes':0,'generated_images':0,'source':'fresh WB Content API with complete pagination','truncated_galleries':any(x['total_photos']>len(x['photos']) for x in card_info)}
        z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        z.writestr('README.txt','Real WB source images. Use MANIFEST.json to map nmID folders to vendorCode. Select front view visually; never invent a missing angle, color or texture. No WB data changed.')
    raw=archive.getvalue()
    if len(raw)>MAX_BYTES+2_000_000:raise Stop('archive_size_limit')
    policy=client.get(ROOT+'policy') if hasattr(client,'get') else {}
    if policy and policy.get('delivery')=='google_drive':
        delivered=client.drive_upload(ident,raw)
        return {'status':'ready','request_id':ident,'cabinet':'china','observed_at':manifest['observed_at'],
                'ready_at':stamp(),'card_count':len(card_info),'photo_count':len(files),
                'drive':delivered,'archive_bytes':len(raw),'archive_sha256':hashlib.sha256(raw).hexdigest(),
                'cards':[{'article':c['article'],'nmID':c['nmID'],'photos':len(c['photos']),'total_photos':c['total_photos']} for c in card_info],
                'request':request,'wb_writes':0,'paid_calls':0,'run_id':os.environ.get('GITHUB_RUN_ID')}
    path=STORAGE_ROOT+'requests/'+ident+'/sources.zip'
    image_paths=[STORAGE_ROOT+'requests/'+ident+'/'+f['file'] for f in files]
    client.reserve_archive(ident,path,len(raw)+total_bytes,image_paths)
    client.storage_upload(path,raw,'application/zip')
    images=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for card in card_info:
            for f in card['photos']:
                image_path=STORAGE_ROOT+'requests/'+ident+'/'+f['file']
                data=z.read(f['file'])
                mime='image/'+('jpeg' if f['file'].endswith('.jpg') else f['file'].rsplit('.',1)[1])
                client.storage_upload(image_path,data,mime)
                url=client.signed_url(image_path)
                if hashlib.sha256(client.call(url,limit=5_000_000,auth=False)).hexdigest()!=f['sha256']:raise Stop('image_download_hash_mismatch')
                images.append({**f,'article':card['article'],'nmID':card['nmID'],'url':url})
    signed=client.signed_url(path)
    # Verify real authenticated-free download, bytes and archive structure before ready.
    check=client.call(signed,limit=MAX_BYTES+2_000_000,auth=False)
    if hashlib.sha256(check).digest()!=hashlib.sha256(raw).digest():raise Stop('storage_download_hash_mismatch')
    with zipfile.ZipFile(io.BytesIO(check)) as z:
        if z.testzip() is not None:raise Stop('archive_corrupt')
    client.finish_archive(ident)
    return {'status':'ready','request_id':ident,'observed_at':manifest['observed_at'],'ready_at':stamp(),'cabinet':'china','card_count':len(card_info),'photo_count':len(files),'archive_url':signed,'images':images,'url_expires_at':(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=URL_TTL)).isoformat(),'archive_bytes':len(raw),'archive_sha256':hashlib.sha256(raw).hexdigest(),'storage_path':path,'cards':[{'article':c['article'],'nmID':c['nmID'],'photos':len(c['photos']),'total_photos':c['total_photos']} for c in card_info],'wb_writes':0,'paid_calls':0,'run_id':os.environ.get('GITHUB_RUN_ID'),'request':request}

def queue_media_readback(client, request, parent_key, reference, attempt=1):
    if not 1 <= attempt <= 3:
        raise Stop('invalid_readback_attempt')
    base = {field:request[field] for field in ('cabinet','vendorCode','nmID','sha256','bundleId','bundleParts') if field in request}
    delay = (65, 150, 300)[attempt-1]
    client.put(ROOT+'request:'+str(uuid.uuid4()),{
        **base, 'operation':'media_verify_penultimate', 'parentRequest':parent_key,
        'referenceHashes':reference, 'verification_attempt':attempt,
        'verify_after':(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=delay)).isoformat(),
        'status':'queued','created_at':stamp(),
    })


def run():
    if os.environ.get('GITHUB_REPOSITORY')!='Ekaterina11098/scheduled-worker' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise Stop('runner_identity')
    client=Client();policy=client.get(ROOT+'policy')
    if not policy or policy.get('enabled') is not True:print('Photo export disabled');return
    bucket=json.loads(client.call(client.base+'/storage/v1/bucket/'+BUCKET,limit=10000))
    if bucket.get('public') is not False:raise Stop('private_bucket_required')
    lane=os.environ.get('CONTENT_MEDIA_QUEUE_LANE','submit')
    if lane not in ('submit','verify'):
        raise Stop('invalid_worker_lane')
    queued={'cache_key':'like.'+ROOT+'request:*','payload->>status':'eq.queued',
            'select':'cache_key,payload,updated_at','order':'updated_at.asc','limit':8}
    if lane=='verify':
        rows=client.cache({**queued,'payload->>operation':'eq.media_verify_removal'})
        deferred=client.cache({**queued,'payload->>operation':'eq.media_verify_penultimate',
                               'payload->>verify_after':'lte.'+stamp()})
        immediate=client.cache({**queued,'payload->>operation':'eq.media_verify_penultimate',
                                'payload->>verify_after':'is.null'})
        checks=sorted(deferred+immediate,key=lambda row:row['updated_at'])
        rows=(rows+checks)[:8]
    else:
        priority=client.cache({**queued,'payload->>operation':'eq.media_remove_slide'})
        active=client.cache({**queued,'payload->>operation':
            'in.(source,gallery,media_inspect,media_catalog,media_bag_spring_summer,media_collection_update,media_append,media_penultimate)'})
        legacy=client.cache({**queued,'payload->>operation':'is.null'})
        rows=(priority+sorted(active+legacy,key=lambda row:row['updated_at']))[:8]
    cards=None;processed=0
    for row in rows:
        key=row['cache_key'];request=row['payload'];ident=key.removeprefix(ROOT+'request:')
        if str(uuid.UUID(ident))!=ident:raise Stop('request_identity')
        batch=request.get('batch')
        tracked_batch=isinstance(batch,str) and re.fullmatch(r'china-penultimate-[a-z0-9-]{1,60}',batch) and request.get('operation')=='media_penultimate'
        if request.get('verify_after','') > stamp():continue
        if (client.get(key) or {}).get('status') != 'queued':continue
        if not client.claim(ident):continue
        pending_write = False
        checkpoint = {}
        def mark_write_pending(reference_hashes):
            checkpoint['referenceHashes']=reference_hashes
            nonlocal pending_write
            pending_write = True
            client.put(key,{**request,'status':'running','write_state':'submission_pending',**checkpoint,'run_id':os.environ.get('GITHUB_RUN_ID')})
        try:
            if request.get('operation') not in ('media_inspect', 'media_append', 'media_catalog', 'media_bag_spring_summer', 'media_collection_update', 'media_penultimate', 'media_verify_penultimate', 'media_remove_slide', 'media_verify_removal'):
                valid_request(request)
            age=dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(request['created_at'].replace('Z','+00:00'))
            max_age=86400 if tracked_batch else 3600
            if not 0<=age.total_seconds()<max_age:raise Stop('request_expired')
            client.put(key,{**request,'status':'running','started_at':stamp(),'run_id':os.environ.get('GITHUB_RUN_ID')})
            if request.get('operation') == 'media_inspect':
                from wb_china_media_inspect import inspect_card

                if request.get('cabinet') != 'china':
                    raise Stop('cabinet_not_supported')
                card = inspect_card(client, request.get('vendorCode'), request.get('nmID'))
                result = {
                    **request, 'status': 'ready', 'finished_at': stamp(),
                    'nmID': card['nmID'], 'photo_count': len(card['photos']),
                    'photo_field_present': card['photo_field_present'],
                    'photo_positions': list(range(1, len(card['photos']) + 1)),
                    'has_video': bool(card['video']),
                    'video_field_present': card['video_field_present'],
                    'wb_writes': 0,
                }
            elif request.get('operation') == 'media_collection_update':
                from wb_china_media_inspect import update_collection

                if (request.get('cabinet')!='china' or type(request.get('nmID')) is not int
                        or request['nmID']<=0 or not isinstance(request.get('vendorCode'),str)
                        or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}',request['vendorCode'])):
                    raise Stop('invalid_collection_target')
                report = update_collection(client, request, ident, mark_write_pending)
                result = {
                    **request, **report, 'status':'ready', 'finished_at':stamp(),
                    'run_id':os.environ.get('GITHUB_RUN_ID'),
                }
            elif request.get('operation') == 'media_bag_spring_summer':
                if request.get('cabinet') != 'china':
                    raise Stop('cabinet_not_supported')
                catalog = client.catalog()
                if len({card['nmID'] for card in catalog}) != len(catalog):
                    raise Stop('duplicate_catalog_identity')
                season = re.compile(r'\bвесна[\s\-‐‑‒–—−/]+лето\b', re.IGNORECASE)
                bags = 0
                with_collection = 0
                matches = []
                unclassified = 0
                for card in catalog:
                    subject = card.get('subjectName')
                    if not isinstance(subject,str) or not subject.strip():
                        unclassified += 1
                        continue
                    if not re.search(r'\bсум(?:ка|ки|ок|очка|очки)\b',subject,re.IGNORECASE):
                        continue
                    bags += 1
                    values = []
                    for item in card.get('characteristics') or []:
                        if item.get('name','').strip().casefold() != 'коллекция':
                            continue
                        value = item.get('value')
                        values.extend(value if isinstance(value,list) else [value])
                    values = [value.strip() for value in values if isinstance(value,str) and value.strip()]
                    with_collection += bool(values)
                    matched = sorted({value for value in values if season.search(value)})
                    if matched:
                        matches.append({'vendorCode':card['vendorCode'],'nmID':card['nmID'],
                                        'subject':subject,'collection':matched})
                matches.sort(key=lambda card:(card['vendorCode'].casefold(),card['nmID']))
                result={
                    'operation':'media_bag_spring_summer','status':'ready','cabinet':'china',
                    'scope':'active_catalog','observed_at':stamp(),'active_cards':len(catalog),
                    'bags_checked':bags,'bags_with_collection':with_collection,
                    'unclassified_cards':unclassified,'matches_count':len(matches),'matches':matches,
                    'run_id':os.environ.get('GITHUB_RUN_ID'),'wb_writes':0,
                }
            elif request.get('operation') == 'media_catalog':
                if request.get('cabinet') != 'china':
                    raise Stop('cabinet_not_supported')
                catalog = client.catalog()
                if len({c.get('nmID') for c in catalog}) != len(catalog):
                    raise Stop('duplicate_catalog_identity')
                result = {
                    **request, 'status': 'ready', 'finished_at': stamp(),
                    'run_id': os.environ.get('GITHUB_RUN_ID'), 'wb_writes': 0,
                    'cards': [
                        {'vendorCode': c['vendorCode'], 'nmID': c['nmID'],
                         'photo_count': len(c.get('photos') or []), 'has_video': bool(c.get('video'))}
                        for c in catalog
                    ],
                }
            elif request.get('operation') == 'media_verify_penultimate':
                from wb_china_media_inspect import image_signature, inspect_card, load_bundle, read_photo_signatures, same_image

                if request.get('cabinet') != 'china' or type(request.get('nmID')) is not int:
                    raise Stop('invalid_verification_target')
                code = request.get('vendorCode')
                card = inspect_card(client, code, request['nmID'])
                reference = request.get('referenceHashes')
                if not isinstance(reference,list) or not 1<=len(reference)<=30 or any(
                    not isinstance(h,str) or not re.fullmatch(r'[a-f0-9]{64}',h) for h in reference
                ):
                    raise Stop('invalid_reference_hashes')
                files = load_bundle(client, request, 'slide')
                if len(files) != 1:
                    raise Stop('penultimate_requires_one_slide')
                slide = image_signature(files[0], png_required=True)
                observed=[];positions=[]
                images=read_photo_signatures(client,[photo_url(photo) for photo in card['photos']])
                for index,image in enumerate(images,1):
                    if same_image(slide,image):
                        positions.append(index)
                    else:
                        observed.append(hashlib.sha256(image.tobytes()).hexdigest())
                count=len(card['photos'])
                result={
                    'operation':'media_verify_penultimate','status':'ready','finished_at':stamp(),
                    'vendorCode':code,'nmID':card['nmID'],'photos':count,'has_video':bool(card['video']),
                    'slide_positions':positions,'old_photo_count':len(observed),
                    'old_order_matches_reference':observed==reference,
                    'verified':not card['video'] and positions==[count-1] and observed==reference,
                    'run_id':os.environ.get('GITHUB_RUN_ID'),'wb_writes':0,
                }
            elif request.get('operation') in ('media_remove_slide','media_verify_removal'):
                from wb_china_media_inspect import remove_added_slide

                parent_key=request.get('insertionRequest')
                if (request.get('cabinet')!='china' or type(request.get('nmID')) is not int
                        or not isinstance(parent_key,str) or not re.fullmatch(re.escape(ROOT)+r'request:[a-f0-9-]{36}',parent_key)):
                    raise Stop('invalid_removal_target')
                parent=client.get(parent_key) or {}
                if (parent.get('operation')!='media_penultimate' or parent.get('status')!='ready'
                        or parent.get('wb_writes')!=1
                        or any(parent.get(field)!=request.get(field) for field in ('vendorCode','nmID','bundleId','sha256','bundleParts'))):
                    raise Stop('verified_insert_required_for_removal')
                report=remove_added_slide(client,request,mark_write_pending)
                result={**request,**report,'status':'ready','finished_at':stamp(),
                        'run_id':os.environ.get('GITHUB_RUN_ID')}
            elif request.get('operation') in ('media_append', 'media_penultimate'):
                from wb_china_media_inspect import append_media

                if request.get('cabinet') != 'china' or type(request.get('nmID')) is not int:
                    raise Stop('invalid_append_target')
                if tracked_batch and request.get('batch')=='china-penultimate-20261204' and not re.search(r'bag-',request.get('vendorCode',''),re.I):
                    raise Stop('bag_scope_required')
                report = append_media(client, request, ident, mark_write_pending)
                deferred = report.get('outcome')=='submitted_pending_verification'
                if deferred:
                    queue_media_readback(client,request,key,checkpoint['referenceHashes'])
                result = {
                    **request, **checkpoint, **report, 'status': 'submitted' if deferred else 'ready', 'finished_at': stamp(),
                    'run_id': os.environ.get('GITHUB_RUN_ID'),
                }
            else:
                if cards is None:cards=client.catalog()
                result=export(client,request,ident,cards)
            client.put(key,result);processed+=1
            if request.get('operation') == 'media_verify_penultimate':
                parent_key = request.get('parentRequest')
                if isinstance(parent_key,str) and re.fullmatch(re.escape(ROOT)+r'request:[a-f0-9-]{36}',parent_key):
                    parent = client.get(parent_key) or {}
                    parent_batch = parent.get('batch')
                    if (parent.get('status') in ('failed','submitted','running')
                            and parent.get('referenceHashes') == request.get('referenceHashes')
                            and parent.get('vendorCode') == result['vendorCode'] and parent.get('nmID') == result['nmID']
                            and isinstance(parent_batch,str) and re.fullmatch(r'china-penultimate-[a-z0-9-]{1,60}',parent_batch)):
                        if result.get('verified'):
                            parent.pop('safe_error',None)
                            client.put(parent_key,{**parent,'status':'ready','outcome':'verified_later',
                                                   'photo_count':result['photos'],'wb_writes':1,'verification_run_id':result['run_id']})
                        elif request.get('verification_attempt',3)<3:
                            queue_media_readback(client,request,parent_key,request['referenceHashes'],
                                                 request['verification_attempt']+1)
                        else:
                            client.put(parent_key,{**parent,'status':'failed','safe_error':'deferred_verification_mismatch',
                                                   'verification_run_id':result['run_id']})
        except Exception as error:
            from content_photo_drive import DriveError
            from content_gallery_pipeline import GalleryError,NeedsSourceReview
            if isinstance(error,NeedsSourceReview):
                client.put(key,{**request,'status':'needs_source_review','finished_at':stamp(),'issues':error.issues,**getattr(error,'review_result',{}),'wb_writes':0,'run_id':os.environ.get('GITHUB_RUN_ID')})
                continue
            code=str(error) if isinstance(error,(Stop,DriveError,GalleryError)) else type(error).__name__
            code=re.sub('[^a-zA-Z0-9_]','',code)[:100]
            client.put(key,{**request,'status':'failed','finished_at':stamp(),'safe_error':code,**checkpoint,'run_id':os.environ.get('GITHUB_RUN_ID'),'wb_writes':None if pending_write else 0})
            if tracked_batch and not pending_write and code.startswith('transport_error') and not request.get('retry_of'):
                client.put(ROOT+'request:'+str(uuid.uuid4()),{
                    **request, 'retry_of':key, 'status':'queued', 'created_at':stamp(),
                })
            if request.get('operation') == 'media_remove_slide' and pending_write and checkpoint.get('referenceHashes'):
                client.put(ROOT+'request:'+str(uuid.uuid4()),{
                    **request, **checkpoint, 'operation':'media_verify_removal',
                    'removalRequest':key, 'status':'queued', 'created_at':stamp(),
                })
            if tracked_batch and pending_write and checkpoint.get('referenceHashes'):
                queue_media_readback(client,request,key,checkpoint['referenceHashes'])
            if request.get('operation')=='media_verify_penultimate' and request.get('verification_attempt',3)<3:
                queue_media_readback(client,request,request['parentRequest'],request['referenceHashes'],
                                     request['verification_attempt']+1)
    health_key=ROOT+('health' if lane=='submit' else 'verification_health')
    client.put(health_key,{'at':stamp(),'processed':processed,'run_id':os.environ.get('GITHUB_RUN_ID')})
    print('Private media queue finished; inspect private results')

if __name__=='__main__':
    sys.modules['content_photo_bridge']=sys.modules[__name__]
    try:run()
    except Exception:
        print('Photo export stopped safely; inspect private health record')
        raise SystemExit(1)
