"""Google Ads for the live loop: read the cost per day and product, pause, and lower a daily budget. It never creates, enables or raises anything.

NOT YET RUN AGAINST A REAL ACCOUNT. Requests and answers follow tests/contracts/google (official documentation and Google's own
client library, read 2026-12-30). Money comes in micros (1,000,000 = one unit), whole numbers come as strings.
Cost per product: Shopping rows carry the item id, which Shopify's own Google app writes as shopify_<country>_<product>_<variant>.
Everything else (Performance Max beyond Shopping, search, video) is booked on the campaign, and on a product only when the
campaign's name carries the tag [pb:PRODUCT_ID].
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import math
import re
import time
import urllib.parse

from . import rsa
from .meta import ZERO_DECIMAL
from .shopify import http, parse, silent, zone

VERSION = "v26"
ITEM = re.compile(r"shopify_[a-z]{2}_(\d+)_", re.I)
RETRY = {"RESOURCE_TEMPORARILY_EXHAUSTED", "TRANSIENT_ERROR", "DEADLINE_EXCEEDED"}


class GoogleAdsError(Exception):
    pass


def service_account_token(key: dict, transport=http, clock=time.time, sign=None) -> tuple[str, float]:
    """A signed request with the key file of a service account."""
    b64 = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=")       # noqa: E731
    now = int(clock())
    claim = {"iss": key["client_email"], "scope": "https://www.googleapis.com/auth/adwords", "aud": key["token_uri"], "iat": now, "exp": now + 3600}
    text = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + b64(json.dumps(claim).encode())
    if sign is None:
        def sign(data: bytes) -> bytes:
            return rsa.sign(key["private_key"], data)
    form = {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": (text + b"." + b64(sign(text))).decode()}
    return _token(key["token_uri"], form, transport, now)


def _token(url: str, form: dict, transport, now: float) -> tuple[str, float]:
    status, _, raw = transport("POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(form).encode())
    d = parse(raw) or {}
    if status != 200 or not d.get("access_token"):
        raise GoogleAdsError(f"token request failed with {status}: {silent(raw)}{str(d.get('error', ''))[:80]} {str(d.get('error_description', ''))[:120]}")
    return d["access_token"], now + float(d.get("expires_in", 3600))


class GoogleAds:
    name = "Google"

    def __init__(self, customer: str, get_token, login_customer: str | None = None, transport=http, sleep=time.sleep, clock=time.time):
        """get_token() -> (token, valid until). customer: the ten digits, with or without dashes. login_customer: only through a manager account."""
        self.customer = re.sub(r"\D", "", customer)
        self.login = re.sub(r"\D", "", login_customer or "")
        self.get_token, self.transport, self.sleep, self.clock = get_token, transport, sleep, clock
        self._token, self._until, self._info = "", 0.0, None
        self._mixed: dict[str, set] = {}

    def call(self, path: str, body: dict):
        for attempt in range(5):
            if self.clock() > self._until - 300:
                self._token, self._until = self.get_token()
            headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self._token}", **({"login-customer-id": self.login} if self.login else {})}
            status, _, raw = self.transport("POST", f"https://googleads.googleapis.com/{VERSION}/customers/{self.customer}/{path}", headers, json.dumps(body).encode())
            d = parse(raw)
            err = (d[0] if isinstance(d, list) and d and isinstance(d[0], dict) else d if isinstance(d, dict) else {}).get("error") or {}
            codes = {v for x in err.get("details") or [] for e in x.get("errors") or [] for v in (e.get("errorCode") or {}).values()}
            # Everything here is a read, a pause or a budget set to a number: safe to repeat.
            if status >= 500 or d is None or codes & RETRY:
                self.sleep(min(10 * 3 ** attempt, 120))
                continue
            if status != 200 or err:
                raise GoogleAdsError(f"{status} {sorted(codes)} {str(err.get('message', ''))[:200]}")
            return d
        raise GoogleAdsError(silent(raw) or "rate limited or down for too long")

    def query(self, gaql: str) -> list[dict]:
        return [r for batch in self.call("googleAds:searchStream", {"query": gaql}) for r in batch.get("results", [])]

    def info(self) -> dict:
        if self._info is None:
            self._info = self.query("SELECT customer.id, customer.currency_code, customer.time_zone, customer.status, customer.test_account FROM customer LIMIT 1")[0]["customer"]
        return self._info

    def currency(self) -> str:
        return self.info()["currencyCode"]

    def zone(self):
        return zone(self.info().get("timeZone"))

    def daily(self, since: dt.date, until: dt.date) -> list[tuple[dt.date, str, float]]:
        """(day, name with a product tag if known, cost in the account's currency). Adds up to the campaigns' total, which is what is billed."""
        span = f"segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'"
        total: dict[tuple, float] = {}
        names = {}
        for r in self.query(f"SELECT segments.date, campaign.id, campaign.name, metrics.cost_micros, metrics.clicks, metrics.conversions FROM campaign WHERE {span}"):
            k = (r["segments"]["date"], r["campaign"]["id"])
            total[k] = total.get(k, 0) + int(r["metrics"].get("costMicros", 0)) / 1e6
            names[k[1]] = r["campaign"].get("name", "")
        out = []
        recent = until - dt.timedelta(days=7)
        self._mixed = {}
        for r in self.query("SELECT segments.date, segments.product_item_id, campaign.id, metrics.cost_micros, metrics.clicks, metrics.conversions "
                            f"FROM shopping_performance_view WHERE {span}"):
            cost, k = int(r["metrics"].get("costMicros", 0)) / 1e6, (r["segments"]["date"], r["campaign"]["id"])
            m = ITEM.search(r["segments"].get("productItemId") or "")
            if m and cost and dt.date.fromisoformat(k[0]) >= recent:
                self._mixed.setdefault(str(k[1]), set()).add(m[1])
            if m and cost and k in total:
                cost = min(cost, total[k])
                total[k] -= cost
                out.append((dt.date.fromisoformat(k[0]), f"[pb:{m[1]}]", cost))
        return out + [(dt.date.fromisoformat(d), names[c], x) for (d, c), x in total.items() if x > 0.005]

    def mixed(self) -> dict[str, set]:
        """Campaign -> products its Shopping rows named in the last week of the report read last: one campaign may sell many."""
        return self._mixed

    def running(self) -> list[dict]:
        return [{**r["campaign"], "budget": r.get("campaignBudget") or {}} for r in self.query("SELECT campaign.id, campaign.name, campaign.status, campaign.serving_status, campaign.primary_status, campaign.advertising_channel_type, "
                                                  "campaign_budget.id, campaign_budget.amount_micros, campaign_budget.explicitly_shared, campaign_budget.reference_count, campaign_budget.period "
                                                  "FROM campaign WHERE campaign.status != 'REMOVED'") if r["campaign"].get("status") == "ENABLED"]

    @staticmethod
    def a_day(rows: list[dict]) -> float | None:
        """Average daily budget of these rows of `running`, a shared one counted once. None = not a daily budget. One day may cost twice as much: F:gads.budget.daily_max."""
        budgets = {r["budget"].get("id") or r["id"]: r["budget"] for r in rows}
        if any(b.get("period", "DAILY") != "DAILY" or not b.get("amountMicros") for b in budgets.values()):
            return None
        return sum(int(b["amountMicros"]) for b in budgets.values()) / 1e6

    @staticmethod
    def lowerable(rows: list[dict]) -> bool:
        """Can `lower` do it? Not when a shared budget also pays for a campaign outside these rows (F:google.ads.budget.shared)."""
        pays: dict[str, int] = {}
        for r in rows:
            pays[r["budget"].get("id") or ""] = pays.get(r["budget"].get("id") or "", 0) + 1
        return bool(rows) and "" not in pays and GoogleAds.a_day(rows) is not None and all(int(r["budget"].get("referenceCount") or 1) <= pays[r["budget"]["id"]] for r in rows)

    def lower(self, rows: list[dict], factor: float) -> None:
        """Daily budgets of these rows of `running` times factor, at once. The caller reads back."""
        if not 0 < factor < 1 or not self.lowerable(rows):
            raise GoogleAdsError("only daily budgets of these campaigns alone, and only downward")
        unit = 1_000_000 if self.currency() in ZERO_DECIMAL else 10_000        # the amount must be a multiple of the smallest coin
        new = {r["budget"]["id"]: math.floor(int(r["budget"]["amountMicros"]) * factor / unit + 1e-6) * unit for r in rows}
        self.call("campaignBudgets:mutate", {"operations": [{"updateMask": "amount_micros", "update": {"resourceName": f"customers/{self.customer}/campaignBudgets/{i}", "amountMicros": str(x)}} for i, x in new.items()]})

    def pause_all(self) -> int:
        return self.pause(self.running())

    def pause(self, first: list[dict]) -> int:
        """Pauses these rows of `running` and reads back."""
        why, mine = "", {c["id"] for c in first}
        if first:
            d = self.call("campaigns:mutate", {"operations": [{"updateMask": "status", "update": {"resourceName": c["resourceName"], "status": "PAUSED"}} for c in first], "partialFailure": True})
            why = str((d.get("partialFailureError") or {}).get("message", ""))[:200]       # 200 although some failed
            if left := [c for c in self.running() if c["id"] in mine]:
                raise GoogleAdsError(f"{len(left)} campaigns are still on {[c['id'] for c in left][:5]} {why}")
        return len(first)
