import os
import time
from datetime import datetime, timezone
from decimal import Decimal

import requests
from china_cloud_cost_control import Cache, WB, validate_identity

KEY = "china_agent:owner_wb_prices_fur6_20261201:v1"
BASE = "https://discounts-prices-api.wildberries.ru"


def main():
    cache = Cache()
    scope = cache.get(KEY + ":request")
    assert scope["status"] == "approved"
    assert datetime.now(timezone.utc) < datetime.fromisoformat(scope["expires_at"])
    rows = {r[0]: r for r in scope["updates"]}
    assert len(rows) == len(scope["updates"]) == 6 and set(rows) == {1535337769,1535337776,1560345288,1560345283,1560345285,1560345286}
    assert all("furcoat" not in r[1].casefold() for r in rows.values())
    wb = WB()
    validate_identity(cache, wb)
    state = {"status": "preflight", "requested": len(rows)}
    if not cache.create(KEY + ":execution", state):
        return

    def save(**fields):
        state.update(fields)
        cache.put(KEY + ":execution", state)

    def api(method, path, *, params=None, body=None, label):
        response = requests.request(method, BASE + path, params=params, json=body,
                                    headers={"Authorization": wb.token}, timeout=45,
                                    allow_redirects=False)
        if not response.ok:
            raise RuntimeError(f"{label} HTTP {response.status_code}")
        data = response.json()
        if data.get("error"):
            raise RuntimeError(f"{label} rejected by WB")
        return data.get("data")

    def read():
        found = {}
        for offset in range(0, 10000, 1000):
            page = api("GET", "/api/v2/list/goods/filter",
                       params={"limit": 1000, "offset": offset}, label="price read")["listGoods"]
            for item in page:
                nid = item["nmID"]
                if nid in rows:
                    assert nid not in found
                    found[nid] = item
            if len(page) < 1000:
                break
        assert found.keys() == rows.keys(), "Live catalog coverage incomplete"
        return found

    try:
        before = read()
        body = []
        prior_matches = 0
        skipped = []
        for nm, sku, _, _, _, _, target, _ in rows.values():
            item = before[nm]
            assert item["vendorCode"] == sku and item["currencyIsoCode4217"] == "CNY"
            assert item["editableSizePrice"] is False
            current = {Decimal(str(s["discountedPrice"])) for s in item["sizes"]}
            bases = {Decimal(str(s["price"])) for s in item["sizes"]}
            assert len(current) == len(bases) == 1
            target = Decimal(target)
            if current == {target}:
                prior_matches += 1
                continue
            if target < next(iter(current)):
                skipped.append(nm)
                continue
            cents = int(target * 100)
            old_discount = item["discount"]
            old_base = next(iter(bases))
            choices = [(abs(d - old_discount), abs(cents // (100-d) - old_base), d, cents // (100-d))
                       for d in range(96) if cents % (100-d) == 0 and 4 <= cents // (100-d) <= 740000]
            _, _, discount, base = min(choices)
            assert Decimal(base) * (100-discount) / 100 == target
            body.append({"nmID": nm, "price": base, "discount": discount})
        if not body:
            save(status="verified", verified=0, already_at_target=prior_matches, skipped=skipped)
            return
        assert cache.get(KEY + ":request") == scope
        save(status="submitting", submitted=len(body), already_at_target=prior_matches, skipped=skipped,
             discounts_changed=sum(i["discount"] != before[i["nmID"]]["discount"] for i in body),
             submitted_ids=[i["nmID"] for i in body])
        receipt = api("POST", "/api/v2/upload/task", body={"data": body}, label="price upload")
        upload_id = receipt["id"]
        save(status="processing", upload_id=upload_id)
        history = None
        for _ in range(24):
            time.sleep(8)
            try:
                history = api("GET", "/api/v2/history/tasks", params={"uploadID": upload_id},
                              label="upload history")
            except (RuntimeError, requests.RequestException):
                continue
            if history and history.get("status") in (3, 4, 5, 6):
                break
        after = read()
        mismatches = [i["nmID"] for i in body
                      if {Decimal(str(s["discountedPrice"])) for s in after[i["nmID"]]["sizes"]}
                      != {Decimal(rows[i["nmID"]][6])}]
        save(status="verified" if not mismatches else "partial",
             verified=len(body)-len(mismatches), mismatches=mismatches,
             wb_status=(history or {}).get("status"), wb_success=(history or {}).get("successGoodsNumber"))
    except Exception as exc:
        save(status="needs_readback" if state["status"] in ("submitting","processing") else "blocked",
             reason=str(exc)[:180])
        raise


if __name__ == "__main__":
    main()


