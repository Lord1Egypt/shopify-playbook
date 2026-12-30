"""Schemas and lint for the record files that are not numeric facts: tactics, seller experiences, failures."""

from __future__ import annotations

import datetime as dt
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
