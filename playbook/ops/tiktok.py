"""TikTok ads for the live loop: read the spend per day and ad group, pause, and lower a daily budget. It never creates, enables or raises anything.

NOT YET RUN AGAINST A REAL ACCOUNT. Requests and answers follow tests/contracts/tiktok (official documentation, read 2026-12-30).
First use: compare one day of `spend` with Ads Manager by eye.
Smart+ ad groups have their own pause address, and changing them by API needs TikTok's allowlist: without it the pause fails
loudly and a person pauses them. Their budgets are a person's too: F:tiktokapi.smartplus.no_budget_update.
A daily budget changes at the next midnight of the account (F:tiktokapi.budget.next_day): `budget` shows the old one until then. That `budget` shows
the new one afterwards follows from the page and was never seen on a real account. GMV Max campaigns report elsewhere and are not in `daily` (unconfirmed): write them in state/other_ads.csv.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import time
import urllib.parse

from .shopify import http, parse, silent, zone

BASE = "https://business-api.tiktok.com/open_api/v1.3/"
LIMITS = {40016, 40100, 40133}      # too many requests; the minute limit clears after about five minutes
PARTLY = 20001


class TikTokError(Exception):
    pass


class TikTok:
    name = "TikTok"

    def __init__(self, advertiser: str, token: str, transport=http, sleep=time.sleep, clock=time.time):
        self.advertiser, self.token, self.transport, self.sleep, self.clock = advertiser, token, transport, sleep, clock
        self._info: dict | None = None

    def call(self, method: str, path: str, params: dict) -> dict:
        headers, body, url = {"Access-Token": self.token}, None, BASE + path
        if method == "GET":
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in params.items()})
        else:
            body = json.dumps(params).encode()
            headers["Content-Type"] = "application/json"
        for attempt in range(5):
            status, _, raw = self.transport(method, url, headers, body)
            d = parse(raw)
            code = (d or {}).get("code")
            # Pausing twice or setting a budget twice is harmless, so the writes here may be repeated like reads.
            if status == 429 or status >= 500 or d is None or code in LIMITS or str(code or "").startswith("5"):
                self.sleep((10, 30, 60, 300, 0)[attempt])
                continue
            if status != 200 or code not in (0, PARTLY):         # TikTok answers 200 with an error code inside
                raise TikTokError(f"{status} {code} {str(d.get('message', ''))[:300]}")
            return d.get("data") or {}
        raise TikTokError(silent(raw) or "rate limited or down for too long")

    def pages(self, path: str, params: dict):
        page = 1
        while True:
            d = self.call("GET", path, {**params, "advertiser_id": self.advertiser, "page": page, "page_size": 200})
            yield from d.get("list", [])
            if page >= int((d.get("page_info") or {}).get("total_page") or 1):
                return
            page += 1

    def info(self) -> dict:
        if self._info is None:
            rows = self.call("GET", "advertiser/info/", {"advertiser_ids": [self.advertiser], "fields": ["currency", "timezone", "status"]}).get("list", [])
            if not rows or not rows[0].get("currency"):
                raise TikTokError("the account does not say its currency")
            self._info = rows[0]
        return self._info

    def currency(self) -> str:
        return self.info()["currency"]

    def zone(self):
        return zone(self.info().get("timezone"))

    def daily(self, since: dt.date, until: dt.date) -> list[tuple[dt.date, str, float]]:
        """(day, ad group name, spend in the account's currency). One report covers at most 30 days."""
        out = []
        while since <= until:
            end = min(since + dt.timedelta(days=29), until)
            for r in self.pages("report/integrated/get/", {"report_type": "BASIC", "data_level": "AUCTION_ADGROUP", "dimensions": ["adgroup_id", "stat_time_day"],
                                                           "metrics": ["spend", "adgroup_name"], "start_date": since.isoformat(), "end_date": end.isoformat()}):
                out.append((dt.date.fromisoformat(r["dimensions"]["stat_time_day"][:10]), r["metrics"].get("adgroup_name", ""), float(r["metrics"]["spend"])))
            since = end + dt.timedelta(days=1)
        return out

    def running(self) -> list[dict]:
        return [r for r in self.pages("adgroup/get/", {"fields": ["adgroup_id", "adgroup_name", "operation_status", "campaign_automation_type", "budget", "budget_mode"]}) if r.get("operation_status") == "ENABLE"]

    @staticmethod
    def a_day(rows: list[dict]) -> float | None:
        """What these rows of `running` may spend a day, in the account's currency. None = a lifetime budget or one on the campaign: not visible here."""
        if any("DAY" not in str(r.get("budget_mode")) and "DAILY" not in str(r.get("budget_mode")) for r in rows):
            return None
        return sum(float(r["budget"]) for r in rows)

    @staticmethod
    def lowerable(rows: list[dict]) -> bool:
        """Can `lower` do it? Not with Smart+ ad groups, a lifetime budget or one that sits on the campaign."""
        return bool(rows) and all(str(r.get("campaign_automation_type") or "") == "MANUAL" for r in rows) and TikTok.a_day(rows) is not None

    def lower(self, rows: list[dict], factor: float) -> None:
        """Daily budgets of these rows of `running` times factor, from the next midnight on. Reading back waits for that day."""
        if not 0 < factor < 1 or not self.lowerable(rows):
            raise TikTokError("only plain daily budgets, and only downward")
        new = [{"adgroup_id": r["adgroup_id"], "scheduled_budget": math.floor(float(r["budget"]) * factor * 100 + 1e-6) / 100} for r in rows]
        now = dt.datetime.fromtimestamp(self.clock(), self.zone())
        if (now.hour, now.minute) >= (23, 54):          # F:tiktokapi.budget.lock, and a change after midnight counts a day later
            raise TikTokError("TikTok locks budgets from 23:55 to midnight of the account: run again after it")
        for i in range(0, len(new), 20):
            self.call("POST", "adgroup/budget/update/", {"advertiser_id": self.advertiser, "scheduled_budget": new[i:i + 20]})

    def pause_all(self) -> int:
        return self.pause(self.running())

    def pause(self, first: list[dict]) -> int:
        """Pauses these rows of `running` and reads back. A refused batch is tried id by id, and never keeps the next batch running."""
        bad, mine = [], {r["adgroup_id"] for r in first}
        smart = [r["adgroup_id"] for r in first if "SMART_PLUS" in str(r.get("campaign_automation_type") or "")]
        plain = [r["adgroup_id"] for r in first if r["adgroup_id"] not in smart]

        def off(path: str, ids: list[str], **extra) -> None:
            d = self.call("POST", path, {"advertiser_id": self.advertiser, "adgroup_ids": ids, "operation_status": "DISABLE", **extra})
            bad.extend(str(e.get("error_message"))[:120] for e in d.get("error_list") or [])
        for path, ids, extra in (("adgroup/status/update/", plain, {"allow_partial_success": True}), ("smart_plus/adgroup/status/update/", smart, {})):
            for i in range(0, len(ids), 20):
                try:
                    off(path, ids[i:i + 20], **extra)
                except TikTokError as exc:
                    bad.append(str(exc)[:120])
                    for one in ids[i:i + 20]:
                        try:
                            off(path, [one], **extra)
                        except TikTokError as exc:
                            bad.append(f"{one}: {exc!s:.100}")
        if first and (left := [r for r in self.running() if r["adgroup_id"] in mine]):
            raise TikTokError(f"{len(left)} ad groups are still on {[r['adgroup_id'] for r in left][:5]}: {bad[:3]}")
        return len(first)
