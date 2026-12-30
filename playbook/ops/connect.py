"""From accounts to the first `ops live read`: the secrets file, and one read-only look at every platform that says what is missing and what to click.

`check` writes nothing anywhere and prints no secret: every text passes `Look.say`, which blanks the values of the names marked secret, also inside an answer of a platform.
"""

from __future__ import annotations

import datetime as dt
import difflib
import os
import re
import stat
import urllib.parse
from pathlib import Path

from .live import QUIET, TAG, NoMeta
from .shopify import NoTrust, Shopify, permanent, unknown_zone

# What to type on the app's Versions page. A write scope brings the matching read scope with it.
READ_SCOPES = ("read_orders", "read_all_orders", "read_products", "read_inventory", "read_shopify_payments_accounts", "read_shopify_payments_disputes", "read_shopify_payments_payouts")
LATER_SCOPES = {"write_products": "take a product off sale (`ops live write`), prices, `ops launch`", "read_publications": "`ops launch publish`", "write_publications": "`ops launch publish`", "read_locations": "stock of a new product",
                "read_merchant_managed_fulfillment_orders": "parcel numbers (`ops track`)", "write_merchant_managed_fulfillment_orders": "parcel numbers (`ops track`)", "write_orders": "`ops refund`"}
PAGE_RIGHTS = ("pages_show_list", "pages_read_engagement", "pages_manage_ads")       # F:metaapi.token.page_rights

# (name, secret, what to write). None = a heading
NAMES = (
    (None, False, "Shopify: Dev Dashboard > Apps > the app > Settings (rb.connect step 4)"),
    ("SHOPIFY_SHOP", False, "the store's permanent name, my-store.myshopify.com"), ("SHOPIFY_CLIENT_ID", False, ""), ("SHOPIFY_CLIENT_SECRET", True, ""),
    ("STORE_STARTED_AT", False, "today for a running store, opening day of a new one: 2027-01-05"),
    (None, False, "Meta: digits of the ad account, token of the system user (rb.connect step 6). No Meta ads: leave empty"),
    ("META_AD_ACCOUNT_ID", False, ""), ("META_SYSTEM_USER_TOKEN", True, ""), ("META_TOKEN_ENDS", False, "day the token ends, 60 days after it was made, or never"),
    ("ACCOUNT_TO_USD", False, "USD for ONE unit of the ad account's currency, about 0.02 for EGP; empty for USD"), ("AD_TAX", False, "tax on ads that nobody gives back: 0.14 for an unregistered owner in Egypt"),
    (None, False, "none = Meta is the only ad platform. no-ads = nothing is advertised anywhere. Else a list: tiktok,google,csv"),
    ("OTHER_ADS", False, ""),
    (None, False, "TikTok (rb.connect step 7), only with tiktok above. The first two only for `ops connect tiktok`, empty them afterwards"),
    ("TIKTOK_APP_ID", False, ""), ("TIKTOK_APP_SECRET", True, ""), ("TIKTOK_ADVERTISER_ID", False, ""), ("TIKTOK_ACCESS_TOKEN", True, "`ops connect tiktok` writes it"), ("TIKTOK_TO_USD", False, ""),
    (None, False, "Google Ads (rb.connect step 8), only with google above"),
    ("GOOGLE_ADS_CUSTOMER_ID", False, ""), ("GOOGLE_ADS_KEY_FILE", False, "path of the service account's JSON, outside the repo"), ("GOOGLE_TO_USD", False, ""), ("GOOGLE_ADS_LOGIN_CUSTOMER_ID", False, "only through a manager account"),
    (None, False, "The owner"),
    ("OWNER_PUBLIC_KEY", False, "code of tools/approve.html on the owner's phone (rb.approvals)"), ("OWNER_KEY", True, "only without the line above"), ("OWNER_LANG", False, "ar-EG, ar, en, de, tr"), ("OWNER_CURRENCY", False, "EGP:50 = units for one USD, for the daily message"),
    ("PLATFORM_LIMITS_SET", False, "yes, once the ad account and the card have a limit of their own"),
)
KNOWN = {n: secret for n, secret, _ in NAMES if n}


# --- the secrets file

def template() -> str:
    out = ["# One NAME=value a line, no quotes. Empty = not used. Nothing of this into a chat, a mail, a screenshot or a repo.",
           "# What is missing or refused: python3 -m playbook ops connect check"]
    for name, _, text in NAMES:
        out += ["", f"# {text}"] if name is None else [*([f"# {name}: {text}"] if text else []), f"{name}="]
    return "\n".join(out) + "\n"


def create(state: Path, root: Path, where: str | None) -> str:
    """An empty file only its user can read, and state/secrets.path that points at it. An existing file is kept as it is."""
    f = Path(where or "~/.playbook/secrets.env").expanduser().resolve()
    if f.is_relative_to(root.resolve()):
        raise SystemExit(f"{f} lies inside the repo: name a place outside of it")
    state.mkdir(parents=True, exist_ok=True)
    if there := f.exists():
        if not f.is_file():
            raise SystemExit(f"{f} is a folder: name the file")
    else:
        f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
            fh.write(template())
    (state / "secrets.path").write_text(f"{f}\n", encoding="utf-8")
    return f"{'kept' if there else 'created'} {f}, and every `ops` command here reads it from now on. The owner fills it in an editor, not in a chat. Then: ops connect check"


def read(f: Path) -> dict[str, str]:
    out = {}
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        name, eq, x = line.strip().removeprefix("export ").partition("=")
        if eq and not name.startswith("#"):
            out[name.strip()] = x.strip().strip("\"'").strip()
    return out


def path(state: Path) -> Path | None:
    f = state / "secrets.path"
    return Path(f.read_text(encoding="utf-8").strip()).expanduser() if f.exists() else None


def load(state: Path, env) -> str:
    """Puts the file's values into the environment; they win over what an old shell still holds. Returns what went wrong, or ""."""
    try:
        f = path(state)
        if f:
            env.update({k: v for k, v in read(f).items() if v and k in KNOWN})
    except (OSError, ValueError) as exc:
        return f"the secrets file that state/secrets.path names cannot be read: {exc!s:.200}"
    return ""


def put(f: Path, name: str, value: str) -> None:
    """Changes one line and keeps the rest and its mode."""
    text = f.read_text(encoding="utf-8-sig")
    new, n = re.subn(rf"(?m)^{name}=.*$", lambda _: f"{name}={value}", text, count=1)
    f.write_text(new if n else f"{text.rstrip()}\n{name}={value}\n", encoding="utf-8")


def tiktok_token(state: Path, env, transport, address: str) -> str:
    """Trades the code in the address TikTok sent the owner back to for a token that does not expire, and writes it into the secrets file."""
    from .tiktok import BASE, parse
    f = path(state)
    if f is None or not (env.get("TIKTOK_APP_ID") and env.get("TIKTOK_APP_SECRET")):
        raise SystemExit("needs the secrets file (`ops connect new`) with TIKTOK_APP_ID and TIKTOK_APP_SECRET, from the app's page in the TikTok developer portal")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(address.strip()).query)
    code = (q.get("auth_code") or q.get("code") or [""])[0]
    if not code:
        raise SystemExit("no auth_code in that address: approve again and copy the whole line of the browser")
    import json
    body = json.dumps({"app_id": env["TIKTOK_APP_ID"], "secret": env["TIKTOK_APP_SECRET"], "auth_code": code}).encode()
    status, _, raw = transport("POST", BASE + "oauth2/access_token/", {"Content-Type": "application/json"}, body)
    d = parse(raw) or {}
    got = d.get("data") or {}
    if status != 200 or d.get("code") != 0 or not got.get("access_token"):
        raise SystemExit(f"TikTok gave no token ({status} {d.get('code')} {str(d.get('message', ''))[:160]}). A code lives one hour and works once: approve again")
    put(f, "TIKTOK_ACCESS_TOKEN", got["access_token"])
    ids = [str(x) for x in got.get("advertiser_ids") or []]
    if len(ids) == 1 and not env.get("TIKTOK_ADVERTISER_ID"):
        put(f, "TIKTOK_ADVERTISER_ID", ids[0])
    return f"token written into {f}. Ad accounts it opens: {', '.join(ids) or 'none'}" + ("" if len(ids) == 1 else ". Write the right one as TIKTOK_ADVERTISER_ID") + ". Empty TIKTOK_APP_SECRET now, then: ops connect check"


# --- the look

class Look:
    """Lines of the check. STOP = the first read-only day cannot start; look = it can, and something is wrong or unwatched; later = needed for a step that writes."""

    def __init__(self, env):
        self.lines: list[tuple[str, str, str, str]] = []
        self.hide = sorted({y for k, secret in KNOWN.items() if secret and len(x := env.get(k) or "") > 3 and x != "practice" for y in (x, urllib.parse.quote(x, safe=""), urllib.parse.quote_plus(x))}, key=len, reverse=True)

    def say(self, level: str, area: str, text: str, then: str = "") -> None:
        for x in self.hide:
            text, then = text.replace(x, "[hidden]"), then.replace(x, "[hidden]")
        self.lines.append((level, area, text, then))

    @property
    def stops(self) -> int:
        return sum(x[0] == "STOP" for x in self.lines)

    def text(self) -> str:
        out, last = [], ""
        for level, area, text, then in self.lines:
            out += [area] if area != last else []
            out += [f"  {level:<6}{text}", *([f"        next: {then}"] if then else [])]
            last = area
        n = self.stops
        out.append(f"{n} thing{'s' * (n > 1)} to repair before the first read-only day, from the top. Then run this again." if n else
                   "ready to read: `ops live read`, then seven days next to the owner's screens (rb.go-live step 2). `later` can wait until a step needs it.")
        return "\n".join(out)


VERSION_PAGE = "Dev Dashboard > Apps > the app > Versions: new version with "
RELEASE = ", Release, then the owner approves the change in the store (admin > Settings > Apps > the app)"
PROTECTED = "Dev Dashboard > Apps > the app > Settings > Access requests > Protected customer data access > Manage: select "


def day(x: str | None) -> dt.date | None:
    try:
        return dt.date.fromisoformat((x or "")[:10])
    except ValueError:
        return None


def machine(k: Look, env, state: Path, root: Path, products: dict, today: dt.date) -> None:
    a = "this machine"
    try:
        f = path(state)
        there = read(f) if f else {}
    except (OSError, ValueError) as exc:
        k.say("STOP", a, f"the secrets file cannot be read: {exc!s:.160}", "ops connect new <its path>")
        f, there = None, {}
    if f:
        k.say("ok", a, f"secrets file {f}")
        if os.name == "posix" and stat.S_IMODE(f.stat().st_mode) & 0o077:
            k.say("look", a, "other users of this machine can read the secrets file", f"chmod 600 {f}")
        if f.resolve().is_relative_to(root.resolve()):
            k.say("look", a, "the secrets file lies inside the repo", "move it out, then `ops connect new <new path>`")
        for name in there:
            if name not in KNOWN:
                near = difflib.get_close_matches(name, KNOWN, 1)
                k.say("look", a, f"nothing reads the name {name}", f"did you mean {near[0]}?" if near else "remove the line")
    if not env.get("STORE_STARTED_AT"):
        k.say("STOP", a, "STORE_STARTED_AT is not set", f"write {today} for a store that already sells, the opening day for a new one")
    elif not (d := day(env["STORE_STARTED_AT"])) or d > today:
        k.say("STOP", a, f"STORE_STARTED_AT={env['STORE_STARTED_AT']} is no past day written as {today}", "correct it")
    names = {x.strip() for x in env.get("OTHER_ADS", "").split(",") if x.strip()}
    if not names or names - {"none", "no-ads", "csv", "tiktok", "google"} or (names & {"none", "no-ads"} and len(names) > 1) or ("no-ads" in names and env.get("META_AD_ACCOUNT_ID")):
        k.say("STOP", a, f"OTHER_ADS={env.get('OTHER_ADS', '')} says not where else ads run", "none = Meta only, no-ads = no paid ads anywhere and no Meta account set, else a list of tiktok, google, csv")
    try:
        if not 0 <= float(env.get("AD_TAX") or 0) < 1:
            raise ValueError
    except ValueError:
        k.say("STOP", a, f"AD_TAX={env['AD_TAX']} is no share", "write 14% as 0.14")
    if not (state / "products.toml").exists():
        k.say("STOP", a, "state/products.toml is missing", "python3 -m playbook init")
    elif not products:
        k.say("look", a, "state/products.toml holds no product: orders are read and count as no income, and no ad can be judged", "one block per product (rb.secrets step 8). Its number stands at the end of the address when the product is open in the admin")
    if not env.get("OWNER_PUBLIC_KEY"):
        k.say("later", a, "no OWNER_PUBLIC_KEY: nothing that costs money can be approved", "rb.approvals step 1")
    if env.get("PLATFORM_LIMITS_SET") != "yes":
        k.say("later", a, "PLATFORM_LIMITS_SET is not yes: `live write` refuses", "a spending limit on the ad account and on the card, then set it")


def rate(k: Look, area: str, name: str, currency: str, env) -> None:
    from .launch import usd_per
    if currency == "USD":
        if env.get(name) and env[name] not in ("1", "1.0"):
            k.say("STOP", area, f"{name}={env[name]}, and the account runs in USD", "empty it")
        return
    now = usd_per(currency)
    about = f"about {now:.4g} by the last known rate" if now else "`fx` prints it"
    try:
        x = float(env.get(name) or 0)
    except ValueError:
        x = 0
    if x <= 0:
        k.say("STOP", area, f"the account runs in {currency} and {name} is no number", f"USD for one {currency}, {about}")
    elif now and not 0.7 < x / now < 1.4:
        k.say("STOP", area, f"{name}={x:g} does not fit {currency}: one is {about}", "USD for one unit, not units for one USD")


def shop_part(k: Look, env, client, products: dict, today: dt.date) -> str | None:
    """client: () -> Shopify, not opened yet. Returns the store's time zone."""
    a = "shopify"
    if miss := [n for n in ("SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET") if not env.get(n)]:
        k.say("STOP", a, f"not set: {', '.join(miss)}", "rb.connect steps 2 to 4. Scopes to type: " + ",".join(READ_SCOPES))
        return None
    if not permanent(env["SHOPIFY_SHOP"]).endswith(".myshopify.com"):
        k.say("STOP", a, f"SHOPIFY_SHOP={env['SHOPIFY_SHOP']} is the address buyers see", "the permanent name ends in .myshopify.com: admin > Settings > Domains")
        return None
    try:
        s: Shopify = client()
        s.token()
    except NoTrust:
        raise
    except Exception as exc:
        why = str(exc)
        k.say("STOP", a, f"no token: {why:.300}", next((v for w, v in {
            "shop_not_permitted": "the app must be made in the store's own organization: open the Dev Dashboard from this store's admin (Settings > Apps > Develop apps) and make it there",
            "app_not_installed": "Dev Dashboard > Apps > the app > Installs: Install app > the store > Install",
            "application_cannot_be_found": "copy the client id again: Dev Dashboard > Apps > the app > Settings",
            "no answer": "the internet connection of this machine, then again"}.items() if w in why), "copy the client id and the secret again (the app > Settings), without a space at the ends, and see that the app is installed in this very store"))
        return None
    have = s.scopes | {"read_" + x.removeprefix("write_") for x in s.scopes if x.startswith("write_")}
    if miss := [x for x in ("read_orders", "read_products") if x not in have]:
        k.say("STOP", a, f"the store has not granted {', '.join(miss)}", VERSION_PAGE + ",".join(sorted({*s.scopes, *READ_SCOPES})) + RELEASE)
        return None
    k.say("ok", a, "the app is installed and gets its token, renewed every day by itself")
    zone = None
    try:
        info = s.info()
        zone = info.get("ianaTimezone")
        k.say("ok", a, f"{info['name']}, {info['myshopifyDomain']}, {info['currencyCode']}, time zone {zone}" + (". A DEV STORE: it never sells" if info["plan"]["partnerDevelopment"] else ""))
        since = today - dt.timedelta(days=7)
        week = [o for o in s.orders_since((since - dt.timedelta(days=1)).isoformat()) if not o["test"] and dt.datetime.fromisoformat(o["createdAt"].replace("Z", "+00:00")).astimezone(_zone(zone)).date() >= since]
        newest = max(week, key=lambda o: o["createdAt"], default=None)
        k.say("ok", a, f"COMPARE with admin > Orders: {len(week)} orders since {since} without test orders" + (f", the newest is {newest['name']}" if newest else ""))
    except Exception as exc:
        why = str(exc)
        k.say("STOP", a, f"orders cannot be read: {why:.300}", PROTECTED + "customer data, Request access (granted at once)" if "not approved" in why or "protected" in why.lower() else VERSION_PAGE + ",".join(sorted({*s.scopes, *READ_SCOPES})) + RELEASE if "ACCESS_DENIED" in why else "rb.token")
        return zone
    for pid in products:
        try:
            if s.product(f"gid://shopify/Product/{pid}") is None:
                k.say("look", a, f"product {pid} of state/products.toml is not in the store", "the digits at the end of the product's address in the admin")
        except Exception as exc:
            k.say("look", a, f"product {pid} cannot be read: {exc!s:.200}")
    if "read_all_orders" not in have:
        k.say("look", a, "read_all_orders is missing: orders older than 60 days are invisible", VERSION_PAGE + "it added" + RELEASE)
    if pay := [x for x in READ_SCOPES if "payments" in x and x not in have]:
        k.say("look", a, f"disputes and late payouts are not watched: {', '.join(pay)} missing", "with Shopify Payments: " + VERSION_PAGE + "them" + RELEASE + ". Without it: fill [manual] in state/products.toml (rb.secrets)")
    else:
        try:
            k.say("ok", a, "Shopify Payments is read") if s.disputes() is not None and s.payouts() is not None else k.say("look", a, "the store has no Shopify Payments: disputes and late payouts come from the processor's own page", "[manual] in state/products.toml")
        except Exception as exc:
            k.say("look", a, f"Shopify Payments cannot be read: {exc!s:.200}")
    try:
        if s.personal() is None:
            k.say("later", a, "no order yet, so nobody knows whether addresses may be read: run this again after the first one")
    except Exception as exc:
        k.say("later", a, f"names and addresses are closed, `ops handoff` and `ops answer` need them: {exc!s:.160}", PROTECTED + "name, address, phone, email, Request access")
    if miss := {x: why for x, why in LATER_SCOPES.items() if x not in have}:
        k.say("later", a, "not granted: " + "; ".join(f"{x} for {why}" for x, why in miss.items()), VERSION_PAGE + "the ones wanted" + RELEASE)
    return zone


def meta_part(k: Look, env, meta, today: dt.date) -> str | None:
    a = "meta"
    names = {x.strip() for x in env.get("OTHER_ADS", "").split(",")}
    if isinstance(meta, NoMeta):
        if names & {"no-ads", "tiktok", "google", "csv"}:
            k.say("ok", a, "no Meta account set: nothing is read there")
        else:
            k.say("STOP", a, "not set: META_AD_ACCOUNT_ID, META_SYSTEM_USER_TOKEN", "rb.connect step 6. The store does not advertise at all: OTHER_ADS=no-ads")
        return None
    if not env.get("META_SYSTEM_USER_TOKEN"):
        k.say("STOP", a, "META_SYSTEM_USER_TOKEN is not set", "Business Settings > Users > System Users > the user > Generate Token (rb.connect step 6)")
        return None
    again = "Business Settings > Users > System Users > the user > Generate Token > the app, tick "
    try:
        info = meta.account_info()
    except NoTrust:
        raise
    except Exception as exc:
        why = str(exc)
        code = (re.match(r"\d+ (\d+) ", why) or ["", ""])[1]
        k.say("STOP", a, f"the ad account cannot be read: {why:.300}", {"190": again + "ads_read", "100": "either the number is wrong (Ads Manager shows it in the address after act=), or: System Users > the user > Assign Assets > Ad accounts > this one",
                                                                      "10": again + "ads_read", "200": "System Users > the user > Assign Assets > Ad accounts > this one, then " + again + "ads_read"}.get(code, "rb.token"))
        return None
    cur, zone = info["currency"], info.get("timezone_name")
    try:
        have = meta.permissions()
    except Exception as exc:
        have = None
        k.say("look", a, f"Meta does not list the token's rights: {exc!s:.160}. The reads below decide")
    if have is not None and not have & {"ads_read", "ads_management"}:
        k.say("STOP", a, "the token has neither ads_read nor ads_management", again + "ads_read")
    k.say("ok" if info.get("account_status") == 1 else "look", a, f"ad account {meta.account}, {cur}, time zone {zone}, " + ("active" if info.get("account_status") == 1 else f"NOT ACTIVE (account_status {info.get('account_status')}): Ads Manager > Account Quality and Billing"))
    rate(k, a, "ACCOUNT_TO_USD", cur, env)
    try:
        spent = {p: sum(float(r["spend"]) for r in meta.insights(p, "account")) for p in ("yesterday", "today", "this_month")}
        k.say("ok", a, f"COMPARE with Ads Manager, all campaigns: yesterday {spent['yesterday']:.2f}, today {spent['today']:.2f}, this month {spent['this_month']:.2f} {cur}. `live read` shows this times ACCOUNT_TO_USD" + (f" times {1 + float(env['AD_TAX']):g} for the tax" if env.get("AD_TAX") else ""))
        on = [s for s in meta.adsets() if s["effective_status"] not in QUIET]
        k.say("ok", a, f"COMPARE: {len(on)} ad sets on" + "".join(f"; {s['name'][:40]} {int(s['daily_budget']) / meta.money(1, cur):.2f} a day" for s in on[:3] if s.get("daily_budget")))
        if loose := [s for s in on if not TAG.search(s["name"])]:
            k.say("look", a, f"{len(loose)} running ad sets have no product tag, so nobody judges them", "end the ad set's name with [pb:<digits of the product>], a person does it in Ads Manager")
        if fixed := [s for s in on if not s.get("daily_budget")]:
            k.say("look", a, f"{len(fixed)} running ad sets have their budget on the campaign or for their lifetime: the caps cannot see it", "daily budgets on the ad set")
    except Exception as exc:
        k.say("STOP", a, f"spend or ad sets cannot be read: {exc!s:.300}", again + "ads_read")
    if not int(info.get("spend_cap") or 0):
        k.say("later", a, "the ad account has no spending limit", "Ads Manager > Billing & payments: account spending limit, before any write")
    if (ends := day(env.get("META_TOKEN_ENDS"))) and ends <= today + dt.timedelta(days=10):
        k.say("STOP" if ends < today else "look", a, f"the token ends on {ends}", again + "the same rights, then the new day into META_TOKEN_ENDS")
    elif not ends and env.get("META_TOKEN_ENDS") != "never":
        k.say("look", a, "META_TOKEN_ENDS holds no day: a token with an end dies after 60 days without a word", "write the day as 2027-03-01, or never when that was chosen")
    if have is not None:
        if "ads_management" not in have:
            k.say("later", a, "ads_management is missing: even the emergency stop cannot pause an ad, a person does it in the app", again + "ads_management before `live write`")
        if miss := [x for x in PAGE_RIGHTS if x not in have]:
            k.say("later", a, f"`ops launch ads` also needs {', '.join(miss)}, the Page and the pixel among the user's assets, and the app published", "rb.connect step 6b")
    return zone


def other_part(k: Look, env, c, now: dt.datetime) -> str | None:
    a, up = c.name.lower(), c.name.upper()
    keys = ("TIKTOK_ADVERTISER_ID", "TIKTOK_ACCESS_TOKEN") if a == "tiktok" else ("GOOGLE_ADS_CUSTOMER_ID", "GOOGLE_ADS_KEY_FILE")
    if miss := [x for x in keys if not env.get(x)]:
        k.say("STOP", a, f"not set: {', '.join(miss)}", f"rb.connect step {7 if a == 'tiktok' else 8}, or take {a} out of OTHER_ADS")
        return None
    try:
        cur, info = c.currency(), c.info()
        zone = info.get("timezone") or info.get("timeZone")
        k.say("ok", a, f"account in {cur}, time zone {zone}" + (". A TEST ACCOUNT: it never shows spend" if info.get("testAccount") else ""))
        rate(k, a, f"{up}_TO_USD", cur, env)
        today = now.astimezone(_zone(zone)).date()
        rows = c.daily(today - dt.timedelta(days=1), today)
        got = {d: sum(x for y, _, x in rows if y == d) for d in (today - dt.timedelta(days=1), today)}
        k.say("ok", a, f"COMPARE with its ads page: yesterday {got[today - dt.timedelta(days=1)]:.2f}, today {got[today]:.2f} {cur}, {len(c.running())} {'ad groups' if a == 'tiktok' else 'campaigns'} on")
        return zone
    except NoTrust:
        raise
    except Exception as exc:
        why = str(exc)
        k.say("STOP", a, f"cannot be read: {why:.300}", next((v for w, v in {
            "40105": "open the app's authorization address, approve, then `ops connect tiktok`", "40001": "the app lacks a scope (rb.connect step 7), or this ad account was not ticked when the owner approved",
            "GOOGLE_ADS_KEY_FILE": "the path of the JSON key, written in full", "private key": "make a new JSON key of the service account", "invalid_grant": "a new JSON key of the service account; is the clock of this machine right?",
            "NOT_APPROVED_FOR_PRODUCTION": "Google Cloud Console > Google Ads API > overview: apply for Explorer access", "ACTION_NOT_PERMITTED": "Google Cloud Console > Google Ads API > overview: apply for Explorer access",
            "USER_PERMISSION_DENIED": "Google Ads > Admin > Access and security: add the service account's e-mail. Through a manager account: GOOGLE_ADS_LOGIN_CUSTOMER_ID", "CUSTOMER_NOT": "the ten digits at the top right of Google Ads, not those of the manager",
            "has not been used in project": "Google Cloud Console > APIs: enable the Google Ads API, wait five minutes", "disabled": "Google Cloud Console > APIs: enable the Google Ads API, wait five minutes"}.items() if w in why), "rb.token"))
        return None


def check(env, state: Path, root: Path, products: dict, client, meta, others: list, now: dt.datetime) -> Look:
    k = Look(env)
    today = now.date()
    machine(k, env, state, root, products, today)
    zones: dict[str, str | None] = {}
    parts = [("shopify", lambda: shop_part(k, env, client, products, today)), ("meta", lambda: meta_part(k, env, meta, today)), *((c.name.lower(), lambda c=c: other_part(k, env, c, now)) for c in others)]
    for name, look in parts:
        try:
            zones[name] = look()
        except NoTrust as exc:
            k.say("STOP", name, str(exc), "the same line helps every platform")
            break
    known = {n: z for n, z in zones.items() if z}
    if odd := sorted({z for z in known.values() if unknown_zone(z)}):
        k.say("STOP", "days", f"this machine does not know the time zone {', '.join(odd)}: every day would be cut in UTC", "python3 -m pip install tzdata")
    elif len({now.replace(tzinfo=None) - now.astimezone(_zone(z)).replace(tzinfo=None) for z in known.values()}) > 1:
        k.say("look", "days", "time zones differ: " + ", ".join(f"{n} {z}" for n, z in known.items()) + ". `live read` counts days as the first ad account does, so orders of a single day differ from the store's screen, sums over a week do not")
    return k


def _zone(name: str):
    from .shopify import zone
    return zone(name)
