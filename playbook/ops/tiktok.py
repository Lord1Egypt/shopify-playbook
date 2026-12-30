"""TikTok ads for the live loop: read the spend per day and ad group, and pause. It never creates, enables or raises anything.

NOT YET RUN AGAINST A REAL ACCOUNT. Paths and the report's shape: F:tiktok.api.report; field names of ad groups are know-how.
First use: compare one day of `spend` with Ads Manager by eye.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse

from .shopify import http

BASE = "https://business-api.tiktok.com/open_api/v1.3/"


class TikTokError(Exception):
    pass


class TikTok:
    def __init__(self, advertiser: str, token: str, transport=http, sleep=time.sleep):
        self.advertiser, self.token, self.transport, self.sleep = advertiser, token, transport, sleep

    def call(self, method: str, path: str, params: dict) -> dict:
        headers, body, url = {"Access-Token": self.token}, None, BASE + path
        if method == "GET":
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in params.items()})
        else:
            body = json.dumps(params).encode()
            headers["Content-Type"] = "application/json"
        for attempt in range(5):
            status, _, raw = self.transport(method, url, headers, body)
            d = json.loads(raw or b"{}")
            if status == 429 or d.get("code") == 40100 or (status >= 500 and method == "GET"):      # 40100: too many requests (know-how)
                self.sleep(min(10 * 2 ** attempt, 120))
                continue
            if status != 200 or d.get("code") != 0:         # TikTok answers 200 with an error code inside
                raise TikTokError(f"{status} {d.get('code')} {str(d.get('message', ''))[:300]}")
            return d.get("data") or {}
        raise TikTokError("rate limited for too long")

    def pages(self, path: str, params: dict):
        page = 1
        while True:
            d = self.call("GET", path, {**params, "advertiser_id": self.advertiser, "page": page, "page_size": 200})
            yield from d.get("list", [])
            if page >= int((d.get("page_info") or {}).get("total_page") or 1):
                return
            page += 1

    def currency(self) -> str:
        rows = self.call("GET", "advertiser/info/", {"advertiser_ids": [self.advertiser], "fields": ["currency"]}).get("list", [])
        if not rows or not rows[0].get("currency"):
            raise TikTokError("the account does not say its currency")
        return rows[0]["currency"]

    def daily(self, since: dt.date, until: dt.date) -> list[tuple[dt.date, str, float]]:
        """(day, ad group name, spend in the account's currency). Daily reports take at most 30 days at once (know-how)."""
        out = []
        while since <= until:
            end = min(since + dt.timedelta(days=29), until)
            for r in self.pages("report/integrated/get/", {"report_type": "BASIC", "data_level": "AUCTION_ADGROUP", "dimensions": ["adgroup_id", "stat_time_day"],
                                                           "metrics": ["spend", "adgroup_name"], "start_date": since.isoformat(), "end_date": end.isoformat()}):
                out.append((dt.date.fromisoformat(r["dimensions"]["stat_time_day"][:10]), r["metrics"].get("adgroup_name", ""), float(r["metrics"]["spend"])))
            since = end + dt.timedelta(days=1)
        return out

    def running(self) -> list[str]:
        return [r["adgroup_id"] for r in self.pages("adgroup/get/", {"fields": ["adgroup_id", "operation_status"]}) if r.get("operation_status") == "ENABLE"]

    def pause_all(self) -> int:
        """Pauses every ad group that is on and reads back. Returns how many were paused."""
        ids = self.running()
        for i in range(0, len(ids), 20):
            self.call("POST", "adgroup/status/update/", {"advertiser_id": self.advertiser, "adgroup_ids": ids[i:i + 20], "operation_status": "DISABLE"})
        if left := self.running():
            raise TikTokError(f"{len(left)} ad groups are still on")
        return len(ids)
