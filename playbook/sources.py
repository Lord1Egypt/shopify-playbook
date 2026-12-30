"""Re-read source pages and flag quotes that are no longer there. Reads public pages only, one host at a time.

A page that refuses the request, needs JavaScript or sits behind a login is reported as "unreadable" and left alone:
open it by hand or with a normal page reader. Nothing here works around a block.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import defaultdict

AGENT = "shopify-playbook-source-check/1.0"


def plain(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw)).translate(str.maketrans("“”„‘’–—\u00a0\u202f", "\"\"\"''--  "))
    return re.sub(r"[\s|]+", " ", text).strip().lower()


def quote_state(quote: str, page: str) -> str:
    """found | changed (most words still there) | missing. A quote may join pieces with ' ... '."""
    parts = [plain(p) for p in re.split(r"\s*(?:\.\.\.|…)\s*", quote) if p.strip()]
    if all(p in page for p in parts):
        return "found"
    if all(re.sub(r"\W+", "", p) in re.sub(r"\W+", "", page) for p in parts):       # markup split the words
        return "found"
    words = set(re.findall(r"\w{4,}", " ".join(parts)))
    return "changed" if words and sum(w in page for w in words) / len(words) >= 0.7 else "missing"


def fetch(url: str, timeout: float = 20) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,text/plain,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            kind = r.headers.get("Content-Type", "")
            if not any(x in kind for x in ("text", "json", "xml")):
                return r.status, ""
            return r.status, r.read(8_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return 0, ""


def allowed(url: str, cache: dict, get=fetch) -> bool:
    p = urllib.parse.urlsplit(url)
    root = f"{p.scheme}://{p.netloc}"
    if root not in cache:
        rp = urllib.robotparser.RobotFileParser()
        status, text = get(root + "/robots.txt")
        rp.parse(text.splitlines() if status == 200 else [])
        cache[root] = rp
    return cache[root].can_fetch(AGENT, url)


def verify(items: list[dict], get=fetch, pause: float = 1.0, sleep=time.sleep) -> list[dict]:
    """items: facts. Returns one row per fact: state is found, changed, missing or unreadable."""
    by_url = defaultdict(list)
    for f in items:
        by_url[f["source_url"]].append(f)
    robots, out, last = {}, [], {}
    for url, group in by_url.items():
        host = urllib.parse.urlsplit(url).netloc
        if host in last:
            sleep(max(0.0, pause - (time.monotonic() - last[host])))
        if not allowed(url, robots, get):
            status, text = -1, ""
        else:
            status, text = get(url)
        last[host] = time.monotonic()
        page = plain(text)
        for f in group:
            state = quote_state(f["quote"], page) if status == 200 and len(page) > 200 else "unreadable"
            out.append({"id": f["id"], "state": state, "status": status, "url": url})
    return out
