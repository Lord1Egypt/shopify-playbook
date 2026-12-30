"""Small Shopify Admin GraphQL client: token renewal, cost throttling, version check, read-back helpers.

Facts: version support and fall-forward F:shopify.api.version.fall_forward; token life F:shopify.api.client_credentials.hours;
cost limits F:shopify.api.graphql.query.max_cost. New custom apps come from the Dev Dashboard, not the store admin.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo

API_VERSION = "2026-10"     # supported for 12 months from release; the client fails loudly if Shopify serves another one


class NoTrust(Exception):
    """This machine cannot check who answers: nothing was sent, and waiting does not help."""


def http(method: str, url: str, headers: dict, body: bytes | None, timeout: float = 30):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:     # nobody knows whether it arrived: 599, so reads repeat and writes say so
        if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
            raise NoTrust(f"no trusted certificate for {urllib.parse.urlsplit(url).hostname} on this machine. macOS with Python from python.org: open Applications > Python 3.x > Install Certificates.command. "
                          "Behind a company proxy: set SSL_CERT_FILE to its certificate file") from None
        return 599, {}, json.dumps({"no_answer": str(e)[:200]}).encode()


class ShopifyError(Exception):
    pass


TOKEN_ERRORS = {"shop_not_permitted": "the app and the store are not in the same organization", "application_cannot_be_found": "wrong client id",
                "app_not_installed": "install the app in the store first, or again: rb.token"}


def silent(raw: bytes | None) -> str:
    """"" or why nobody answered, as `http` noted it."""
    d = parse(raw)
    return f"no answer from the other side ({d['no_answer']})" if isinstance(d, dict) and "no_answer" in d else ""


def permanent(shop: str) -> str:
    """The permanent name of a store out of what people paste: the bare name, the address, the admin's address. Anything else comes back as it was."""
    x = shop.strip().strip("\"'").removeprefix("https://").removeprefix("http://").rstrip("/").lower()
    if m := re.match(r"admin\.shopify\.com/store/([a-z0-9][a-z0-9-]*)", x):
        return f"{m[1]}.myshopify.com"
    if m := re.match(r"([a-z0-9][a-z0-9-]*)(?:\.myshopify\.com(?:/.*)?)?$", x):
        return f"{m[1]}.myshopify.com"
    return shop


def unknown_zone(name: str | None) -> bool:
    """Windows brings no time zones: then `zone` says UTC and every day is cut at the wrong hour."""
    if not name:
        return False
    try:
        zoneinfo.ZoneInfo(name)
        return False
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return True


def zone(name: str | None) -> dt.tzinfo:
    """The time zone an account books its days in. UTC when it does not say or this machine does not know the name."""
    try:
        return zoneinfo.ZoneInfo(name) if name else dt.timezone.utc
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return dt.timezone.utc


def parse(raw: bytes | None) -> dict | list | None:
    """None when the answer is not JSON: a gateway's HTML error page is a failed call, not a crash."""
    try:
        return json.loads(raw or b"{}")
    except ValueError:
        return None


class Shopify:
    def __init__(self, shop: str, client_id: str, client_secret: str, version: str = API_VERSION, transport=http, sleep=time.sleep, clock=time.time):
        if not shop.endswith(".myshopify.com"):
            raise ValueError("use the permanent *.myshopify.com domain")
        self.shop, self.cid, self.secret, self.version = shop, client_id, client_secret, version
        self.transport, self.sleep, self.clock = transport, sleep, clock
        self._token, self._until = "", 0.0
        self.scopes: set[str] = set()       # what the store granted, known after the first token

    def token(self) -> str:
        if self.clock() > self._until - 600:
            body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.cid, "client_secret": self.secret}).encode()
            for attempt in range(4):
                status, _, raw = self.transport("POST", f"https://{self.shop}/admin/oauth/access_token", {"Content-Type": "application/x-www-form-urlencoded"}, body)
                if status < 500 and status != 429:
                    break
                self.sleep(min(2 ** attempt, 30))
            d = parse(raw)
            if status != 200 or not (d or {}).get("access_token"):
                why = next((f"{k}: {v}" for k, v in TOKEN_ERRORS.items() if k in raw.decode("utf-8", "replace")), silent(raw) or "no known reason in the answer")
                raise ShopifyError(f"token request failed with {status} ({why})")
            self.scopes = set(filter(None, (d.get("scope") or "").split(",")))
            self._token, self._until = d["access_token"], self.clock() + float(d.get("expires_in", 86399))
        return self._token

    def gql(self, query: str, variables: dict | None = None) -> dict:
        body = json.dumps({"query": query, "variables": variables or {}}).encode()
        write = query.lstrip().startswith("mutation")
        for attempt in range(6):
            status, headers, raw = self.transport("POST", f"https://{self.shop}/admin/api/{self.version}/graphql.json",
                                                  {"Content-Type": "application/json", "X-Shopify-Access-Token": self.token()}, body)
            served = headers.get("x-shopify-api-version")
            if served and served != self.version:
                raise ShopifyError(f"asked for API {self.version}, Shopify served {served}: update the version and re-test")
            d = parse(raw)
            if status == 429 or ((status >= 500 or d is None) and not write):
                self.sleep(min(2 ** attempt, 30))
                continue
            if status != 200 or d is None:
                raise ShopifyError(f"HTTP {status}" + (" on a write: read the target back before trying again" if write else ""))
            errors = d.get("errors") or []
            codes = {(e.get("extensions") or {}).get("code") for e in errors if isinstance(e, dict)}
            if "INTERNAL_SERVER_ERROR" in codes and not write:
                self.sleep(min(2 ** attempt, 30))
                continue
            if "THROTTLED" in codes:    # rejected before running, safe to repeat
                cost = (d.get("extensions") or {}).get("cost") or {}
                st = cost.get("throttleStatus") or {}
                need = cost.get("requestedQueryCost", 100) - st.get("currentlyAvailable", 0)
                self.sleep(max(1.0, need / max(st.get("restoreRate", 50), 1)))
                continue
            if errors:
                raise ShopifyError(json.dumps(errors)[:500])
            if warned := [w for s in (d.get("extensions") or {}).get("search") or [] for w in s.get("warnings") or []]:
                raise ShopifyError(f"a search filter was ignored and everything came back: {json.dumps(warned)[:300]}")
            for payload in (d.get("data") or {}).values():
                if isinstance(payload, dict) and payload.get("userErrors"):
                    raise ShopifyError(json.dumps(payload["userErrors"])[:500])
            return d["data"]
        raise ShopifyError(f"gave up after 6 tries: {silent(raw) or f'HTTP {status}'}")

    def orders_since(self, iso: str):
        q = """query($after: String, $q: String!) { orders(first: 100, after: $after, query: $q, sortKey: UPDATED_AT) {
          pageInfo { hasNextPage endCursor }
          nodes { id name createdAt updatedAt cancelledAt test displayFinancialStatus displayFulfillmentStatus
            currentTotalPriceSet { shopMoney { amount currencyCode } }
            originalTotalPriceSet { shopMoney { amount } }
            totalRefundedSet { shopMoney { amount } }
            lineItems(first: 50) { pageInfo { hasNextPage } nodes { quantity product { id } variant { id title product { id } } } } } } }"""
        after = None
        while True:
            page = self.gql(q, {"after": after, "q": f"updated_at:>='{iso}'"})["orders"]
            yield from page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return
            after = page["pageInfo"]["endCursor"]

    def info(self) -> dict:
        return self.gql("query { shop { name myshopifyDomain currencyCode ianaTimezone timezoneOffsetMinutes plan { publicDisplayName shopifyPlus partnerDevelopment } } }")["shop"]

    def disputes(self) -> list[dict] | None:
        """The last 120 days of Shopify Payments. None = the store has no such account or the scope is missing: unknown, not zero.
        By day and not "the newest 50": without a sort key the list may run by id, and ids stop growing with time (F:shopify.ids.no_order)."""
        since = (dt.datetime(1970, 1, 1) + dt.timedelta(seconds=self.clock(), days=-120)).date()
        acc = self.gql("query($q: String!) { shopifyPaymentsAccount { disputes(first: 100, reverse: true, query: $q) { edges { node { id status type initiatedAt evidenceDueBy amount { amount currencyCode } } } } } }", {"q": f"initiated_at:>='{since}'"})["shopifyPaymentsAccount"]
        return None if acc is None else [e["node"] for e in acc["disputes"]["edges"]]

    def payouts(self) -> list[dict] | None:
        acc = self.gql("query { shopifyPaymentsAccount { payouts(first: 20, reverse: true) { nodes { id issuedAt status transactionType net { amount currencyCode } } } } }")["shopifyPaymentsAccount"]
        return None if acc is None else acc["payouts"]["nodes"]

    def product(self, gid: str) -> dict | None:
        """None when the store has no such product any more."""
        return self.gql("""query($id: ID!) { product(id: $id) { id title status
          variants(first: 100) { pageInfo { hasNextPage } nodes { id title price inventoryQuantity inventoryItem { tracked unitCost { amount } } } } } }""", {"id": gid})["product"]

    # --- a new product: always a draft first, found again by its tag, so a second run makes no second product

    def find_by_tag(self, tag: str) -> list[dict]:
        """Exact matches only: the search may also return tags that begin the same way."""
        found = self.gql("query($q: String!) { products(first: 20, query: $q) { nodes { id title status tags } } }", {"q": f"tag:'{tag}'"})["products"]["nodes"]
        return [x for x in found if tag in x["tags"]]

    def page(self, gid: str, publication: str) -> dict:
        """What a visitor of the web shop can reach: status, address and whether that channel shows it."""
        return self.gql("query($id: ID!, $publicationId: ID!) { product(id: $id) { id status handle publishedOnPublication(publicationId: $publicationId) } }",
                        {"id": gid, "publicationId": publication})["product"]

    def location(self) -> str | None:
        """The one place stock is counted in. None when there are several: then a person says which."""
        nodes = [x for x in self.gql("query { locations(first: 5) { nodes { id name isActive } } }")["locations"]["nodes"] if x["isActive"]]
        return nodes[0]["id"] if len(nodes) == 1 else None

    def create_draft(self, product: dict) -> dict:
        return self.gql("""mutation($synchronous: Boolean!, $productSet: ProductSetInput!) {
          productSet(synchronous: $synchronous, input: $productSet) { product { id status variants(first: 100) { nodes { id price } } } userErrors { field message } } }""",
                        {"synchronous": True, "productSet": {**product, "status": "DRAFT"}})["productSet"]["product"]

    def online_store(self) -> str | None:
        """The publication of the web shop: the only kind that can publish at a later time. None when that does not single one out."""
        nodes = [e["node"] for e in self.gql("query { publications(first: 20) { edges { node { id autoPublish supportsFuturePublishing } } } }")["publications"]["edges"]]
        found = [x["id"] for x in nodes if x["supportsFuturePublishing"]]
        return found[0] if len(found) == 1 else None

    def publish(self, product_gid: str, publication: str) -> dict:
        return self.gql("""mutation($id: ID!, $input: [PublicationInput!]!, $publicationId: ID!) {
          publishablePublish(id: $id, input: $input) { publishable { publishedOnPublication(publicationId: $publicationId) } userErrors { field message } } }""",
                        {"id": product_gid, "input": [{"publicationId": publication}], "publicationId": publication})["publishablePublish"]["publishable"]

    # --- orders to who ships them, and money back

    def open_orders(self) -> list[dict]:
        """Every open order that is not shipped, with its address: needs protected customer data level 2 (rb.connect)."""
        q = """query($after: String, $q: String!) { orders(first: 50, after: $after, query: $q, sortKey: CREATED_AT) {
          pageInfo { hasNextPage endCursor }
          nodes { id name createdAt cancelledAt test displayFulfillmentStatus note tags phone displayFinancialStatus paymentGatewayNames risk { recommendation }
            currentTotalPriceSet { shopMoney { amount currencyCode } } totalRefundedSet { shopMoney { amount } }
            shippingAddress { name address1 address2 zip city province provinceCode countryCodeV2 phone }
            lineItems(first: 50) { pageInfo { hasNextPage } nodes { title variantTitle sku quantity currentQuantity product { id } variant { id } } } } } }"""
        after, out = None, []
        while True:
            page = self.gql(q, {"after": after, "q": "status:open fulfillment_status:unfulfilled"})["orders"]
            out += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return out
            after = page["pageInfo"]["endCursor"]

    def personal(self) -> bool | None:
        """May the app see names and addresses (protected customer data level 2)? Raises when not, None when there is no order to try it on."""
        nodes = self.gql("query { orders(first: 1, reverse: true) { nodes { id email phone shippingAddress { name address1 } } } }")["orders"]["nodes"]
        return True if nodes else None

    def find_order(self, number: str, whose=None) -> dict | None:
        """One order by the number the buyer sees (#1007) or by its long id, with what a reply needs. None when it is not exactly one."""
        n = "".join(str(int(c)) if c.isdecimal() else c for c in number.strip().lstrip("#"))       # Arabic digits too
        q = f"id:{n}" if n.isdigit() and len(n) >= 9 else "name:" + re.sub(r"[^\w-]", "", n)
        found = self.gql("""query($q: String!) { orders(first: 10, query: $q) { nodes { id name createdAt cancelledAt email phone customerLocale displayFinancialStatus displayFulfillmentStatus paymentGatewayNames tags risk { recommendation }
          currentTotalPriceSet { presentmentMoney { amount currencyCode } } totalRefundedSet { presentmentMoney { amount } } shippingAddress { name address1 city zip countryCodeV2 phone }
          lineItems(first: 50) { nodes { title quantity } } refunds(first: 20) { id createdAt totalRefundedSet { presentmentMoney { amount currencyCode } } }
          fulfillments(first: 10) { status createdAt deliveredAt estimatedDeliveryAt trackingInfo(first: 10) { company number url } } } } }""", {"q": q})["orders"]["nodes"]
        same = [o for o in found if q.startswith("id:") or re.sub(r"[^\w-]", "", o["name"]).lower() == q[5:].lower()]
        if whose and len(same) > 1:        # two stores or a changed prefix: the sender says which
            same = [o for o in same if whose(o)]
        return same[0] if len(same) == 1 else None

    def refund_quote(self, order_gid: str) -> dict | None:
        """What Shopify itself would send back for the whole order, and by which way."""
        return self.gql("""query($id: ID!) { order(id: $id) { id name currentTotalPriceSet { shopMoney { amount currencyCode } presentmentMoney { currencyCode } } totalRefundedSet { shopMoney { amount } }
          suggestedRefund(suggestFullRefund: true) { maximumRefundableSet { shopMoney { amount } } shipping { amountSet { shopMoney { amount } } }
            refundLineItems { quantity lineItem { id } }
            suggestedTransactions { gateway kind amountSet { shopMoney { amount } } parentTransaction { id } } } } }""", {"id": order_gid})["order"]

    def refund(self, body: dict, key: str) -> dict:
        """key: the same on every try, so that a repeated call cannot pay twice."""
        return self.gql("""mutation($input: RefundInput!, $key: String!) { refundCreate(input: $input) @idempotent(key: $key) {
          refund { id totalRefundedSet { shopMoney { amount currencyCode } } } userErrors { field message } } }""", {"input": body, "key": key})["refundCreate"]["refund"]

    # --- parcels

    def to_ship(self, order_gid: str) -> dict | None:
        """The order's open hand-overs, or None when the store does not know the order."""
        return self.gql("""query($id: ID!) { order(id: $id) { id name cancelledAt displayFinancialStatus
          fulfillments(first: 10) { trackingInfo(first: 10) { number } }
          fulfillmentOrders(first: 10) { edges { node { id status supportedActions { action } lineItems(first: 50) { edges { node { id remainingQuantity } } } } } } } }""",
                        {"id": order_gid})["order"]

    def fulfil(self, fulfillment_order: str, company: str, number: str, url: str | None, notify: bool) -> dict:
        track = {"company": company, "number": number, **({"url": url} if url else {})}
        return self.gql("""mutation($fulfillment: FulfillmentInput!) { fulfillmentCreate(fulfillment: $fulfillment) {
          fulfillment { id status trackingInfo(first: 10) { company number url } } userErrors { field message } } }""",
                        {"fulfillment": {"lineItemsByFulfillmentOrder": [{"fulfillmentOrderId": fulfillment_order}], "trackingInfo": track, "notifyCustomer": notify}})["fulfillmentCreate"]["fulfillment"]

    def set_prices(self, product_gid: str, prices: dict[str, str]) -> dict:
        return self.gql("""mutation($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
          productVariantsBulkUpdate(productId: $productId, variants: $variants) { productVariants { id price } userErrors { field message } } }""",
                        {"productId": product_gid, "variants": [{"id": k, "price": v} for k, v in prices.items()]})

    def set_status(self, product_gid: str, status: str) -> dict:
        if status not in ("ACTIVE", "DRAFT", "ARCHIVED"):
            raise ValueError(status)
        return self.gql("""mutation($product: ProductUpdateInput!) { productUpdate(product: $product) { product { id status } userErrors { field message } } }""",
                        {"product": {"id": product_gid, "status": status}})
