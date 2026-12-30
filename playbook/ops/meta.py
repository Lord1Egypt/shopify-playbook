"""Small Meta Marketing API client. Everything it creates is PAUSED; turning spend on is a separate, guarded action.

Budgets go to the API in the account currency's minor unit (cents). Read `min_daily_budget` and `currency` from the ad
account before the first write and compare one budget by eye in Ads Manager: a factor of 100 is the classic mistake.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import time
import urllib.parse

from .shopify import http, parse, silent, zone

VERSION = "v27.0"       # F:meta.marketing_api.latest
ZERO_DECIMAL = {"JPY", "KRW", "CLP", "VND", "TWD", "HUF", "ISK", "COP", "CRC", "IDR", "PYG"}   # F:metaapi.currency.offset
QUIET = {"PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "DELETED", "ARCHIVED"}     # every other status may spend
LIMITS = {4, 17, 32, 341, 613, 80000, 80003, 80004, 80014}        # F:metaapi.buc.codes and the older codes: too many calls, wait and repeat
HOURLY_BUDGET_LIMIT = 1487632


class MetaError(Exception):
    pass


class Meta:
    def __init__(self, account: str, token: str, version: str = VERSION, transport=http, sleep=time.sleep, clock=lambda: dt.datetime.now(dt.timezone.utc)):
        self.clock = clock
        self.account = account if account.startswith("act_") else f"act_{account}"
        self.token, self.version, self.transport, self.sleep = token, version, transport, sleep
        self.zone = None        # read from the account when first needed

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
            d = parse(raw)
            err = (d or {}).get("error") or {}
            if err.get("error_subcode") == HOURLY_BUDGET_LIMIT:       # blocked for an hour: waiting minutes is no use
                raise MetaError("this ad set's budget was changed 4 times in the last hour: Meta refuses more")
            # Setting a status or a budget twice gives the same result, so those writes may be repeated. Creating something may not.
            repeatable = method == "GET" or set(params or {}) <= {"status", "daily_budget"}
            if err.get("code") in LIMITS or (repeatable and (err.get("code") in (1, 2) or status >= 500 or d is None)):
                self.sleep(min(30 * 2 ** attempt, 300))
                continue
            if status != 200 or err or d is None:
                raise MetaError(f"{status} {err.get('code')} {err.get('message', '')[:300]}")
            return d
        raise MetaError(silent(raw) or "rate limited for too long")

    def money(self, amount: float, currency: str) -> int:
        return round(amount if currency in ZERO_DECIMAL else amount * 100)

    def account_info(self) -> dict:
        return self.call("GET", self.account, {"fields": "currency,min_daily_budget,account_status,spend_cap,amount_spent,timezone_name"})

    def permissions(self) -> set[str]:
        """What this token was granted."""
        return {x["permission"] for x in self.call("GET", "me/permissions").get("data", []) if x.get("status") == "granted"}

    def today(self) -> dt.date:
        """The ad account's day, not the server's: that is the day its spend is booked on."""
        if self.zone is None:
            self.zone = zone(self.account_info().get("timezone_name"))
        return self.clock().astimezone(self.zone).date()

    def adsets(self) -> list[dict]:
        return self._all("adsets", {"fields": "id,name,status,effective_status,daily_budget,campaign_id", "limit": 200})

    def _all(self, edge: str, params: dict) -> list[dict]:
        out = []
        while True:
            d = self.call("GET", f"{self.account}/{edge}", params)
            out += d.get("data", [])
            after = ((d.get("paging") or {}).get("cursors") or {}).get("after")
            if not after or not (d.get("paging") or {}).get("next"):
                return out
            params = {**params, "after": after}

    def insights(self, preset: str = "last_3d", level: str = "adset", since: str | None = None) -> list[dict]:
        """since: ISO date; replaces the preset with everything from that day to today."""
        span = {"time_range": {"since": since, "until": self.today().isoformat()}} if since else {"date_preset": preset}
        return self._all("insights", {"level": level, **span, "fields": "adset_id,spend,impressions,clicks,actions" if level == "adset" else "spend", "limit": 500})

    def create_paused_campaign(self, name: str, objective: str = "OUTCOME_SALES") -> str:
        d = self.call("POST", f"{self.account}/campaigns", {"name": name, "objective": objective, "status": "PAUSED",
                                                            "special_ad_categories": [], "is_adset_budget_sharing_enabled": "false"})
        return d["id"]

    # --- a whole test campaign, every part PAUSED and found again by its name

    def named(self, edge: str, name: str) -> list[dict]:
        """Campaigns, ad sets or ads that carry exactly this name and were not deleted."""
        fields = "id,name,status,effective_status" + {"adsets": ",campaign_id", "ads": ",campaign_id,adset_id"}.get(edge, "")
        return [x for x in self._all(edge, {"fields": fields, "limit": 200}) if x.get("name") == name and x.get("status") not in ("DELETED", "ARCHIVED")]

    def whole(self, node_id: str, adset: bool) -> dict:
        """Everything that decides what a campaign or ad set may spend and where."""
        return self.call("GET", node_id, {"fields": "id,status,daily_budget,lifetime_budget" + (",campaign_id,targeting,promoted_object" if adset else "")})

    def upload_image(self, raw: bytes) -> str:
        images = self.call("POST", f"{self.account}/adimages", {"bytes": base64.b64encode(raw).decode()})["images"]
        return next(iter(images.values()))["hash"]

    def create_paused_adset(self, name: str, campaign: str, minor: int, countries: list[str], pixel: str, advertiser: str = "", event: str = "PURCHASE", ages: tuple[int, int] | None = None) -> str:
        """Broad audience in the given countries, optimised for purchases on the site. advertiser: legal name, needed for ads shown in the EU."""
        target = {"geo_locations": {"countries": countries}, "targeting_automation": {"advantage_audience": 0 if ages else 1}, **({"age_min": ages[0], "age_max": ages[1]} if ages else {})}
        return self.call("POST", f"{self.account}/adsets", {
            "name": name, "campaign_id": campaign, "daily_budget": minor, "billing_event": "IMPRESSIONS", "optimization_goal": "OFFSITE_CONVERSIONS", "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
            "promoted_object": {"pixel_id": pixel, "custom_event_type": event}, "targeting": target, "status": "PAUSED",
            **({"dsa_beneficiary": advertiser, "dsa_payor": advertiser} if advertiser else {})})["id"]

    def create_link_ad(self, name: str, adset: str, page: str, link: str, image: str, message: str, headline: str, button: str = "SHOP_NOW") -> str:
        story = {"page_id": page, "link_data": {"link": link, "message": message, "name": headline, "image_hash": image, "call_to_action": {"type": button, "value": {"link": link}}}}
        creative = self.call("POST", f"{self.account}/adcreatives", {"name": name, "object_story_spec": story})["id"]
        return self.call("POST", f"{self.account}/ads", {"name": name, "adset_id": adset, "creative": {"creative_id": creative}, "status": "PAUSED"})["id"]

    def set_budget(self, adset_id: str, minor: int) -> dict:
        return self.call("POST", adset_id, {"daily_budget": minor})

    def pause_all(self) -> int:
        """Pauses every ad set that may spend and reads back. One failure does not keep the others running."""
        # IN_PROCESS right after a pause is the pause itself, so the set's own status decides then.
        on = lambda: [s for s in self.adsets() if s["effective_status"] not in QUIET and s.get("status") != "PAUSED"]      # noqa: E731
        first, bad = on(), []
        # Campaigns first: one write stops all their ad sets, and a small app may do only about 19 writes in five minutes.
        for i in [*dict.fromkeys(s["campaign_id"] for s in first if s.get("campaign_id"))]:
            try:
                self.set_status(i, "PAUSED")
            except Exception as exc:
                bad.append(f"{i}: {exc!r:.80}")
        for s in on() if first else []:
            try:
                self.set_status(s["id"], "PAUSED")
            except Exception as exc:
                bad.append(f"{s['id']}: {exc!r:.80}")
        if first and (left := on()):
            raise MetaError(f"{len(left)} ad sets are still on {[s['id'] for s in left][:5]} {bad[:2]}")
        return len(first)

    def set_status(self, node_id: str, status: str) -> dict:
        if status not in ("ACTIVE", "PAUSED"):
            raise ValueError(status)
        return self.call("POST", node_id, {"status": status})

    def read(self, node_id: str) -> dict:
        return self.call("GET", node_id, {"fields": "id,name,status,effective_status,daily_budget"})
