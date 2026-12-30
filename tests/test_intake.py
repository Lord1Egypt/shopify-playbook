"""What `choose` says to four real kinds of owner, and the numbers that the docs repeat from it."""
import contextlib
import io
import re
import tomllib
import unittest

from playbook import ROOT, __main__ as cli, choose, facts, scenario, search


def pick(home, capital, may_lose=None, simulate=False, **k):
    return choose.choose({"residence": home, "capital_usd": capital, "total_loss_limit_usd": capital if may_lose is None else may_lose, **k}, simulate=simulate, top=50)


def said(*argv) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main(list(argv))
    return out.getvalue()


def toml(rel):
    return tomllib.loads((ROOT / rel).read_text(encoding="utf-8"))


class Money(unittest.TestCase):
    def test_more_money_never_moves_the_owner_to_a_foreign_company(self):
        for home in ("NL", "DE", "GB"):
            for capital in (24_999, 25_000, 25_500, 26_298):
                got = pick(home, capital, markets=[home], has_company_in=[home])["options"]
                self.assertEqual({o["route"] for o in got if o["model"] != "digital"}, {"other-supported-country-sole-trader"}, (home, capital))

    def test_the_stop_never_falls_when_the_money_grows(self):
        stops = [max(o["stop_this_bet_after_losing_usd"] for o in pick("NL", c, markets=["NL"])["options"]) for c in (4_000, 6_250, 10_000, 24_999, 25_000, 26_000, 40_000)]
        self.assertEqual(stops, sorted(stops))
        self.assertEqual(stops[3], stops[4])
        self.assertIn("one of 4 bets", pick("NL", 25_000, markets=["NL"])["options"][0]["bet"])
        self.assertIn("waits for a winner", pick("NL", 24_999, markets=["NL"])["options"][0]["bet"])

    def test_two_sums_are_always_asked(self):
        with self.assertRaisesRegex(ValueError, "two numbers"):
            choose.choose({"residence": "NL", "capital_usd": 3000}, simulate=False)
        self.assertLess(toml("data/intake.example.toml")["total_loss_limit_usd"], toml("data/intake.example.toml")["capital_usd"])
        self.assertEqual(pick("NL", 3000)["total_stop_usd"], 1050)
        self.assertEqual(pick("NL", 3000, 500)["total_stop_usd"], 500)

    def test_the_first_money_holds_the_monthly_bills(self):
        o = next(o for o in pick("NL", 25_000, markets=["NL"])["options"] if o["model"] == "dealer_dropship")
        f = o["first_test"]     # 10 tests at 64.06, each 34.06 of ads at 0.6 x 6.81 a day = 8.3 days: 84 days, 3 bills of 135
        self.assertEqual((f["products_affordable_now"], f["months_of_bills"], o["release_first_usd"]), (10, 3, 1046))
        self.assertIn(f"{o['profit_p50_1y']:.0f}", o["release_rule"])
        for capital in (400, 1000, 3000):
            for o in pick("EG", capital)["options"]:
                self.assertLessEqual(o["release_first_usd"], o["stop_this_bet_after_losing_usd"])

    def test_google_tests_are_planned_in_clicks(self):
        base = choose.first_test(scenario.build("NL", "dealer_dropship"), 1e9)
        self.assertAlmostEqual(base["ads_per_product_usd"], 5 * base["breakeven_cpa"], delta=0.05)       # 150 clicks would be 63: the stop at 5 break-evens comes first
        good = scenario.build("NL", "dealer_dropship", {"market.google_click_usd": 1.05, "model.base_price": 125 / 0.98, "model.goods_share": 0.29})
        self.assertAlmostEqual(choose.first_test(good, 1e9)["ads_per_product_usd"], 150 * 1.05, places=2)
        meta = scenario.build("NL", "dealer_dropship", {"channel": "meta"})
        self.assertAlmostEqual(choose.first_test(meta, 1e9)["ads_per_product_usd"], 3 * meta.unit.contribution, places=2)

    def test_under_the_vat_limit_the_vat_on_costs_stays(self):
        """Romania, own stock: 13.45 with every cost before VAT, 12.08 with 21% on courier, cash fee and way back."""
        o = scenario.build("RO", "cod_stock", {"market.vat": 0.0, "common.cost_vat": 0.21})
        self.assertAlmostEqual(o.unit.contribution, 12.08, places=2)
        self.assertAlmostEqual(o.order.delivery, 27.83 * 0.1993 * 1.21, places=2)
        r = pick("RO", 3000, simulate=True, markets=["RO"], vat_registered=False)
        cash = next(x for x in r["options"] if x["model"] == "cod_dropship")
        self.assertEqual(cash["first_test"]["breakeven_cpa"], 6.27)
        parcel, plain = (scenario.build("DE", "china_dropship", {"market.vat": 0.0, "common.cost_vat": x}) for x in (0.19, 0.0))
        self.assertAlmostEqual(parcel.unit_landed, 1.19 * plain.unit_landed, places=6)
        self.assertEqual(scenario.build("AT", "dealer_dropship", {"common.cost_vat": 0.2}).order.delivery, scenario.build("AT", "dealer_dropship").order.delivery)     # Austrian Post is free of VAT


class Channel(unittest.TestCase):
    def test_both_names_of_the_ad_channel_work_and_a_wrong_one_is_refused(self):
        cost = lambda **k: scenario.build("NL", "dealer_dropship", {a.replace("_", "."): b for a, b in k.items()}).median_cpa      # noqa: E731
        self.assertAlmostEqual(cost(channel="meta"), 24.08, places=2)
        self.assertEqual(cost(model_channel="meta"), cost(channel="meta"))
        for bad in ("nonsense", "common"):
            with self.assertRaisesRegex(KeyError, "no such channel"):
                cost(channel=bad)
        self.assertEqual(cli.pairs([["model.channel=meta"]]), {"channel": "meta"})        # the simulation reads the short name
        with self.assertRaisesRegex(SystemExit, "no such channel"):
            cli.main(["unit", "NL", "dealer_dropship", "--set", "model.channel=nonsense"])

    def test_an_owner_is_told_of_the_cheaper_channel(self):
        r = pick("RO", 3000, markets=["RO"])
        self.assertTrue(any("cod_stock in RO" in n and "on Google Shopping 17.06 (26%)" in n for n in r["notes"]))
        r = pick("RO", 3000, simulate=True, markets=["RO"], vat_registered=False, overrides={"cod_dropship": {"channel": "google_shopping"}})
        self.assertEqual(next(o for o in r["options"] if o["model"] == "cod_dropship")["ad_channel"], "google_shopping")


class Reach(unittest.TestCase):
    def test_cash_markets_are_open_to_their_residents(self):
        """What a resident cannot reach is said, and it is never cash on delivery or a local marketplace."""
        feas = {(m, md) for m, md, _ in choose.feasibility()}
        for home in scenario.tables()["markets"]:
            lost = [k.split(":")[0] for k in pick(home, 100_000, markets=[home])["blocked"] if "no route card" in k]
            self.assertFalse(set(lost) - {"china_dropship", "digital"}, home)
        r = pick("RO", 3000, markets=["RO"])
        self.assertTrue(any(k.startswith("cod_stock") and "RO" in v for k, v in r["blocked"].items()))
        self.assertIn(("BR", "china_dropship"), feas)
        self.assertIn("BR", next(v for k, v in pick("BR", 3000)["blocked"].items() if k.startswith("china_dropship: simulated")))

    def test_what_was_left_out_is_named(self):
        r = pick("NL", 3000, exclude_models=["digital"])
        self.assertIn("digital", r["blocked"]["exclude_models"])
        self.assertIn("not open to a resident of NL", r["blocked"]["other-local-cash"])

    def test_the_owners_own_country_comes_first(self):
        r = pick("DZ", 1500)
        self.assertIn("F:dz.ads.card_refused", r["gate"])
        self.assertTrue(r["answer"].startswith("not yet"))
        o = next(o for o in r["options"] if o["market"] == "AE")
        self.assertIn("cards are refused", o["before_the_first_order"][0])
        self.assertFalse(any("From abroad" in x for x in o["before_the_first_order"]))
        self.assertTrue(any("F:ae.vat.nonresident" in x for x in o["before_the_first_order"]))
        self.assertIn(": no [F:shopify.payments.dz.supported]", o["seller_access"]["shopify"])
        self.assertEqual(o["legal_list"][0], "legal AE")
        self.assertTrue(any("DZ" in x for x in o["legal_list"]))
        self.assertAlmostEqual(o["first_test"]["median_new_store_cpa"], 26.49 * 1.14, delta=0.02)        # the middle of the 8 to 20% a reseller adds
        self.assertAlmostEqual(choose.ad_markup("DZ"), 0.14)
        self.assertEqual(choose.ad_markup("NL"), 0)
        self.assertNotIn("gate", pick("NL", 5000))
        self.assertIn("central bank", pick("DZ", 6000, markets=["DE"])["blocked"]["other-us-llc"])

    def test_no_ad_money_still_opens_the_free_places(self):
        r = pick("EG", 0, ad_money=False)
        shop = r["listing_tests"][0]
        self.assertEqual((shop["route"], shop["platforms"]), ("eg-digital-mor", ["gumroad"]))
        self.assertEqual(shop["first_test"]["left_per_order_before_your_time_usd"], 23.86)         # 29 - 10% - 6% refunds - 0.50
        self.assertFalse(any("GPSR" in x or "China" in x for x in shop["before_the_first_order"]))
        self.assertTrue(any(k.startswith("marketplace_local without ads: the first lot") for k in r["blocked"]))
        self.assertIn("marketplace_local", {x["model"] for x in pick("EG", 1500, ad_money=False)["listing_tests"]})
        self.assertFalse(any("find zero" in n for n in r["notes"]))
        free = {c["id"] for c in toml("data/channels.toml")["channel"] if c["min_test_usd"] == 0}
        self.assertEqual(set(re.findall(r"channel\.\w+", next(n for n in r["notes"] if n.startswith("No capital")))), free)

    def test_the_vat_note_is_only_for_who_it_concerns(self):
        noted = lambda r: any(n.startswith("VAT was taken out") for n in r["notes"])      # noqa: E731
        self.assertTrue(noted(pick("NL", 5000, markets=["NL"])))
        self.assertFalse(noted(pick("DZ", 1500)))
        self.assertFalse(noted(pick("EG", 0, ad_money=False)))


class Docs(unittest.TestCase):
    """Numbers in prose that no study writes: compared with what the code says today."""

    def test_dealer_prices(self):
        floor = lambda m, **k: choose.price_floor(m, "dealer_dropship", 0.5, override=k or None, top=600)        # noqa: E731
        for c in toml("data/countries.toml")["country"]:
            if c["first_test"]["model"] == "dealer_dropship":
                got = re.search(r"from an order of (\d+) USD at a click of 0\.42 USD, from (\d+) at 1\.05", c["first_test"]["why"])
                self.assertEqual([int(x) for x in got.groups()], [floor(c["id"]), floor(c["id"], **{"market.google_click_usd": 1.05})], c["id"])
        text = (ROOT / "docs" / "00-essence.md").read_text(encoding="utf-8")
        self.assertIn(f"works from an order of {floor('NL')} at a click of 0.42, from {floor('NL', **{'market.google_click_usd': 1.05})} at a click of 1.05", text)
        share = lambda price, **k: [round(r["max_goods_usd"] / (r["price_usd"] / 1.21) * 100) for r in choose.product_bar("NL", "dealer_dropship", override={"model.base_price": price / 0.98, **k})["by_price"]][0]       # noqa: E731
        dear = {"market.google_click_usd": 1.05}
        self.assertIn(f"At an order of 125 goods may cost {share(125)}% of the price before tax at the first click price, {share(125, **dear)}% at the second; at 167, {share(167)}% and {share(167, **dear)}%", text)

    def test_floor_looks_far_enough_for_dealer_goods(self):
        out = said("floor", "NL", "dealer_dropship", "--set", "market.google_click_usd=1.05")
        self.assertIn('"0.50": 229', out)
        self.assertIn("up to 600 USD", out)
        self.assertIn("up to 150 USD", said("floor", "TR", "marketplace_local"))

    def test_etsy_opens_at_one_sum(self):
        r = pick("EG", 119, ad_money=False)
        self.assertIn("opens at 120 USD", r["blocked"]["eg-etsy-payoneer"])
        self.assertIn("eg-etsy-payoneer", {x["route"] for x in pick("EG", 120, ad_money=False)["listing_tests"]})
        text = (ROOT / "docs" / "capital.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"Etsy (?:when|from the first|opens at) (\d+)", text)), {"120"})

    def test_tax_comes_before_the_first_foreign_client(self):
        plan = (ROOT / "docs" / "capital.md").read_text(encoding="utf-8").split("## Plan 0")[1].split("\n## ")[0]
        self.assertLess(plan.index("[F:eg.vat.export_register]"), plan.index("Upwork 0 to 15%"))

    def test_cash_test_opens_where_the_docs_say(self):
        opens = lambda home, usd: any(o["model"] == "cod_dropship" for o in pick(home, usd, markets=[home])["options"])        # noqa: E731
        self.assertEqual([opens("EG", x) for x in (300, 400)], [False, True])
        self.assertEqual([opens("IN", x) for x in (400, 500)], [False, True])

    def test_readme_counts(self):
        cards, lists = len(toml("data/countries.toml")["country"]), len(set(toml("data/legal.toml")["legal"]) - {"EU"})
        shops = len(toml("data/platforms.toml")["platform"]) - 1
        self.assertIn(f"Shopify and {shops} other platforms, {cards} countries ({lists} with a legal checklist)", (ROOT / "README.md").read_text(encoding="utf-8"))


class Rates(unittest.TestCase):
    def test_reference_facts_beat_the_rounded_table(self):
        self.assertEqual(facts.usd_per("EUR"), 1.0662)
        self.assertEqual(facts.usd_per("GBP"), 1.2782)
        self.assertAlmostEqual(facts.usd_per("RON"), 1.0662 / 5.3496)
        self.assertAlmostEqual(facts.usd_per("EGP"), 1 / 53.96)
        self.assertIsNone(facts.usd_per("XXX"))
        self.assertGreater(facts.usd_per("KZT"), 0)         # only in data/fx.csv

    def test_street_price_of_the_dollar(self):
        out = said("fx", "205100", "DZD")
        self.assertIn("1500 USD", out)
        self.assertIn("807.5 USD", out)         # 205,100 / 254
        self.assertNotIn("parallel", said("fx", "1", "EUR"))


class Suppliers(unittest.TestCase):
    def test_cards_without_a_price_stand_apart(self):
        head, tail = said("suppliers", "--into", "NL", "--max-share", "0.65").split("No price published")
        self.assertIn("sup.dropshippers-pl", head)
        self.assertNotIn("sup.alibaba", head)
        self.assertIn("sup.alibaba", tail)
        self.assertIn("dealer worden", tail)
        self.assertIn("supplier.dealer_application.nl", tail)
        self.assertIn("supplier.dealer_application.en", search.dealer_recipe("SE"))


if __name__ == "__main__":
    unittest.main()
