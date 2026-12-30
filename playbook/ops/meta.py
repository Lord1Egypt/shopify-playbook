"""Small Meta Marketing API client. Everything it creates is PAUSED; turning spend on is a separate, guarded action.

Budgets go to the API in the account currency's minor unit (cents). Read `min_daily_budget` and `currency` from the ad
account before the first write and compare one budget by eye in Ads Manager: a factor of 100 is the classic mistake.
"""

from __future__ import annotations

import json
import time
import urllib.parse

from .shopify import http

VERSION = "v27.0"       # F:meta.marketing_api.latest
ZERO_DECIMAL = {"JPY", "KRW", "CLP", "VND", "TWD", "HUF", "ISK", "COP", "CRC", "IDR", "PYG"}   # K: check the account's own currency


QUIET = {"PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "DELETED", "ARCHIVED"}     # every other status may spend


class MetaError(Exception):
    pass


class Meta:
    def __init__(self, account: str, token: str, version: str = VERSION, transport=http, sleep=time.sleep):
        self.account = account if account.startswith("act_") else f"act_{account}"
        self.token, self.version, self.transport, self.sleep = token, version, transport, sleep

    def call(self, method: str, path: str, params: dict | None = None) -> dict:
        data = {k: json.dumps(v) if isinstance(v, (list, dict)) else str(v) for k, v in (params or {}).items()}
        url = f"https://graph.facebook.com/{self.version}/{path}"
        headers = {"Authorization": f"Bearer {self.token}"}      # keeps the token out of URLs and logs
        body = None
        if method == "GET" and data:
            url += "?" + urllib.parse.urlencode(data)
        elif method == "POST":
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        for attempt in range(5):
            status, _, raw = self.transport(method, url, headers, body)
            d = json.loads(raw or b"{}")
            err = d.get("error") or {}
            if err.get("code") in (4, 17, 32, 613, 80004) or (status >= 500 and method == "GET"):
                self.sleep(min(30 * 2 ** attempt, 300))
                continue
            if status != 200 or err:
                raise MetaError(f"{status} {err.get('code')} {err.get('message', '')[:300]}")
            return d
        raise MetaError("rate limited for too long")

    def money(self, amount: float, currency: str) -> int:
        return round(amount if currency in ZERO_DECIMAL else amount * 100)

    def account_info(self) -> dict:
        return self.call("GET", self.account, {"fields": "currency,min_daily_budget,account_status,spend_cap,amount_spent,timezone_name"})

    def adsets(self) -> list[dict]:
        out, params = [], {"fields": "id,name,status,effective_status,daily_budget,campaign_id", "limit": 200}
        while True:
            d = self.call("GET", f"{self.account}/adsets", params)
            out += d.get("data", [])
            after = ((d.get("paging") or {}).get("cursors") or {}).get("after")
            if not after or not (d.get("paging") or {}).get("next"):
                return out
            params = {**params, "after": after}

    def insights(self, preset: str = "last_3d", level: str = "adset", since: str | None = None) -> list[dict]:
        """since: ISO date; replaces the preset with everything from that day to today."""
        span = {"time_range": {"since": since, "until": time.strftime("%Y-%m-%d")}} if since else {"date_preset": preset}
        return self.call("GET", f"{self.account}/insights",
                         {"level": level, **span, "fields": "adset_id,spend,impressions,clicks,actions", "limit": 500}).get("data", [])

    def create_paused_campaign(self, name: str, objective: str = "OUTCOME_SALES") -> str:
        d = self.call("POST", f"{self.account}/campaigns", {"name": name, "objective": objective, "status": "PAUSED",
                                                            "special_ad_categories": [], "is_adset_budget_sharing_enabled": "false"})
        return d["id"]

    def set_budget(self, adset_id: str, minor: int) -> dict:
        return self.call("POST", adset_id, {"daily_budget": minor})

    def pause_all(self) -> int:
        """Pauses every ad set that may spend and reads back. One failure does not keep the others running."""
        on = lambda: [s["id"] for s in self.adsets() if s["effective_status"] not in QUIET]      # noqa: E731
        ids, bad = on(), []
        for i in ids:
            try:
                self.set_status(i, "PAUSED")
            except Exception as exc:
                bad.append(f"{i}: {exc!r:.80}")
        if left := on():
            raise MetaError(f"{len(left)} ad sets are still on {left[:5]} {bad[:2]}")
        return len(ids)

    def set_status(self, node_id: str, status: str) -> dict:
        if status not in ("ACTIVE", "PAUSED"):
            raise ValueError(status)
        return self.call("POST", node_id, {"status": status})

    def read(self, node_id: str) -> dict:
        return self.call("GET", node_id, {"fields": "id,name,status,effective_status,daily_budget"})
