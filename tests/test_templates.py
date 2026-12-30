"""Templates must stay in step with the index, the fact registry and each other."""

import csv
import datetime as dt
import json
import re
import tomllib
import unittest

from playbook import ROOT, facts, records
from playbook.ops import desk

DIR = ROOT / "templates"
INDEX = tomllib.loads((DIR / "index.toml").read_text(encoding="utf-8"))
TEMPLATES = {t["file"]: t for t in INDEX["template"]}
TEXT = {f: (DIR / f).read_text(encoding="utf-8") for f in TEMPLATES if (DIR / f).is_file()}
REGISTRY = facts.load().facts
REQUIRED = {"id", "file", "language", "market", "use", "placeholders", "facts", "check_before_use"}
LANGUAGES = ["en", "ar-EG", "ar-SA", "tr", "de", "fr", "nl", "ro"]
APPROVAL_LABELS = ["إيه", "التكلفة", "ليه", "المخاطرة", "الرجوع", "الصلاحية"]
SIGNED = {"start_ads", "raise_budget", "publish_product", "change_price", "refund"}        # keys whose step a command does, after the signature from the owner's page
# Pressure and absolute claims that must never sit in ready-to-send text.
FORBIDDEN = [
    r"\bhurry\b", r"\blast chance\b", r"\bonly \d+ left\b", r"\bselling fast\b", r"\b100 ?%", r"\bguaranteed\b", r"\brisk[- ]free\b",
    r"آخر قطع", r"آخر فرصة", r"كمية محدودة", r"الحق ", r"مضمون", r"ينتهي العرض", r"\bson fırsat", r"\bson \d+ ürün", r"\bacele\b", r"\bgarantili\b",
    r"\bultim(a șansă|ele bucăți)\b", r"\bgrăbiți", r"\bfără risc", r"\bnumai \d+ bucăți",
    r"\bnur noch \d", r"\bletzte chance\b", r"\bgarantiert\b", r"\bplus que \d", r"\bdernière chance\b", r"\bdépêchez", r"\bgaranti à\b",
]


def body(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def sections(text: str) -> dict[str, str]:
    parts = re.split(r"^## ([a-z0-9_]+)[ ]*$", body(text), flags=re.M)
    return {k: v.strip() for k, v in zip(parts[1::2], parts[2::2])}


def used_placeholders(text: str) -> set[str]:
    return set(re.findall(r"\{\{([a-z0-9_]+)\}\}", body(text)))


def cited(file: str) -> set[str]:
    ids = set(re.findall(r"\[F:([^\]]+)\]", TEXT[file]))
    if file.startswith("ads/briefs/"):
        ids |= set(json.loads(TEXT[file])["facts"])
    return ids


def schema_errors(value, schema, where="$") -> list[str]:
    """The part of JSON Schema that creative_brief.schema.json uses."""
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}
    if not isinstance(value, kinds[schema["type"]]) or (schema["type"] == "integer" and isinstance(value, bool)):
        return [f"{where}: not {schema['type']}"]
    e = []
    if "enum" in schema and value not in schema["enum"]:
        e.append(f"{where}: {value!r} not allowed")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            e.append(f"{where}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            e.append(f"{where}: pattern")
    elif isinstance(value, dict):
        e += [f"{where}: missing {k}" for k in schema.get("required", []) if k not in value]
        for k, v in value.items():
            if k in schema["properties"]:
                e += schema_errors(v, schema["properties"][k], f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                e.append(f"{where}: unknown {k}")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            e.append(f"{where}: too few items")
        for i, v in enumerate(value):
            e += schema_errors(v, schema["items"], f"{where}[{i}]")
    elif isinstance(value, int) and not schema.get("minimum", value) <= value <= schema.get("maximum", value):
        e.append(f"{where}: out of range")
    return e


class Index(unittest.TestCase):
    def test_every_file_is_indexed_once(self):
        on_disk = {str(p.relative_to(DIR)) for p in DIR.rglob("*") if p.is_file()} - {"index.toml"}
        self.assertEqual(on_disk, set(TEMPLATES))
        self.assertEqual(len(TEMPLATES), len(INDEX["template"]), "a file is listed twice")
        self.assertEqual(len({t["id"] for t in INDEX["template"]}), len(INDEX["template"]), "duplicate id")

    def test_entries_are_complete(self):
        for t in INDEX["template"]:
            with self.subTest(t["id"]):
                self.assertFalse(REQUIRED - set(t))
                self.assertFalse(set(t) - REQUIRED - {"mirrors"})
                self.assertTrue(t["market"] and t["check_before_use"])

    def test_placeholders_used_are_declared(self):
        for f, t in TEMPLATES.items():
            with self.subTest(f):
                text = body(TEXT[f])
                self.assertEqual(text.count("{{"), len(re.findall(r"\{\{[a-z0-9_]+\}\}", text)), "malformed placeholder")
                if not f.endswith(".json"):  # JSON closes nested objects with }}
                    self.assertEqual(text.count("{{"), text.count("}}"))
                self.assertEqual(used_placeholders(TEXT[f]), set(t["placeholders"]))

    def test_placeholders_are_explained(self):
        groups = list(INDEX["placeholder"].values())
        names = [n for g in groups for n in g]
        self.assertEqual(len(names), len(set(names)), "explained twice")
        self.assertEqual({p for t in INDEX["template"] for p in t["placeholders"]}, set(names))
        for g in groups:
            for name, meaning in g.items():
                self.assertTrue(meaning.strip(), name)
                for fid in re.findall(r"\b(?:eg|sa|tr|eu|uk)\.[a-z_]+\.[a-z_.]+[a-z]", meaning):
                    self.assertIn(fid, REGISTRY, name)


class Sources(unittest.TestCase):
    def test_facts_exist(self):
        for f, t in TEMPLATES.items():
            with self.subTest(f):
                self.assertFalse(set(t["facts"]) - set(REGISTRY), "unknown fact")
                self.assertEqual(cited(f), set(t["facts"]), "facts in the file and in the index differ")

    def test_mirrored_numbers_match_the_registry(self):
        for f, t in TEMPLATES.items():
            for fid in t.get("mirrors", []):
                with self.subTest(file=f, fact=fid):
                    self.assertIn(fid, t["facts"])
                    self.assertIn(float(REGISTRY[fid]["value"]), facts.numbers_in(body(TEXT[f])))

    def test_policies_hold_no_number_without_a_fact(self):
        for f in (f for f in TEMPLATES if f.startswith("policies/")):
            rules = [REGISTRY[i] for i in TEMPLATES[f]["facts"]]
            values = " ; ".join(str(r["value"]) for r in rules if r["unit"] == "text" or "day" in r["unit"]).replace("seven", "7")
            text = re.sub(r"\{\{.*?\}\}", "", body(TEXT[f]))
            self.assertFalse(facts.numbers_in(text) - facts.numbers_in(values), f)

    def test_the_courier_table_holds_what_the_facts_say(self):
        """rb.cod: every number of a cell stands in a fact the cell cites, and the fact is about that country."""
        text = (ROOT / "docs/runbooks.md").read_text(encoding="utf-8").split("| Country | Parcel |")[1]
        rows = [[c.strip() for c in x.strip("| ").split(" | ")] for x in text.splitlines() if re.match(r"\| [A-Z]{2} \|", x)]
        self.assertGreater(len(rows), 25)
        worked_out = {("LY", 40.0), ("MX", 15.0), ("MX", 30.0), ("BD", 2.0), ("BD", 3.0)}      # 100 minus the delivered share, 48 to 72 hours in days
        for country, *cells in rows:
            self.assertEqual(len(cells), 5, country)
            for cell in cells:
                ids = re.findall(r"\[F:([^\]]+)\]", cell)
                self.assertTrue(ids or cell == "ask", (country, cell))
                said = " ; ".join(f"{REGISTRY[i]['value']} {REGISTRY[i].get('unit')} {REGISTRY[i].get('quote')} {REGISTRY[i].get('notes')}" for i in ids)
                own = facts.numbers_in(re.sub(r"\[F:[^\]]+\]|\b\d kg|(?<=\d),(?=\d{3})", "", cell))
                self.assertFalse(own - facts.numbers_in(said) - {n for c, n in worked_out if c == country}, (country, cell))
                for i in ids:
                    self.assertTrue(country.lower() in i.split(".") or i in ("cod.remittance.cycle.eg", "rto.cost.per.order.in", "markaz.cod.fee"), (country, i))

    def test_tactic_and_experience_ids_exist(self):
        known = records.record_ids()
        for f, text in TEXT.items():
            for rid in re.findall(r"\b(?:tactic|exp|avoid)\.[a-z0-9]+(?:[.-][a-z0-9]+)*", text):
                self.assertIn(rid, known, f)


class Content(unittest.TestCase):
    def test_policies_are_marked_as_drafts(self):
        for f in (f for f in TEMPLATES if f.startswith("policies/")):
            with self.subTest(f):
                self.assertIn("DRAFT, HAVE A LOCAL PROFESSIONAL REVIEW", TEXT[f].split("-->")[0])
                self.assertEqual(list(sections(TEXT[f])), ["terms", "about", "footer"] if "/terms." in f else ["checkout_box", "order_mail", "policy_page"] if "/digital." in f else ["shipping", "returns", "privacy", "contact"])

    def test_a_small_seller_never_claims_that_vat_is_in_the_price(self):
        """The Egyptian policy page said so for everybody, the product page of the same shop left it out."""
        for f in ("eg.ar", "sa.ar", "gb.en"):
            shipping = sections(TEXT[f"policies/{f}.md"])["shipping"]
            self.assertIn("{{tax_line}}", shipping, f)
            self.assertNotRegex(shipping, r"ضريب|VAT", f)

    def test_a_buyer_who_never_answered_is_not_told_that_they_cancelled(self):
        for lang, words in (("en", "as you asked"), ("ar-EG", "زي ما طلبت"), ("ar-SA", "حسب رغبتك"), ("tr", "steğiniz üzerine")):
            got = sections(TEXT[f"whatsapp/{lang}.md"])
            self.assertIn(words, got["cod_cancelled"])
            self.assertNotIn(words, got["cod_no_answer"])

    def test_languages_carry_the_same_messages(self):
        for family, optional in (("whatsapp", set()), ("support", set()), ("flows", set()), ("product_page", {"product_safety"})):
            files = [f"{family}/{lang}.md" for lang in LANGUAGES if f"{family}/{lang}.md" in TEXT]
            base = set(sections(TEXT[f"{family}/en.md"])) - optional
            for f in files:
                self.assertEqual(set(sections(TEXT[f])) - optional, base, f)

    def test_whatsapp_shape(self):
        # Meta rejects a template that starts or ends with a variable; reply buttons are three at most, 20 characters each (know-how).
        for f in (f for f in TEMPLATES if f.startswith("whatsapp/")):
            for key, text in sections(TEXT[f]).items():
                message, _, buttons = text.partition("\nButtons: ")
                with self.subTest(file=f, key=key):
                    self.assertFalse(message.startswith("{{"), "starts with a variable")
                    self.assertFalse(message.rstrip(".،,!؟?) ").endswith("}}"), "ends with a variable")
                    labels = [b.strip() for b in buttons.split("|")] if buttons else []
                    self.assertLessEqual(len(labels), 3)
                    for b in labels:
                        self.assertTrue(0 < len(b) <= 20, b)

    def test_approvals_say_everything_the_owner_needs(self):
        for key, text in sections(TEXT["approvals/ar-EG.md"]).items():
            if key in ("emergency_stop", "done", "failed", "expired"):
                continue
            with self.subTest(key):
                for label in APPROVAL_LABELS:
                    self.assertIn(f"**{label}:**", text)
                self.assertIn("{{approval_id}}", text)
                self.assertIn("{{expires_at}}", text)
                self.assertIn("{{approval_code}}" if key in SIGNED else "رفض {{approval_id}}", text)

    def test_what_a_command_does_is_signed_and_not_said(self):
        """A written "yes" starts nothing where the guard wants a signature, so no such message may ask for one."""
        for lang in ("ar-EG", "ar-SA", "en", "de"):
            for key, text in sections(TEXT[f"approvals/{lang}.md"]).items():
                with self.subTest(lang=lang, key=key):
                    self.assertEqual(text.endswith("\n{{approval_code}}"), key in SIGNED)
                    if key in SIGNED:
                        self.assertNotRegex(text, r'"(approve|reject|Freigabe|Nein|موافقة|رفض) \{\{approval_id')

    def test_romanian_replies(self):
        """The macros of ro.md filled by the desk: months, amounts and the way of the money in Romanian."""
        m = lambda x: {"presentmentMoney": {"amount": x, "currencyCode": "RON"}}       # noqa: E731
        o = {"id": "gid://shopify/Order/5", "name": "#5", "createdAt": "2027-01-04T10:00:00Z", "displayFinancialStatus": "PAID", "cancelledAt": None, "customerLocale": "ro-RO", "currentTotalPriceSet": m("149.90"), "totalRefundedSet": m("20.00"),
             "customer": {"firstName": "Ioana"}, "shippingAddress": {"name": "Ioana Pop", "countryCodeV2": "RO"}, "lineItems": {"nodes": [{"title": "Covor", "quantity": 1}]}, "fulfillments": [],
             "refunds": [{"id": "gid://shopify/Refund/9", "createdAt": "2027-01-06T10:00:00Z", "totalRefundedSet": m("20.00")}]}
        conf = {"dispatch_days": 2, "delivery_days": 3, "refund_days": 14, "agent_name": "Ana", "store_name": "Magazin"}
        lang, f = desk.language(o), desk.facts(o, conf, dt.date(2027, 1, 7))
        self.assertEqual(lang, "ro")
        text, open_, _ = desk.fill("refund_done", o, f, conf, lang, {})
        self.assertEqual(open_, [])
        self.assertIn("Pe 6 ianuarie 2027 v-am returnat 20,00 RON prin metoda de plată folosită la comandă.", text)
        self.assertIn("până pe 16 ianuarie 2027", text)

    def test_no_pressure_or_absolute_claims(self):
        ready = [f for f in TEMPLATES if f.split("/")[0] in ("product_page", "whatsapp", "support", "flows", "policies")]
        for f in ready:
            for pattern in FORBIDDEN:
                self.assertIsNone(re.search(pattern, body(TEXT[f]), re.I), f"{f}: {pattern}")

    def test_flow_steps_resolve(self):
        steps = tomllib.loads(TEXT["flows/flows.toml"])["step"]
        for s in steps:
            with self.subTest(s["id"]):
                self.assertIn(s["consent"], ("marketing", "order"))
                self.assertGreaterEqual(s["delay_hours"], 0)
                if s["message"].startswith("none"):
                    continue
                file, key = s["message"].split("#")
                for lang in (x for x in LANGUAGES if f"flows/{x}.md" in TEXT):
                    self.assertIn(key, sections(TEXT[file.format(lang=lang)]))

    def test_quote_sheet_is_rectangular(self):
        rows = list(csv.reader(TEXT["supplier/quote_comparison.csv"].splitlines()))
        self.assertEqual({len(r) for r in rows}, {8})
        self.assertEqual([r[0] for r in rows[1:]], [str(i) for i in range(1, len(rows))])


class Briefs(unittest.TestCase):
    schema = json.loads(TEXT["ads/creative_brief.schema.json"])
    briefs = {f: json.loads(t) for f, t in TEXT.items() if f.startswith("ads/briefs/")}

    def test_valid_and_six_different_angles(self):
        for f, b in self.briefs.items():
            self.assertEqual(schema_errors(b, self.schema), [], f)
            self.assertEqual(f, f"ads/briefs/{b['id']}.json")
        self.assertEqual(sorted(b["angle"] for b in self.briefs.values()), sorted(self.schema["properties"]["angle"]["enum"]))

    def test_validator_catches_errors(self):
        b = json.loads(json.dumps(next(iter(self.briefs.values()))))
        b["angle"], b["extra"] = "miracle", 1
        del b["claims"]
        self.assertEqual(len(schema_errors(b, self.schema)), 3)

    def test_examples_promise_nothing_unproven(self):
        for f, b in self.briefs.items():
            with self.subTest(f):
                self.assertTrue(b["example"])
                self.assertEqual({c["proof_status"] for c in b["claims"]}, {"to_verify"})
                copy = [b["promise"], b["caption"], b["cta"], b["price_line"], b["hook"]["spoken"], b["hook"]["on_screen"]]
                copy += [s["words"] for s in b["scenes"]] + [c["text"] for c in b["claims"]]
                for text in copy:
                    self.assertIsNone(re.search(r"\d", re.sub(r"\{\{.*?\}\}", "", text)), f"number without a placeholder: {text}")
                    for pattern in FORBIDDEN:
                        self.assertIsNone(re.search(pattern, text, re.I), text)


if __name__ == "__main__":
    unittest.main()
