"""Papers by kind of goods and by where the seller sits: `legal <country> --goods`, and the same check inside `choose`."""
import contextlib
import io
import tomllib
import unittest

from playbook import ROOT, __main__ as cli, choose, facts, goods, product, scenario


def toml(rel):
    return tomllib.loads((ROOT / rel).read_text(encoding="utf-8"))


def said(*argv) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main(list(argv))
    return out.getvalue()


class Papers(unittest.TestCase):
    def test_every_eu_market_gets_every_eu_document(self):
        """Hungary, Denmark and Bulgaria came later than the rules and had none of them."""
        eu = [d for d in product.config()["document"] if d["markets"] == ["EU"]]
        self.assertGreaterEqual(len(eu), 9)
        for m in choose.EU:
            self.assertIn(m, goods.EU)
            for d in eu:
                got = {x["id"] for x in product.documents_needed([d["class"]], m, True)[0]}
                self.assertIn(d["id"], got, (m, d["class"]))
        self.assertEqual({d["id"] for d in product.documents_needed(["cosmetics", "toys"], "HU", True)[0]}, {"doc.any.eu", "doc.cosmetics.eu", "doc.toys.eu"})
        for d in product.config()["document"]:
            self.assertFalse("EU" in d["markets"] and len(d["markets"]) > 1, d["id"])

    def test_a_plush_toy_for_hungary_is_blocked_without_papers(self):
        r = product.score({"id": "x", "name": "plush toy", "market": "HU", "model": "cod_stock", "price_usd": 39, "goods_usd": 6, "flags": ["toys"], "documents": [], "trademark_search": "clear", "image_search": "clear"})
        self.assertEqual(r["verdict"], "blocked")
        self.assertTrue(any("doc.toys.eu" in b["why"] for b in r["blockers"]))

    def test_a_rule_in_a_country_list_is_known_to_the_goods_check(self):
        lists = toml("data/legal.toml")["legal"]
        n = 0
        for country, rows in lists.items():
            for r in rows:
                self.assertFalse(set(r.get("goods", [])) - product.CLASSES, (country, r["duty"][:40]))
                for c in r.get("goods", []):
                    docs, unknown = product.documents_needed([c], country, True)
                    self.assertTrue(any(d["class"] == c for d in docs), (country, c))
                    self.assertNotIn(c, unknown, (country, c))
                    n += 1
                if r["duty"].startswith(("Cosmetics:", "Toys", "Electrical", "Product gates", "Goods with a gate", "Other product gates")):
                    self.assertTrue(r.get("goods"), (country, r["duty"][:60]))
        self.assertGreater(n, 100)
        self.assertIn("ma.cosmetics.declaration", " ".join(goods.papers("argan oil", "MA")))
        self.assertIn("bd.cosmetics.licence", " ".join(goods.papers("face cream", "BD")))

    def test_words(self):
        for text, want in (("argan oil cosmetics, made locally in Morocco", ["cosmetics"]), ("cotton t-shirts", ["textiles"]), ("vitamin gummies", ["supplement"]), ("kids mug", ["food_contact", "toys"]),
                           ("a dresser and a bracelet, hand painted, handled", []), ("LED lamp with fan", ["electrics"]), ("food contact goods", ["food", "food_contact"])):
            self.assertEqual(goods.classes(text), want, text)

    def test_wooden_kitchen_goods_in_any_word(self):
        """Only "kitchenware" was read as food contact, and the timber rule never showed for goods."""
        for text in ("olive wood kitchenware", "wooden cutting board", "olive wood board", "olive wood salad bowl", "wooden spoons", "Schneidebrett Olivenholz", "planche à découper en bois d'olivier", "لوح تقطيع خشب زيتون", "معالق خشب للمطبخ"):
            self.assertEqual(goods.classes(text), ["food_contact", "wood"], text)
            for m in ("DE", "FR"):
                got = " ".join(goods.papers(text, m))
                for w in ("deforestation", "[K]", "eu.foodcontact.china_declaration", "national rules"):
                    self.assertIn(w, got, (text, m))
        self.assertIn("deforestation", " ".join(goods.papers("wooden frame", "HU")))
        for text in ("plated earrings", "ironing board", "skateboard", "keyboard"):
            self.assertEqual(goods.classes(text), [], text)
        for m in choose.EU:       # the general list of every EU country names it, DE and PL included, which carry the EU duties in their own words
            self.assertIn("deforestation", said("legal", m), m)

    def test_a_tunisian_firm_is_not_sent_to_a_fiscal_representative(self):
        """The repo's own fact says that France treats Tunisia like an EU state there."""
        tn, ma = (" ".join(goods.from_abroad("FR", h)) for h in ("TN", "MA"))
        self.assertIn("no fiscal representative for a firm in TN", tn)
        self.assertIn("with a fiscal representative", ma)
        note = facts.load().facts["fr.vat.fiscal_rep.non_eu"]["notes"]
        self.assertTrue(goods.NO_FISCAL_REP_FR == {"TN"} and "Tunisia among them" in note)
        with self.assertRaises(SystemExit):
            cli.main(["legal", "FR", "--goods", "power bank", "--seller", "germany"])

    def test_seller_lines(self):
        for home, company, n in (("MA", (), 3), ("US", (), 3), ("HU", (), 0), ("MA", ("FR",), 0), ("SK", (), 0)):
            self.assertEqual(len(goods.from_abroad("FR", home, set(company))), n, home)
        self.assertEqual(goods.from_abroad("MA", "FR"), [])
        self.assertEqual((len(goods.from_abroad("GB", "MA")), goods.from_abroad("GB", "GB")), (1, []))
        known = facts.load().facts
        for m in ("FR", "GB"):
            for f in facts.CITE_RE.findall(" ".join(goods.from_abroad(m, "MA"))):
                self.assertIn(f, known)

    def test_command(self):
        out = said("legal", "fr", "--goods", "argan oil cosmetics", "--seller", "MA")
        for w in ("eu.cosmetics.cpnp", "responsible person", "importer", "IOSS", "VAT from the first order", "10,000 EUR limit is only for sellers based in one EU state"):
            self.assertIn(w, out)
        self.assertNotIn("IOSS", said("legal", "FR", "--goods", "argan oil cosmetics", "--seller", "HU"))
        self.assertIn("No --seller given", said("legal", "DE", "--goods", "toy"))
        self.assertNotIn("No --seller given", said("legal", "MA", "--goods", "toy"))
        self.assertIn("--goods", said("legal", "DE"))
        self.assertIn("DE, FR", said("legal"))       # a list, not an error
        with self.assertRaises(SystemExit):
            cli.main(["legal", "XX"])

    def test_no_row_promises_the_eu_limit_to_everyone(self):
        """The 10,000 EUR limit is for sellers based in the EU. A row that names it says so, and names IOSS for the others."""
        rows = [(c, r) for c, x in toml("data/legal.toml")["legal"].items() for r in x if "10,000 EUR" in r["duty"] and "OSS" in r["duty"]]
        self.assertGreaterEqual(len(rows), 14)
        for c, r in rows:
            self.assertIn("based in the EU", r["duty"], c)
            self.assertIn("IOSS", r["duty"], c)
            self.assertIn("eu.vat.ioss_limit", r["facts"], c)
        self.assertLessEqual(set(choose.EU) - {"PL"}, {c for c, _ in rows})


if __name__ == "__main__":
    unittest.main()
