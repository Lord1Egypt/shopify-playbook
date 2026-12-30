import datetime as dt
import re
import tempfile
import tomllib
import unittest
from pathlib import Path

from playbook import ROOT, facts, params, product

EXAMPLE = ROOT / "data" / "product.example.toml"


def toml(name):
    return tomllib.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def good():
    return {"id": "x", **toml("product.example.toml")["product"]["fake-travel-mat"]}


class Tables(unittest.TestCase):
    def test_every_reference_exists(self):
        known = facts.load().facts
        cfg, sources = toml("product_score.toml"), toml("sources.toml")["source"]
        for r in cfg["document"] + sources:
            self.assertFalse(set(r["facts"]) - set(known), r["id"])
        ids = [s["id"] for s in sources]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse({s for e in cfg["evidence"] for s in e["sources"]} - set(ids))
        for s in sources:
            self.assertEqual(set(s), {"id", "name", "url", "what", "access", "automated", "auth", "cost", "limits", "terms_note", "how_to_use",
                                      "decision_it_feeds", "markets", "status", "facts"}, s["id"])
            self.assertIn(s["access"], {"official API", "public dataset", "public page", "paid tool"})
            self.assertIn(s["automated"], {"yes", "no", "with approval"})
            self.assertIn(s["status"], {"verified", "partly verified", "unverified"})
            self.assertTrue(s["facts"] or s["status"] == "unverified", s["id"])

    def test_rules_and_weights_declare_themselves(self):
        cfg, reg = toml("product_score.toml"), facts.load()
        for where, p in params.walk(cfg["rules"]):
            self.assertEqual(params.check_param(p, where, reg), [])
        self.assertEqual(sum(w["weight"] for w in cfg["weight"]), 100)
        self.assertTrue(all(w["src"] == "H" and w["reason"] for w in cfg["weight"]))

    def test_doc_names_real_documents_and_templates(self):
        text = (ROOT / "docs" / "product.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(text.splitlines()), 150)
        templates = {t["id"] for t in tomllib.loads((ROOT / "templates" / "index.toml").read_text(encoding="utf-8"))["template"]}
        for t in re.findall(r"`(supplier\.[a-z_]+(?:\.[a-z-]+)?)`", text):
            self.assertIn(t, templates)
        sources = {s["id"] for s in toml("sources.toml")["source"]}
        self.assertFalse(set(re.findall(r"src\.[a-z0-9-]+", text)) - sources)


class Money(unittest.TestCase):
    def test_hand_worked_breakeven(self):
        # US parcel: 39 - (8 goods + 7 parcel + 2 duty + 2.77 entry) - (1.131 + 0.30 card) - 3.12 refunds - 0.007 x (39 + 15) disputes - 1 support = 13.30
        e, blockers, stops = product.money({"market": "US", "model": "china_dropship", "price_usd": 39, "goods_usd": 8, "shipping_usd": 7})
        self.assertEqual(e["breakeven_cpa_usd"], 13.3)
        self.assertEqual(e["test"], {"ads_usd": 40, "samples_and_creative_usd": 60, "stock_usd": 0, "maximum_loss_usd": 100})
        self.assertEqual((len(blockers), len(stops)), (0, 1))       # 13.3 is far under a CPA near 38: rejected, not illegal

    def test_price_needed_is_the_threshold(self):
        p = {"market": "US", "model": "china_dropship", "price_usd": 39, "goods_usd": 8}
        need = product.price_needed(p)
        c = product.case(p, need)
        self.assertAlmostEqual(c.unit.contribution / c.median_cpa, 0.8, places=4)
        self.assertTrue(product.money({**p, "price_high_usd": need - 5})[1])        # nobody pays that much here: blocked
        self.assertFalse(product.money({**p, "price_high_usd": need + 5})[1])

    def test_loss_on_every_order_is_a_blocker(self):
        self.assertTrue(product.money({"market": "US", "model": "china_dropship", "price_usd": 20, "goods_usd": 12})[1])

    def test_measured_cpa_replaces_the_model(self):
        p = {"market": "US", "model": "china_dropship", "price_usd": 39, "goods_usd": 8, "measured_cpa_usd": 10}
        e, blockers, stops = product.money(p)
        self.assertEqual((e["breakeven_ratio"], blockers, stops), (1.33, [], []))

    def test_goods_share_models_use_the_given_goods_cost(self):
        self.assertAlmostEqual(product.case({"market": "EG", "model": "cod_stock", "price_usd": 25, "goods_usd": 6}).order.goods, 6)

    def test_test_stock_counts_as_loss(self):
        e = product.score(good())["economics"]
        self.assertEqual(e["test"]["stock_usd"], 30 * 14)
        self.assertEqual(e["test"]["maximum_loss_usd"], sum(v for k, v in e["test"].items() if k != "maximum_loss_usd"))


class Ranking(unittest.TestCase):
    def test_hand_worked_range(self):
        # margin 1.4 is halfway from 0.8 to 2.0: 17.5; nobody copies it: 15; complaint 7.5 of 15: 7.5; ads 30 of 60 days: 5. Known 75, unknown 25
        r = product.ranking({"breakeven_ratio": 1.4, "same_image_sellers": 0, "fixable_complaint_pct": 7.5, "longest_ad_days": 30})
        self.assertEqual((r["score"], r["known_weight"]), ([45, 70], 0.75))

    def test_no_score_from_too_little(self):
        self.assertIsNone(product.ranking({"breakeven_ratio": 1.9, "searches_month": 5000})["score"])


class Verdicts(unittest.TestCase):
    def test_examples(self):
        r = product.main_product(EXAMPLE, log=Path("/nonexistent"))["ranked"]
        self.assertEqual([(x["id"], x["verdict"]) for x in r], [("fake-travel-mat", "bounded paid test"), ("fake-star-night-light", "blocked")])
        why = " ".join(b["why"] for b in r[1]["blockers"])
        for part in ("doc.toys.us", "doc.electrics.us", "doc.battery.all", "design or picture conflict", "no margin"):
            self.assertIn(part, why)

    def test_missing_key_field_gives_no_verdict(self):
        for f in ("price_high_usd", "trademark_search", "flags", "live_sellers", "goods_usd"):
            p = good()
            del p[f]
            r = product.score(p)
            self.assertEqual(r["verdict"], "not enough data", f)
            self.assertIn(f, [m["field"] for m in r["missing"] if m["needed_for_verdict"]])
        self.assertEqual(product.score({})["verdict"], "not enough data")

    def test_no_supplier_means_order_samples(self):
        p = good()
        del p["supplier"]
        self.assertEqual(product.score(p)["verdict"], "order samples")

    def test_law_comes_before_margin(self):
        p = {**good(), "market": "EG", "model": "marketplace_stock", "flags": ["cosmetics"], "documents": []}
        self.assertEqual(product.score(p)["verdict"], "blocked")
        self.assertEqual(product.score({**good(), "flags": ["replica"]})["verdict"], "blocked")

    def test_local_purchase_does_not_need_import_papers(self):
        ids = lambda importer: {d["id"] for d in product.documents_needed(["toys"], "EG", importer)[0]}
        self.assertEqual(ids(False), set())
        self.assertEqual(ids(True), {"doc.any.eg", "doc.toys.eg"})

    def test_a_class_without_a_rule_is_never_waved_through(self):
        p = {**good(), "flags": ["food_contact"]}       # no UAE rule in the table
        self.assertEqual(product.score(p)["verdict"], "not enough data")
        self.assertEqual(product.score({**p, "rules_checked": ["food_contact"]})["verdict"], "bounded paid test")

    def test_a_waiver_needs_a_written_reason(self):
        p = {**good(), "market": "SA", "price_usd": 99, "price_high_usd": 150}
        self.assertEqual(product.score(p)["verdict"], "blocked")
        self.assertEqual(product.score({**p, "documents_not_needed": {"doc.any.sa": ""}})["verdict"], "blocked")
        r = product.score({**p, "documents_not_needed": {"doc.any.sa": "importer checked the SABER list on 2026-12-30"}})
        self.assertEqual(r["verdict"], "bounded paid test")
        self.assertIn("importer checked", r["notes"][0])

    def test_unknown_flag_is_an_error_and_name_hints_warn(self):
        with self.assertRaises(ValueError):
            product.score({**good(), "flags": ["gadget"]})
        self.assertTrue(any("electrics" in n for n in product.score({**good(), "name": "USB lamp"})["notes"]))

    def test_faded_and_copied(self):
        self.assertEqual(product.score({**good(), "trend_from_peak_pct": -45})["verdict"], "reject")
        copied = {**good(), "same_image_sellers": 12, "price_low_usd": 50}
        self.assertEqual(product.score(copied)["verdict"], "bounded paid test")      # it has a difference
        del copied["difference"]
        self.assertEqual(product.score(copied)["verdict"], "reject")


class Supplier(unittest.TestCase):
    def test_clean_samples_prove_little(self):
        self.assertAlmostEqual(product.defect_upper(0, 3), 1 - 0.05 ** (1 / 3), places=6)       # 63%
        self.assertAlmostEqual(product.defect_upper(1, 2), 0.95 ** 0.5, places=6)               # 1 - q^2 = 0.05
        self.assertEqual(product.defect_upper(2, 2), 1.0)

    def test_verdicts(self):
        s = good()["supplier"]
        v = lambda **k: product.score_supplier({**s, **k}, stock=True, capital_usd=4000)["verdict"]
        self.assertEqual(v(), "small lot, inspected")
        self.assertEqual(v(name_matches_bank=False), "reject")
        self.assertEqual(v(inspection_allowed=False), "reject")
        self.assertEqual(v(deposit_usd=401), "reject")
        self.assertEqual(v(sample_units=0), "sample first")
        self.assertEqual(v(licence_checked=None), "not enough data")
        self.assertEqual(v(neutral_parcel=False), "fix first")
        self.assertEqual(product.score_supplier({**s, "inspection_allowed": False})["verdict"], "fix first")

    def test_old_sample(self):
        s = {**good()["supplier"], "sample_date": dt.date(2026, 10, 1)}
        self.assertTrue(any("older" in t for t in product.score_supplier(s, today=dt.date(2026, 12, 30))["to_do"]))


class Log(unittest.TestCase):
    def test_reject_is_logged_once_and_remembered(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "rejected.toml"
            r = product.main_product(EXAMPLE, log=log)["ranked"]
            self.assertEqual(product.log_rejections(r, log, dt.date(2026, 12, 30)), 1)
            self.assertEqual(product.log_rejections(r, log), 0)
            row = product.rejected(log)[0]
            self.assertEqual((row["market"], row["date"]), ("US", dt.date(2026, 12, 30)))
            again = product.main_product(EXAMPLE, log=log)["ranked"][1]
            self.assertIn("rejected on 2026-12-30", again["notes"][0])


class Shelf(unittest.TestCase):
    """data/candidates.toml: products somebody looked at, with the prices of one day."""

    def test_the_shelf_is_found_shown_and_linted(self):
        import contextlib
        import io
        from playbook import __main__ as cli, records, search
        self.assertEqual(records.lint_candidates(), [])
        passed, refused = ([r for r in search.rows() if r["kind"] == k and r["file"] == "data/candidates.toml"] for k in ("candidate", "rejected"))
        self.assertGreaterEqual((len(passed), len(refused)), (16, 70))
        self.assertIn("eg.cand.tailor-scissors-pair", {r["id"] for r in search.find("scissors", "candidate")})
        self.assertIn("eg.rej.digital-kitchen-scale-10-kg", {r["id"] for r in search.find("kitchen scale", "rejected")})
        self.assertTrue(all(r["market"] == "TR" for r in search.find("TR", "candidate")))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["show", "eg.cand.toilet-tablets-3"])
        self.assertIn("does not pay the ads", out.getvalue())       # cheap goods, but the order is too small for a parcel

    def test_the_lint_catches_a_bad_row(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from playbook import ROOT, records
        text = (ROOT / "data" / "candidates.toml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data").mkdir()
            f = Path(d) / "data" / "candidates.toml"
            for old, new, says in (("wholesale_local = 160.6", "wholesale_local = 260.6", "belongs under"), ('currency = "EGP"', 'currency = "XXX"', "no rate"), ("read = 2026-12-30", 'read = "today"', "TOML date"),
                                   ("sellers_seen = 9\n", "", "missing"), ('price_basis = "guess', 'price_basis = "maybe', "seen or guess")):
                f.write_text(text.replace(old, new, 1), encoding="utf-8")
                self.assertTrue(any(says in e for e in records.lint_candidates(Path(d))), says)
            f.write_text(text, encoding="utf-8")
            self.assertTrue(records.lint_candidates(Path(d), dt.date(2026, 12, 1)))


if __name__ == "__main__":
    unittest.main()
