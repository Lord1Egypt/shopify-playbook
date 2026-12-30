"""Model parameters with provenance.

Every number is an inline table: { v = 16.08, src = "F:meta.cpm.ecom.us.2026", lo = .., hi = .., why = ".." }

src:  "F:<fact id>"  read on a page; the loader checks v == fact value * mul
      "D"            derived from facts; `why` must show the arithmetic
      "K"            general know-how of the author model; plausible, not verified
      "H"            hypothesis; nobody knows until it is measured
lo/hi: plausible range used by Monte Carlo and by the sensitivity study. Required for K and H.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from . import ROOT
from .facts import Registry, load as load_facts

MODEL_DIR = ROOT / "data" / "model"
LABELS = {"D": "derived", "K": "know-how", "H": "hypothesis"}


def is_param(x) -> bool:
    return isinstance(x, dict) and "v" in x and "src" in x


def check_param(p: dict, where: str, reg: Registry) -> list[str]:
    errs = []
    src = p["src"]
    if src.startswith("F:"):
        fid = src[2:]
        if fid not in reg.facts:
            return [f"{where}: unknown fact {fid}"]
        fv = reg.facts[fid]["value"]
        if isinstance(fv, (int, float)) and not isinstance(fv, bool):
            want = fv * p.get("mul", 1)
            if abs(want - p["v"]) > 0.006 * max(abs(want), 1e-9):
                errs.append(f"{where}: v={p['v']} but {fid}={fv} x mul={p.get('mul', 1)} = {want:.4g}")
        elif not p.get("why"):
            errs.append(f"{where}: fact {fid} is text; explain the number in 'why'")
    elif src in LABELS:
        if not p.get("why"):
            errs.append(f"{where}: src {src} needs 'why'")
        if src in "KH" and not ("lo" in p and "hi" in p):
            errs.append(f"{where}: src {src} needs lo and hi")
    else:
        errs.append(f"{where}: bad src {src!r}")
    if "lo" in p and not p["lo"] <= p["v"] <= p["hi"]:
        errs.append(f"{where}: v outside lo..hi")
    return errs


def walk(node, path=""):
    if is_param(node):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f"{path}.{k}" if path else k)


def values(node):
    """Same tree with every param replaced by its central value."""
    if is_param(node):
        return node["v"]
    if isinstance(node, dict):
        return {k: values(v) for k, v in node.items()}
    return node


def load_raw(name: str, directory: Path = MODEL_DIR) -> dict:
    return tomllib.loads((directory / f"{name}.toml").read_text(encoding="utf-8"))


def lint(reg: Registry | None = None, directory: Path = MODEL_DIR) -> list[str]:
    reg = reg or load_facts()
    errs = []
    for path in sorted(directory.glob("*.toml")):
        for where, p in walk(tomllib.loads(path.read_text(encoding="utf-8"))):
            errs += check_param(p, f"{path.name}:{where}", reg)
    return errs


def provenance(directory: Path = MODEL_DIR) -> dict[str, int]:
    out = {"fact": 0, "derived": 0, "know-how": 0, "hypothesis": 0}
    for path in sorted(directory.glob("*.toml")):
        for _, p in walk(tomllib.loads(path.read_text(encoding="utf-8"))):
            out["fact" if p["src"].startswith("F:") else LABELS[p["src"]]] += 1
    return out
