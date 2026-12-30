"""Papers by kind of goods and by where the seller sits. Standard library only.

    python3 -m playbook legal FR --goods "argan oil cosmetics" --seller MA
"""

from __future__ import annotations

from . import product
from .search import EU

OWN = ("cod_stock", "marketplace_local", "marketplace_stock", "private_label")     # models that sell a lot the owner holds or makes; the others sell somebody else's goods


def classes(text: str) -> list[str]:
    """Kinds of goods the words point to."""
    low = text.replace("_", " ")
    return sorted({c for c, words in product.config()["hints"].items() if product.words_hit(words, low)} | {c for c in product.CLASSES if product.words_hit([c.replace("_", " ")], low)})


def cite(facts: list[str]) -> str:
    return " ".join(f"[F:{f}]" for f in facts)


def papers(text: str, market: str) -> list[str]:
    """What the law of one market asks for these goods before one unit is listed."""
    flags = classes(text)
    docs, unknown = product.documents_needed(flags, market, True)
    out = [f"Before one unit is sold or listed in {market} ({d['class'].replace('_', ' ')}): {d['document']}. By: {d['who']} {cite(d['facts'])}".rstrip() for d in docs if d["class"] != "any"]
    out += [f"{market}: the goods look like {u.replace('_', ' ')} and this repo has no rule for that there. That is missing work, not permission: ask the authority before selling" for u in unknown]
    if not flags:
        out.append(f"{market}: the words \"{text.strip()}\" match none of the kinds with papers of their own here ({', '.join(sorted(product.CLASSES)).replace('_', ' ')}). If one fits, name it")
    return out


def outside(home: str, companies: set[str] = frozenset()) -> bool:
    """True when the seller has no seat in the EU, by residence or by company."""
    return not ({home} | set(companies)) & EU


NO_FISCAL_REP_FR = {"TN"}      # treated like an EU firm in France, by the note of fr.vat.fiscal_rep.non_eu. The page names 24 countries, the note one: read it for the others


def _fiscal_rep(market: str, home: str) -> str:
    fact = "[F:fr.vat.fiscal_rep.non_eu]"
    if home in NO_FISCAL_REP_FR:
        return f"; no fiscal representative for a firm in {home} there {fact}" if market == "FR" else f"; ask there about a fiscal representative, which France does not want from a firm in {home} {fact}"
    return f", in France and other states with a fiscal representative {fact}" + ("" if home in ("MA", "EG", "TR") else " unless your country is one of the 24 on the page behind that fact")


def from_abroad(market: str, home: str, companies: set[str] = frozenset()) -> list[str]:
    """Fixed lines for a seller with no seat in the market's customs union: importer, responsible person, VAT."""
    if market in EU and outside(home, companies):
        return [f"{market}, seller outside the EU: name a responsible person with an EU address on the product page and the pack [F:eu.gpsr.responsible_person] [F:eu.gpsr.listing_info]: a paid service, or the importer",
                f"{market}, seller outside the EU: somebody is the importer. For stock: an EORI number and a customs declarant with a seat in the EU [F:eu.eori.non_eu_where] [F:eu.import.declarant_in_eu]; goods under a CE rule: the importer holds the declaration of conformity [F:eu.ce.importer_docs]",
                f"{market}, seller outside the EU: VAT from the first order; the 10,000 EUR limit is only for sellers based in one EU state [F:eu.vat.oss_threshold_eu_only]. Parcels up to 150 EUR sent to the buyer: VAT at checkout through IOSS [F:eu.vat.ioss_limit], through an intermediary based in the EU, 20 to 300 EUR a month [F:eu.vat.ioss_intermediary] [F:eu.vat.ioss_intermediary.price_month]; no trade preference counts there [F:eu.customs.ioss_no_preference]. "
                f"Stock kept in {market}: a VAT number there before the first unit arrives{_fiscal_rep(market, home)}. Import VAT is due at the border"]
    if market == "GB" and "GB" not in {home} | set(companies):
        return ["GB, seller abroad: VAT from the first sale, no limit [F:uk.vat.overseas_seller]; parcels up to 135 GBP: VAT at checkout [F:uk.vat.135_rule]; stock kept there: VAT number, EORI and an importer first [K]"]
    return []
