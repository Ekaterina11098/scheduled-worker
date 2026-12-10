"""Read current WB China media for one exact article using the existing worker."""
import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image, ImageChops, ImageStat
from content_photo_drive import Delivery

from content_photo_bridge import Stop, photo_url


def inspect_card(client, vendor_code, expected_nm_id=None):
    if not isinstance(vendor_code, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", vendor_code
    ):
        raise Stop("invalid_vendor_code")

    def matching(rows):
        return [
            card for card in rows if card.get("vendorCode") == vendor_code
            and (expected_nm_id is None or card.get("nmID") == expected_nm_id)
        ]

    search = str(expected_nm_id) if expected_nm_id is not None else vendor_code
    matches = matching(client.catalog(text_search=search))
    if not matches and search != vendor_code:
        matches = matching(client.catalog(text_search=vendor_code))
    if not matches:
        matches = matching(client.catalog())
    if not matches:
        raise Stop("card_not_found_or_identity_mismatch")
    card = matches[0]
    if any(
        any(candidate.get(field) != card.get(field) for field in ("nmID", "photos", "video"))
        for candidate in matches[1:]
    ):
        raise Stop("ambiguous_card_media")
    nm_id = card.get("nmID")
    if type(nm_id) is not int or nm_id <= 0:
        raise Stop("invalid_nm_id")
    if expected_nm_id is not None and nm_id != expected_nm_id:
        raise Stop("nm_id_mismatch")

    photos = card.get("photos", [])
    video = card.get("video")
    if not isinstance(photos, list) or not all(
        isinstance(photo, dict) and photo for photo in photos
    ):
        raise Stop("invalid_photo_list")
    if video is not None and not isinstance(video, str):
        raise Stop("unsupported_video_field")

    return {
        "vendorCode": vendor_code,
        "nmID": nm_id,
        "photos": photos,
        "photo_field_present": "photos" in card,
        "video": video,
        "video_field_present": "video" in card,
    }

def load_drive_bundle(client, file_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,150}", file_id or ""):
        raise Stop("invalid_bundle_id")
    credentials = json.loads(client.call(
        client.base + "/rest/v1/rpc/content_photo_drive_credentials", "POST", {}
    ))
    drive = Delivery(credentials, requests.request)
    drive.refresh()
    metadata = drive.metadata(file_id)
    if metadata.get("trashed") or credentials["folder_id"] not in metadata.get("parents", []):
        raise Stop("bundle_folder_mismatch")
    with drive.call("GET", "https://www.googleapis.com/drive/v3/files/" + file_id,
                    params={"alt": "media"}, stream=True) as response:
        if response.status_code != 200:
            raise Stop("bundle_download_failed")
        payload = bytearray()
        for chunk in response.iter_content(64 * 1024):
            payload.extend(chunk)
            if len(payload) > 40 * 1024 * 1024:
                raise Stop("bundle_size_limit")
    return payload


def load_bundle(client, request, vendor_code):
    checksum = request.get("sha256")
    if not re.fullmatch(r"[a-f0-9]{64}", checksum or ""):
        raise Stop("invalid_bundle_checksum")
    bundle_id = request.get("bundleId")
    if bundle_id is None:
        payload = load_drive_bundle(client, request.get("driveFileId"))
    else:
        count = request.get("bundleParts")
        if not re.fullmatch(r"[a-f0-9-]{36}", bundle_id or "") or type(count) is not int or not 1 <= count <= 70:
            raise Stop("invalid_bundle_parts")
        payload = bytearray()
        for index in range(count):
            row = client.get(f"content_photo_bridge:v1:media_input:{bundle_id}:{index:03}")
            part = row.get("base64") if isinstance(row, dict) else None
            if not isinstance(part, str) or not 1 <= len(part) <= 800000:
                raise Stop("bundle_part_missing")
            payload.extend(base64.b64decode(part, validate=True))
            if len(payload) > 40 * 1024 * 1024:
                raise Stop("bundle_size_limit")
    if hashlib.sha256(payload).hexdigest() != checksum:
        raise Stop("bundle_checksum_mismatch")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files = sorted(archive.infolist(), key=lambda entry: entry.filename)
        if not 1 <= len(files) <= 30 or sum(entry.file_size for entry in files) > 40 * 1024 * 1024:
            raise Stop("invalid_bundle_size")
        expected = [f"{vendor_code}_{index:02}.png" for index in range(1, len(files) + 1)]
        if [entry.filename for entry in files] != expected:
            raise Stop("invalid_bundle_order")
        return [archive.read(entry) for entry in files]


def image_signature(raw, png_required=False):
    with Image.open(io.BytesIO(raw)) as image:
        if png_required and (
            image.format != "PNG" or image.width < 700 or image.height < 900
            or image.width * image.height > 25_000_000 or len(raw) > 10 * 1024 * 1024
        ):
            raise Stop("invalid_slide")
        return image.convert("RGB").resize((96, 128), Image.Resampling.LANCZOS)


def same_image(left, right):
    return sum(ImageStat.Stat(ImageChops.difference(left, right)).mean) / 3 <= 3


def read_photo_signatures(client, urls):
    def read(url):
        return image_signature(client.call(url, limit=32 * 1024 * 1024, auth=False))

    with ThreadPoolExecutor(max_workers=4) as executor:
        return list(executor.map(read, urls))


def append_media(client, request, request_id, mark_write_pending):
    article = request.get("vendorCode")
    current = inspect_card(client, article, request.get("nmID"))
    if current["video"]:
        raise Stop("video_present_needs_verified_preservation")
    penultimate = request.get("operation") == "media_penultimate"
    files = load_bundle(client, request, "slide" if penultimate else article)
    if penultimate and len(files) != 1:
        raise Stop("penultimate_requires_one_slide")
    slides = [image_signature(raw, png_required=True) for raw in files]
    if any(same_image(left, right) for i, left in enumerate(slides) for right in slides[i + 1:]):
        raise Stop("duplicate_uploaded_slides")

    old_urls = [photo_url(photo) for photo in current["photos"]]
    old = read_photo_signatures(client, old_urls)
    original_positions = list(range(len(old)))
    slide_positions = [i for i, photo in enumerate(old) if any(same_image(slide, photo) for slide in slides)]
    if penultimate:
        if len(slide_positions) > 1:
            raise Stop("multiple_existing_slide_matches")
        if slide_positions:
            original_positions.remove(slide_positions[0])
        if not original_positions:
            raise Stop("no_last_photo_for_insertion")
        insertion = len(original_positions) - 1
        if slide_positions == [insertion]:
            return {"outcome": "already_present", "nmID": current["nmID"], "photo_count": len(old), "wb_writes": 0}
    else:
        insertion = len(old)
        if slide_positions == list(range(len(old) - len(slides), len(old))) and all(
            same_image(left, right) for left, right in zip(old[-len(slides):], slides)
        ):
            return {"outcome": "already_present", "nmID": current["nmID"], "photo_count": len(old), "wb_writes": 0}
        if slide_positions:
            raise Stop("existing_slide_outside_expected_sequence")
    if len(slides) + len(original_positions) > 30:
        raise Stop("wb_photo_limit")

    staged_urls = [old_urls[slide_positions[0]]] if penultimate and slide_positions else []
    if not staged_urls:
        for index, raw in enumerate(files, 1):
            path = f"content-photo-bridge/v1/media-inbox/{request_id}/{index:02}.png"
            client.storage_upload(path, raw, "image/png")
            url = client.signed_url(path)
            if client.call(url, auth=False) != raw:
                raise Stop("staged_media_mismatch")
            staged_urls.append(url)
    original_urls = [old_urls[i] for i in original_positions]
    original = [old[i] for i in original_positions]
    if inspect_card(client, article, current["nmID"]) != current:
        raise Stop("media_changed_before_write")

    mark_write_pending([hashlib.sha256(image.tobytes()).hexdigest() for image in original])
    response = json.loads(client.call(
        "https://content-api.wildberries.cn/content/v3/media/save", "POST",
        {"nmId": current["nmID"], "data": original_urls[:insertion] + staged_urls + original_urls[insertion:]},
        {"Authorization": os.environ["WB_TOKEN_3"]}, limit=128 * 1024, auth=False,
    ))
    if response.get("error") is not False:
        raise Stop("wb_rejected_media_save")
    if penultimate and request.get("batch") == "china-penultimate-20261204":
        return {"outcome": "submitted_pending_verification", "nmID": current["nmID"],
                "wb_writes": 1}
    expected = original[:insertion] + slides + original[insertion:]
    for delay in (5, 15, 30, 45, 60):
        time.sleep(delay)
        actual = inspect_card(client, article, current["nmID"])
        if actual["video"] or len(actual["photos"]) != len(expected):
            continue
        observed = read_photo_signatures(client, [photo_url(photo) for photo in actual["photos"]])
        if all(same_image(left, right) for left, right in zip(expected, observed)):
            prior = observed[:insertion] + observed[insertion + len(slides):]
            if not any(same_image(slide, photo) for slide in slides for photo in prior):
                return {"outcome": "verified", "nmID": current["nmID"],
                        "photo_count": len(observed), "wb_writes": 1}
    raise Stop("wb_write_sent_readback_unverified")


def remove_added_slide(client, request, mark_write_pending):
    article = request.get("vendorCode")
    current = inspect_card(client, article, request.get("nmID"))
    if current["video"]:
        raise Stop("video_present_needs_verified_preservation")
    reference = request.get("referenceHashes")
    if not isinstance(reference, list) or not 1 <= len(reference) <= 29 or any(
        not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
        for value in reference
    ):
        raise Stop("invalid_reference_hashes")
    files = load_bundle(client, request, "slide")
    if len(files) != 1:
        raise Stop("rollback_requires_one_slide")
    approved_slide = image_signature(files[0], png_required=True)

    def media_snapshot(card):
        urls = [photo_url(photo) for photo in card["photos"]]
        signatures = [
            image_signature(client.call(url, limit=32 * 1024 * 1024, auth=False))
            for url in urls
        ]
        hashes = [hashlib.sha256(image.tobytes()).hexdigest() for image in signatures]
        positions = [i for i, image in enumerate(signatures) if same_image(image, approved_slide)]
        return urls, hashes, positions

    urls, hashes, positions = media_snapshot(current)
    if not positions and hashes == reference:
        return {"outcome": "original_order_verified", "nmID": current["nmID"],
                "photo_count": len(hashes), "wb_writes": 0}
    if request.get("operation") == "media_verify_removal":
        raise Stop("removal_not_verified")
    if len(positions) != 1 or positions[0] != len(urls) - 2:
        raise Stop("target_slide_not_unique_at_penultimate")
    index = positions[0]
    if hashes[:index] + hashes[index + 1:] != reference:
        raise Stop("remaining_photos_differ_from_checkpoint")
    if inspect_card(client, article, current["nmID"]) != current:
        raise Stop("media_changed_before_write")

    mark_write_pending(reference)
    response = json.loads(client.call(
        "https://content-api.wildberries.cn/content/v3/media/save", "POST",
        {"nmId": current["nmID"], "data": urls[:index] + urls[index + 1:]},
        {"Authorization": os.environ["WB_TOKEN_3"]}, limit=128 * 1024, auth=False,
    ))
    if response.get("error") is not False:
        raise Stop("wb_rejected_media_save")
    for delay in (10, 25, 45, 70):
        time.sleep(delay)
        actual = inspect_card(client, article, current["nmID"])
        if actual["video"] or len(actual["photos"]) != len(reference):
            continue
        _, observed, remaining_positions = media_snapshot(actual)
        if observed == reference and not remaining_positions:
            return {"outcome": "removed_verified", "nmID": current["nmID"],
                    "photo_count": len(observed), "wb_writes": 1}
    raise Stop("removal_submitted_readback_unverified")


COLLECTION_OLD = "весна-лето 2026"
COLLECTION_NEW = "осень-зима 2026"


def update_collection(client, request, request_id, mark_write_pending):
    article = request["vendorCode"]
    nm_id = request["nmID"]

    def read_card():
        def exact(cards):
            return [c for c in cards if c.get("nmID") == nm_id and c.get("vendorCode") == article]

        matches = exact(client.catalog(text_search=str(nm_id)))
        if not matches:
            matches = exact(client.catalog(text_search=article))
        if not matches:
            matches = exact(client.catalog())
        if len(matches) != 1:
            raise Stop("collection_card_identity_not_unique")
        return matches[0]

    def comparable(card):
        data = {key: value for key, value in card.items() if key != "updatedAt"}
        data["characteristics"] = sorted(data.get("characteristics") or [], key=lambda entry: entry["id"])
        return data

    def video_sample(address):
        if not address:
            return None
        from urllib.parse import urljoin, urlsplit

        def trusted(url):
            p = urlsplit(url)
            if (p.scheme != "https" or p.username or p.password or p.port
                    or not re.fullmatch(r"(?:video(?:nme)?-basket|basket)-[0-9]+\.(?:wbbasket\.ru|wbcontent\.net)", p.hostname or "")
                    or not re.fullmatch(r"/vol[0-9]+/part[0-9]+/[0-9]+/[A-Za-z0-9._/-]+", p.path)
                    or ".." in p.path.split("/") or p.fragment):
                raise Stop("unsupported_video_url_for_verification")
            return url

        url = trusted(address)
        for _ in range(3):
            data = client.call(url, limit=8 * 1024 * 1024, auth=False)
            if not data:
                raise Stop("empty_video_sample")
            if not data.startswith(b"#EXTM3U"):
                return hashlib.sha256(data).hexdigest()
            lines = [line.strip() for line in data.decode("utf-8").splitlines()
                     if line.strip() and not line.startswith("#")]
            if not lines:
                raise Stop("empty_video_playlist")
            url = trusted(urljoin(url, lines[0]))
        raise Stop("nested_video_playlist")

    before = read_card()
    if not re.search(r"\bсум(?:ка|ки|ок|очка|очки)\b", before.get("subjectName",""), re.I):
        raise Stop("collection_update_bags_only")
    characteristics = before.get("characteristics") or []
    fields = [entry for entry in characteristics if entry.get("name","").strip().casefold()=="коллекция"]
    if len(fields)!=1 or len({entry["id"] for entry in characteristics})!=len(characteristics):
        raise Stop("collection_characteristic_not_unique")
    field=fields[0]
    values=field.get("value")
    if not isinstance(values,list) or not all(isinstance(value,str) for value in values):
        raise Stop("unsupported_collection_value")
    if COLLECTION_OLD not in values:
        return {"outcome":"already_updated" if COLLECTION_NEW in values else "source_value_absent",
                "nmID":nm_id,"collection":values,"wb_writes":0}
    replacement=[value if value!=COLLECTION_OLD else COLLECTION_NEW for value in values]
    replacement=list(dict.fromkeys(replacement))
    documents=before.get("documents")
    if documents and documents.get("items"):
        raise Stop("collection_update_document_roundtrip_required")
    required={"nmID","vendorCode","title","description","brand","dimensions","sizes"}
    if not required<=before.keys() or not before["sizes"]:
        raise Stop("incomplete_collection_write_snapshot")
    sizes=[]
    for size in before["sizes"]:
        if not size.get("chrtID") or not size.get("skus"):
            raise Stop("collection_update_requires_existing_size_and_barcodes")
        sizes.append({key:size[key] for key in ("chrtID","techSize","wbSize","skus") if key in size})
    dimensions={key:before["dimensions"][key] for key in ("length","width","height","weightBrutto")
                if key in before["dimensions"]}
    payload={key:before[key] for key in ("nmID","vendorCode","title","description","brand","kizMarked","gtin")
             if key in before}
    payload.update(dimensions=dimensions,sizes=sizes,characteristics=[
        {"id":entry["id"],"value":replacement if entry["id"]==field["id"] else entry["value"]}
        for entry in characteristics
    ])
    if documents is not None:
        payload["documents"]={key:documents[key] for key in ("excludeDocuments","items") if key in documents}
    video_before=before.get("video")
    if request.get("requireVideo") and not video_before:
        raise Stop("pilot_requires_existing_video")
    photo_before = [photo_url(photo) for photo in before.get("photos",[])]
    photo_signatures = [hashlib.sha256(image.tobytes()).hexdigest()
                        for image in read_photo_signatures(client,photo_before)]
    video_digest=video_sample(video_before)
    expected=comparable({**before,"characteristics":[
        {**entry,"value":replacement} if entry["id"]==field["id"] else entry
        for entry in characteristics
    ]})
    if comparable(read_card())!=comparable(before):
        raise Stop("card_changed_before_collection_write")
    client.put("content_photo_bridge:v1:collection_snapshot:"+request_id,
               {"before":before,"expected":expected,"photo_signatures":photo_signatures,"video_digest":video_digest})
    mark_write_pending(photo_signatures)
    response=json.loads(client.call(
        "https://content-api.wildberries.cn/content/v2/cards/update","POST",[payload],
        {"Authorization":os.environ["WB_TOKEN_3"]},limit=128*1024,auth=False,
    ))
    if response.get("error") is not False:
        raise Stop("wb_rejected_collection_update")
    for delay in (10,25,45,75,120):
        time.sleep(delay)
        after=read_card()
        if comparable(after)!=expected:
            continue
        photos=[hashlib.sha256(image.tobytes()).hexdigest() for image in
                read_photo_signatures(client,[photo_url(photo) for photo in after.get("photos",[])])]
        if photos!=photo_signatures or video_sample(after.get("video"))!=video_digest:
            continue
        return {"outcome":"verified","nmID":nm_id,"collection":replacement,
                "photo_count":len(photos),"photos_verified":True,
                "video_present":bool(video_before),"video_verified":bool(video_before),
                "other_fields_verified":True,"wb_writes":1}
    raise Stop("collection_submitted_readback_unverified")
