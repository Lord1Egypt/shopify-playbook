"""Schemas and lint for the record files that are not numeric facts: tactics, seller experiences, failures."""

from __future__ import annotations

import datetime as dt
import re
import tomllib
from pathlib import Path

from . import ROOT

STAGES = {"product", "supplier", "offer", "creative", "traffic", "conversion", "retention", "operations", "finance", "account"}
# A controlled test or large dataset; B platform or law documentation; C first-hand account with numbers; D opinion
EVIDENCE = {"A", "B", "C", "D"}

SCHEMAS = {
    "tactic": {
        "required": {"id", "stage", "claim", "who", "gains_from_claim", "source_url", "date", "evidence", "quote",
                     "markets", "min_budget_usd", "cost_to_test_usd", "how_to_test", "pass_if", "drop_when", "risk"},
        "optional": {"numbers", "notes", "accessed"},
    },
    "experience": {
        "required": {"id", "outcome", "who", "gains_from_claim", "what_happened", "cause", "lesson", "source_url", "date", "quote", "evidence"},
        "optional": {"numbers", "notes", "accessed", "stage", "market"},
    },
    "avoid": {
        "required": {"id", "stage", "practice", "why_not", "consequence", "source_url"},
        "optional": {"notes", "quote"},
    },
}


# Decision cards. Every string in `facts`, `fees`, `policy_facts` and similar lists is a fact id without the F: prefix.
CARDS = {
    "platforms": ("platform", {
        "required": {"id", "name", "kind", "pros", "cons", "fees", "dropshipping", "seller_access", "payout", "connect", "best_when", "avoid_when", "unverified"},
        "optional": {"facts", "monthly_cost_usd", "notes", "policy_facts"},
    }),
    "countries": ("country", {
        "required": {"id", "name", "role", "facts", "payments", "tax", "consumer_law", "import", "delivery", "channels", "season", "first_test", "blockers", "unverified"},
        "optional": {"notes"},
    }),
    "routes": ("route", {
        "required": {"id", "residence", "title", "sells_to", "opens", "needs", "yearly_cost_usd", "setup_days", "fx_loss_pct", "closed_to", "risks", "facts", "unverified"},
        "optional": {"notes", "upfront_cost_usd", "company_in", "home_in", "person_only"},
    }),
    "suppliers": ("supplier", {
        "required": {"id", "name", "kind", "ships_from", "sells_into", "who_can_join", "cost", "price_level", "delivery", "returns", "connection", "invoice", "pros", "cons",
                     "use_when", "avoid_when", "first_step", "facts", "unverified"},
        "optional": {"notes", "goods_share"},
    }),
    "failures": ("failure", {
        "required": {"id", "area", "trigger", "signal", "threshold", "causes_next", "first_response", "recovery", "prevention", "cost_if_ignored", "stop_when", "basis", "loss_limit"},
        "optional": {"seen_in", "facts", "chain", "guard", "notes", "no_fix"},
    }),
}
# Products somebody looked at, data/candidates.toml. A pass is a price check and nothing more.
CANDIDATE = {"id", "market", "name", "offer", "model", "wholesale_local", "wholesale_note", "wholesale_url", "retail_low_local", "retail_mid_local", "retail_urls", "sellers_seen", "price_basis", "currency", "papers", "difference", "kill", "read", "notes"}
REJECTED = {"id", "market", "name", "wholesale_local", "retail_low_local", "currency", "why", "urls", "read"}
MAX_SHARE = 0.45        # wholesale over the lowest shop price before tax: above it fees, delivery and ads do not fit


def lint_candidates(root: Path = ROOT, today: dt.date | None = None) -> list[str]:
    from . import facts, scenario
    path = root / "data" / "candidates.toml"
    if not path.exists():
        return []
    try:
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return [f"{path.name}: invalid TOML: {exc}"]
    errs, ids, t = [f"{path.name}: unknown table {k}" for k in doc if k not in ("candidate", "rejected")], set(), scenario.tables()
    for kind, need in (("candidate", CANDIDATE), ("rejected", REJECTED)):
        for i, r in enumerate(doc.get(kind, [])):
            w = f"{path.name}:{r.get('id', f'{kind}#{i}')}"
            if miss := {k for k in need if r.get(k) in (None, "", [])}:
                errs.append(f"{w}: missing {sorted(miss)}")
                continue
            if extra := set(r) - need - {"weight_kg", "notes"}:
                errs.append(f"{w}: unknown keys {sorted(extra)}")
            if r["id"] in ids:
                errs.append(f"{w}: duplicate id")
            ids.add(r["id"])
            if not isinstance(r["read"], dt.date) or r["read"] > (today or dt.date.today()):
                errs.append(f"{w}: read must be a TOML date, not in the future")
            if not facts.usd_per(str(r["currency"])):
                errs.append(f"{w}: no rate for currency {r['currency']}")
            for u in [*r.get("retail_urls", []), *r.get("urls", []), *([r["wholesale_url"]] if "wholesale_url" in r else [])]:
                if not str(u).startswith("https://"):
                    errs.append(f"{w}: url must be https: {u}")
            if r["market"] not in t["markets"]:
                errs.append(f"{w}: no parameters for market {r['market']}")
            elif kind == "candidate":
                if r["market"] not in t["models"].get(r["model"], {}).get("markets", []):
                    errs.append(f"{w}: model {r['model']} is not offered in {r['market']}")
                if not r["price_basis"].startswith(("seen", "guess")):
                    errs.append(f"{w}: price_basis starts with seen or guess")
                if not 0 < r["retail_low_local"] <= r["retail_mid_local"]:
                    errs.append(f"{w}: the middle shop price is under the lowest")
                elif (share := r["wholesale_local"] * (1 + t["markets"][r["market"]]["vat"]) / r["retail_low_local"]) > MAX_SHARE:
                    errs.append(f"{w}: wholesale is {share:.2f} of the lowest shop price before tax, over {MAX_SHARE}: it belongs under [[rejected]]")
    return errs


KINDS = {"hosted_builder", "self_hosted", "global_marketplace", "local_marketplace", "social_commerce", "pod_marketplace", "wholesale_marketplace", "cod_platform"}
AREAS = {"product", "supplier", "ads", "payments", "platform_account", "logistics", "cod", "cash", "tax_legal", "customers", "store", "automation", "people", "market"}
BASIS = {"sourced", "know-how", "hypothetical"}


def lint_cards(fact_ids: set[str], record_ids: set[str], root: Path = ROOT) -> list[str]:
    errs: list[str] = []
    seen: dict[str, set[str]] = {}
    for name, (table, sch) in CARDS.items():
        path = root / "data" / f"{name}.toml"
        if not path.exists():
            continue
        try:
            doc = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errs.append(f"{path.name}: invalid TOML: {exc}")
            continue
        ids = seen.setdefault(name, set())
        for i, r in enumerate(doc.get(table, [])):
            w = f"{path.name}:{r.get('id', f'#{i}')}"
            if miss := sch["required"] - set(r):
                errs.append(f"{w}: missing {sorted(miss)}")
            if extra := set(r) - sch["required"] - sch["optional"]:
                errs.append(f"{w}: unknown keys {sorted(extra)}")
            if r.get("id") in ids:
                errs.append(f"{w}: duplicate id")
            ids.add(r.get("id"))
            for key in ("facts", "fees", "policy_facts"):
                for fid in r.get(key, []):
                    if fid not in fact_ids:
                        errs.append(f"{w}: {key} cites unknown fact {fid}")
            for text in _strings(r):
                for fid in re.findall(r"\[F:([a-z0-9._-]+)\]", text):
                    if fid not in fact_ids:
                        errs.append(f"{w}: cites unknown fact {fid}")
            for rid in r.get("seen_in", []):
                if rid not in record_ids:
                    errs.append(f"{w}: seen_in unknown record {rid}")
            if name == "platforms" and r.get("kind") not in KINDS:
                errs.append(f"{w}: kind must be one of {sorted(KINDS)}")
            if name == "failures":
                if r.get("area") not in AREAS:
                    errs.append(f"{w}: area must be one of {sorted(AREAS)}")
                if r.get("basis") not in BASIS:
                    errs.append(f"{w}: basis must be one of {sorted(BASIS)}")
        if name == "failures":
            for r in doc.get(table, []):
                for nxt in r.get("causes_next", []):
                    if nxt not in ids:
                        errs.append(f"failures.toml:{r['id']}: causes_next unknown failure {nxt}")
    return errs


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def record_ids(root: Path = ROOT) -> set[str]:
    out = set()
    for path in (root / "data" / "tactics").glob("*.toml"):
        for rows in tomllib.loads(path.read_text(encoding="utf-8")).values():
            out |= {r.get("id") for r in rows}
    return out


def lint(root: Path = ROOT) -> list[str]:
    errs: list[str] = []
    ids: set[str] = set()
    for path in sorted((root / "data" / "tactics").glob("*.toml")):
        try:
            doc = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errs.append(f"{path.name}: invalid TOML: {exc}")
            continue
        for kind, rows in doc.items():
            if kind not in SCHEMAS:
                errs.append(f"{path.name}: unknown table {kind}")
                continue
            sch = SCHEMAS[kind]
            for i, r in enumerate(rows):
                w = f"{path.name}:{r.get('id', f'{kind}#{i}')}"
                if miss := sch["required"] - set(r):
                    errs.append(f"{w}: missing {sorted(miss)}")
                if extra := set(r) - sch["required"] - sch["optional"]:
                    errs.append(f"{w}: unknown keys {sorted(extra)}")
                if r.get("id") in ids:
                    errs.append(f"{w}: duplicate id")
                ids.add(r.get("id"))
                if not str(r.get("source_url", "")).startswith("https://"):
                    errs.append(f"{w}: source_url must be https")
                if "stage" in r and r["stage"] not in STAGES:
                    errs.append(f"{w}: stage must be one of {sorted(STAGES)}")
                if "evidence" in r and r["evidence"] not in EVIDENCE:
                    errs.append(f"{w}: evidence must be A, B, C or D")
                if kind == "experience" and r.get("outcome") not in {"win", "loss", "mixed"}:
                    errs.append(f"{w}: outcome must be win, loss or mixed")
                if "date" in r and not isinstance(r["date"], (str, dt.date)):
                    errs.append(f"{w}: date must be a date or string")
                if len(str(r.get("quote", "")).split()) > 45:
                    errs.append(f"{w}: quote longer than 45 words")
    return errs
