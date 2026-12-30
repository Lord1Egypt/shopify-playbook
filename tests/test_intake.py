"""What `choose` says to four real kinds of owner, and the numbers that the docs repeat from it."""
import contextlib
import io
import re
import tomllib
import unittest

from playbook import ROOT, __main__ as cli, choose, facts, listings, scenario, search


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
        """Romania, own stock, cash fee held at 1.69: 13.45 with every cost before VAT, 12.08 with 21% on courier, cash fee and way back."""
        o = scenario.build("RO", "cod_stock", {"market.vat": 0.0, "common.cost_vat": 0.21, "market.cod_fee": 1.69})
        self.assertAlmostEqual(o.unit.contribution, 12.08, places=2)
        self.assertAlmostEqual(o.order.delivery, 27.83 * 0.1993 * 1.21, places=2)
        cash = lambda **k: next((x for x in pick("RO", 3000, simulate=True, markets=["RO"], vat_registered=False, overrides={"market.cod_fee": 1.69, **k})["options"] if x["model"] == "cod_dropship"), None)       # noqa: E731
        self.assertEqual(cash(**{"common.ad_markup": 0.0})["first_test"]["breakeven_cpa"], 6.27)
        self.assertIsNone(cash())       # with 21% VAT on the ads, which the owner owes and never gets back, the test closes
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
        self.assertTrue(any("cod_stock in RO" in n and "on Google Shopping 17.06 (28%)" in n for n in r["notes"]))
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
        self.assertEqual((shop["route"], shop["platforms"]), ("eg-digital-mor", ["gumroad", "polar"]))
        t = shop["first_test"]
        self.assertEqual((t["left_before_currency_loss_usd"], t["left_per_order_before_your_time_usd"]), (23.86, 22.91))         # 29 - 10% - 6% refunds - 0.50, then 4% lost in currency
        self.assertEqual(t["same_sale_on_polar_usd"], 23.88)        # (29 - 5% - 1.5% - 6% - 0.50) x 0.96
        self.assertFalse(any("VAT registration" in x or "US company" in x for x in shop["before_the_first_order"]))       # the merchant of record does both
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


class ExemptSeller(unittest.TestCase):
    def test_ads_carry_home_vat_under_the_limit(self):
        """Reverse charge: 14.46 a cash order in Hungary becomes 14.46 x 1.27 = 18.36 when the VAT on ads never comes back."""
        cpa = lambda **k: next(o for o in pick("HU", 5000, 1500, markets=["HU"], **k)["options"] if o["model"] == "cod_stock")["first_test"]["median_new_store_cpa"]      # noqa: E731
        self.assertAlmostEqual(cpa(), 14.46, places=2)
        self.assertAlmostEqual(cpa(vat_registered=True), 14.46, places=2)
        self.assertAlmostEqual(cpa(vat_registered=False), 14.46 * 1.27, delta=0.01)
        note = next(n for n in pick("HU", 5000, 1500, markets=["HU"], vat_registered=False)["notes"] if n.startswith("vat_registered = false"))
        self.assertIn("carry 27% on top", note)
        self.assertIn("reverse charge", note)
        eg = pick("EG", 3000, markets=["EG"], vat_registered=False)
        self.assertFalse(any("reverse charge" in n for n in eg["notes"]))
        self.assertAlmostEqual(cpa(vat_registered=False, overrides={"common.ad_markup": 0.0}), 14.46, places=2)      # the owner's own number wins


class OwnGoods(unittest.TestCase):
    MAKER = {"markets": ["FR", "DE"], "has_company_in": ["MA"]}

    def test_goods_not_held_yet_bring_their_papers(self):
        for field in ("goods_note", "goods_plan"):
            r = pick("MA", 8000, 3000, **self.MAKER, **{field: "argan oil cosmetics, made locally in Morocco"})
            text = " ".join(r["own_goods"]["papers"])
            for f in ("eu.cosmetics.cpnp", "eu.cosmetics.responsible_person", "ma.cosmetics.declaration", "eu.vat.ioss_limit"):
                self.assertIn(f, text)
            self.assertIn("none", r["own_goods"]["options_that_sell_them"])
            self.assertTrue(r["answer"].startswith("no option below sells the owner's own goods"))
            self.assertTrue(any(k.startswith("private_label") or k.startswith("marketplace_stock") for k in r["own_goods"]["why_not"]))
        self.assertNotIn("own_goods", pick("MA", 8000, 3000, **self.MAKER))
        r = pick("HU", 5000, 1500, markets=["HU"], goods_plan="wool blankets")
        self.assertIn("cod_stock", r["own_goods"]["options_that_sell_them"])
        self.assertNotIn("no option below", r["answer"])

    def test_goods_in_hand_without_a_name(self):
        self.assertTrue(any("goods_note is empty" in n for n in pick("HU", 5000, goods_on_hand_usd=900)["notes"]))


class Allowance(unittest.TestCase):
    def test_every_row_stands_on_facts(self):
        known = facts.load().facts
        rows = toml("data/ad_allowance.toml")["allowance"]
        self.assertEqual({r["home"] for r in rows}, {"MA", "BD", "TN", "LY", "PK", "EG", "NG", "DZ"})
        for r in rows:
            for f in ([r["fact"]] if r["kind"] == "law" else []) + facts.CITE_RE.findall(r["lift"] + r.get("text", "")):
                self.assertIn(f, known, r["home"])
        self.assertEqual({r["kind"] for r in rows}, {"law", "bank", "none"})

    def test_the_sums(self):
        for home, company, day in (("MA", False, 5.4), ("MA", True, 13.5), ("BD", False, 8.22), ("TN", False, 0.9), ("TN", True, 8.98), ("LY", False, 5.48), ("PK", True, 82.19)):
            self.assertAlmostEqual(choose.allowance(home, company)["usd_a_day"], day, delta=0.01, msg=(home, company))
        self.assertNotIn("usd_a_day", choose.allowance("EG", False))
        self.assertIsNone(choose.allowance("HU", True))

    def test_it_caps_the_years_and_both_results_are_shown(self):
        k = {"markets": ["FR", "DE"], "has_company_in": ["MA"]}
        r = pick("MA", 8000, 3000, simulate=True, **k)
        self.assertEqual(r["options"], [])
        self.assertIn("card allowance of MA", r["answer"])
        self.assertIn("ma.fx.export.kept_share", r["ad_allowance"]["lawful_way_out"])
        both = r["ad_allowance"]["result_with_and_without_it"]
        self.assertTrue(both)
        self.assertTrue(all(x["with"]["verdict"] == "do not start" and x["without"]["verdict"] == "bounded test only" for x in both))
        r = pick("MA", 8000, 3000, simulate=True, ads_per_day_usd=100, **k)        # the owner names a limit: it counts, with a warning
        self.assertTrue(r["options"])
        self.assertIn("100 USD of ads a day (the owner's limit)", r["options"][0]["figures_from"])
        self.assertTrue(any("over the yearly card allowance" in n for n in r["notes"]))

    def test_ads_inside_the_home_marketplace_are_free_of_it(self):
        r = pick("BD", 25_000, 6000, simulate=True, markets=["BD"])
        got = {o["model"]: o for o in r["options"]}
        self.assertIn("8.22 USD of ads a day (the yearly card allowance of BD)", got["cod_dropship"]["figures_from"])
        self.assertNotIn("allowance", got["marketplace_local"]["figures_from"])
        self.assertTrue(any("cod_stock in BD" in n for n in r["notes"] if n.startswith("Closed only by the card")))


class Rank(unittest.TestCase):
    def test_unsourced_numbers_from_abroad_never_lead(self):
        """Digital files in Brazil led the list of a US owner with a million, on guesses alone."""
        for home in ("US", "NL", "DE", "GB"):
            got = pick(home, 1_000_000, 200_000)["options"]
            weak = [bool(choose.CORE & set(o["unsourced_inputs"])) and (o["market"] != home or o["model"] in choose.LAST) for o in got]
            self.assertEqual(weak, sorted(weak), home)
            self.assertFalse(weak[0], home)
            self.assertNotEqual(got[0]["model"], "digital")

    def test_a_cash_test_at_home_is_not_pushed_out_by_a_foreign_one(self):
        """The guesses of a home market are cheap to replace. 1,000 USD in Egypt: cash on delivery at home stays the first option."""
        for home, model in (("EG", "cod_dropship"), ("IN", "cod_stock"), ("ID", "cod_dropship")):
            o = pick(home, 3000, 1000, simulate=home == "EG")["options"][0]
            self.assertEqual((o["market"], o["model"]), (home, model))

    def test_a_running_store_comes_first(self):
        r = pick("US", 1_000_000, 200_000, store_and_ads_accounts=["shopify"])
        self.assertTrue(r["answer"].startswith("first ask whether the store at shopify already sells"))
        r = pick("US", 1_000_000, 200_000, store_sales_month_usd=80_000, store_profit_month_usd=11_300)
        self.assertTrue(r["answer"].startswith("the running store first"))
        self.assertIn("135,6", r["running_store"]["compare"])
        self.assertIn("rb.go-live", r["running_store"]["steps"][0])
        self.assertNotIn("worth", r["running_store"]["compare"])        # 925 USD for a store that earns 1,100 a month: nobody asked, and the assumptions were not named
        for profit, word in ((-400, "loses 400"), (0, "earns nothing")):
            r = pick("US", 5000, 1500, store_sales_month_usd=3000, store_profit_month_usd=profit)["running_store"]
            self.assertIn(word, r["loses"])
            self.assertNotIn("compare", r)
        r = pick("TR", 10_000, 3000, store_sales_month_usd=9000, store_profit_month_usd=1100, store_and_ads_accounts=["trendyol"])["running_store"]
        self.assertIn("No code here reads trendyol", r["steps"][0])
        self.assertIn("--counts", r["steps"][1])
        self.assertNotIn("running_store", pick("US", 1_000_000, 200_000))

    def test_zero_is_an_answer_and_a_negative_sum_is_refused(self):
        """0 was read as "not given", and -5 USD of ads a day earned money on paper."""
        r = pick("EG", 5000, 2000, monthly_loss_limit_usd=0)
        self.assertEqual((r["monthly_loss_limit_usd"], r["options"]), (0, []))
        self.assertFalse([n for n in r["notes"] if "Nobody gave" in n])
        r = pick("EG", 5000, 2000, ads_per_day_usd=0)
        self.assertEqual(r["options"], pick("EG", 5000, 2000, ad_money=False)["options"])
        for key, bad in (("ads_per_day_usd", -5), ("monthly_loss_limit_usd", -300), ("total_loss_limit_usd", -100), ("capital_usd", float("nan")), ("capital_usd", -5000)):
            with self.assertRaisesRegex(ValueError, key):
                choose.choose({"residence": "MA", "capital_usd": 5000, "total_loss_limit_usd": 2000, key: bad}, simulate=False)

    def test_the_table_does_not_open_what_the_card_allowance_closes(self):
        a, b = (pick("MA", 5000, 2000, simulate=s, markets=["MA", "FR", "AE"]) for s in (False, True))
        self.assertEqual((a["options"], b["options"]), ([], []))
        self.assertIn("card allowance of MA", a["answer"])
        self.assertTrue(any("Rerun without --table" in k for k in a["blocked"]))

    def test_the_tests_are_counted_for_the_product_that_has_to_be_found_too(self):
        """`choose` counted 9 tests of the average product, `win` asked for one that costs almost twice as much to test: together over the stop."""
        o = next(o for o in pick("EG", 1500, 600, markets=["EG"], vat_registered=False)["options"] if o["model"] == "cod_dropship")
        dear = next(p for p in o["product_must"]["by_price"] if p["max_goods_usd"])
        self.assertGreater(dear["test_money_per_product_usd"], o["first_test"]["all_in_per_product_usd"])
        self.assertLess(dear["products_that_fit_your_stop"], o["first_test"]["products_affordable_now"])
        self.assertIn("overrides.cod_dropship", o["release_rule"])
        self.assertIn(f"--stop {o['stop_this_bet_after_losing_usd']:g}", o["win"])
        self.assertIn("market.vat=0.0", o["win"])
        o2 = next(o for o in pick("EG", 1500, 600, markets=["EG"], vat_registered=False, overrides={"cod_dropship": {"price_usd": 38.33, "goods_usd": 8.88}})["options"] if o["model"] == "cod_dropship")
        self.assertAlmostEqual(o2["first_test"]["breakeven_cpa"], 12.78, delta=0.4)
        self.assertLessEqual(o2["release_first_usd"], o["stop_this_bet_after_losing_usd"])
        self.assertIn("costs 0", o["monthly_bills_are"])
        self.assertAlmostEqual(o["first_test"]["ads_per_product_as_the_ads_manager_shows_it_usd"], o["first_test"]["ads_per_product_usd"] / 1.14, delta=0.02)

    def test_hands_off_and_short(self):
        r = pick("EG", 1500, 600, markets=["EG"], wants_hands_off=True)
        self.assertTrue(any("Nothing here does" in n for n in r["notes"][:2]))
        self.assertTrue(all(o["stays_by_hand"] for o in r["options"]))
        self.assertLess(len(str(choose.short(r))), len(str(r)) / 3)

    def test_ads_a_day_have_a_ceiling(self):
        self.assertEqual(choose.ads_ceiling(1071), 300)
        self.assertAlmostEqual(choose.ads_ceiling(35_714), 5102, delta=1)
        r = pick("US", 1_000_000, 200_000, simulate=True, markets=["US", "BR"])
        for o in r["options"]:
            self.assertLessEqual(o["ads_a_day_in_the_best_twentieth_usd"], 5102 * 1.01)

    def test_the_owners_wish_stands_first(self):
        r = pick("HU", 5000, 1500, markets=["HU"], want_models=["cod_stock", "dealer_dropship"])
        self.assertEqual(r["options"][0]["model"], "cod_stock")
        self.assertTrue(any("dealer_dropship" in n for n in r["notes"] if n.startswith("Wished and not")))
        self.assertTrue(any(k.startswith("dealer_dropship") for k in r["blocked"]))
        r = pick("HU", 5000, 1500, markets=["HU"], simulate=True, want_models=["cod_stock"])
        self.assertTrue(any("cod_dropship in HU looks better" in n for n in r["notes"]))
        with self.assertRaisesRegex(ValueError, "no model"):
            pick("HU", 5000, want_models=["own_stock"])

    def test_the_row_of_the_capital_table(self):
        for money, lose, row in ((1_000_000, 200_000, 600_000), (5000, 1500, 4500), (8000, 3000, 8000), (0, 0, 0)):
            self.assertEqual(pick("US", money, lose)["capital_row_usd"], row)
        text = (ROOT / "docs" / "capital.md").read_text(encoding="utf-8").split("## Plans")[1].split("Not simulated")[0]
        self.assertIn("3 x `total_loss_limit_usd`", text)
        edges = [tuple(int(float(x.replace(",", "").rstrip("M")) * (1e6 if x.endswith("M") else 1)) for x in m) for m in re.findall(r"(?m)^\| ([\d,]+M?) to ([\d,]+M?) \|", text)]
        self.assertEqual(len(edges), 10)
        self.assertEqual([b for _, b in edges[:-1]], [a for a, _ in edges[1:]])        # no gap, no overlap


class Places(unittest.TestCase):
    def test_a_marketplace_option_names_marketplaces(self):
        table = toml("data/model/paths.toml")["marketplaces"]
        cards = {p["id"]: p for p in toml("data/platforms.toml")["platform"]}
        self.assertEqual(set(table), set(scenario.tables()["models"]["marketplace_local"]["markets"]))
        for m, x in table.items():
            for c in x["cards"]:
                self.assertIn("marketplace", cards[c]["kind"], (m, c))
        for home, there in (("BD", ["daraz"]), ("PL", ["allegro", "kaufland"]), ("ID", ["shopee"]), ("GR", ["skroutz"]), ("NG", ["jumia_africa"]), ("IE", []), ("CZ", ["allegro", "kaufland"])):
            for o in pick(home, 25_000, markets=[home])["options"]:
                if o["model"] == "marketplace_local":
                    self.assertEqual(o["platforms"], there, home)
                    self.assertEqual("platform_missing" in o, not there)
                    if not there:
                        self.assertIn("no card for it", o["before_the_first_order"][0])
                else:
                    self.assertNotIn("amazon_us", o["platforms"])
        self.assertIn("marketplace_local", {o["model"] for o in pick("BD", 25_000, markets=["BD"])["options"]})

    def test_a_foreign_seller_is_not_sent_to_a_marketplace_nobody_read(self):
        r = pick("US", 1_000_000, 200_000)
        self.assertTrue(any("eMAG is read as open to firms from the EU only" in k and set(v) == {"RO", "BG"} for k, v in r["blocked"].items()))
        self.assertFalse(any(o["model"] == "marketplace_local" and not o["platforms"] for o in r["options"]))

    def test_a_seller_from_outside_the_eu_sees_every_duty(self):
        r = pick("US", 1_000_000, 200_000, markets=["DE", "HU"])
        for m, words in (("DE", ("de.packaging.lucid", "IOSS", "importer", "VAT number there")), ("HU", ("hu.packaging.representative", "IOSS", "importer"))):
            o = next(o for o in r["options"] if o["market"] == m and o["model"] != "digital")
            text = " ".join(o["before_the_first_order"])
            for w in words:
                self.assertIn(w, text, (m, w))
            card = next(c for c in toml("data/countries.toml")["country"] if c["id"] == m)
            mine = [b for b in card["blockers"] if not b.startswith("Based there:")]
            self.assertTrue(all(any(b in x for x in o["before_the_first_order"]) for b in mine), m)
        inside = next(o for o in pick("HU", 5000, 1500, markets=["HU"])["options"])
        self.assertFalse(any("seller outside the EU" in x for x in inside["before_the_first_order"]))
        lines = choose.blockers(next(c for c in toml("data/countries.toml")["country"] if c["id"] == "HU"), False)
        self.assertGreater(lines.index(next(x for x in lines if x.startswith("Cheap single"))), lines.index(next(x for x in lines if x.startswith("Packaging"))))

    def test_lines_for_sellers_abroad_do_not_reach_residents(self):
        us = next(c for c in toml("data/countries.toml")["country"] if c["id"] == "US")
        self.assertFalse(any("need a US company" in b for b in choose.blockers(us, True)))
        self.assertTrue(any("need a US company" in b for b in choose.blockers(us, False)))


class Assumed(unittest.TestCase):
    def test_locker_price_and_refusals_are_said(self):
        o = next(o for o in pick("HU", 5000, 1500, markets=["HU"])["options"] if o["model"] == "cod_stock")
        for w in ("3.61", "7.22", "8.61 instead of 12.14", "28% of stores win instead of 42%"):
            self.assertIn(w, o["delivery_assumed"])
        r = pick("BD", 25_000, 6000, markets=["BD"], ads_per_day_usd=100)
        o = next(o for o in r["options"] if o["model"] == "cod_dropship")
        self.assertIn("From 24% on", o["refusals_assumed"])
        c = scenario.build("BD", "cod_dropship", {"market.cod_refuse": 0.25})
        self.assertLess(c.unit.contribution, c.median_cpa)

    def test_repeat_orders(self):
        """39 USD face oil in France: one order leaves 14.30, a buyer who comes back at 30% leaves 14.30 x 1.3."""
        one, more = scenario.build("FR", "private_label"), scenario.build("FR", "private_label", {"model.repeat_orders_90d": 0.3})
        self.assertAlmostEqual(more.unit.contribution, 1.3 * one.unit.contribution, places=6)
        self.assertEqual((more.median_cpa, more.unit_landed), (one.median_cpa, one.unit_landed))
        self.assertAlmostEqual(more.unit.inflow - more.unit.upfront - more.unit.later, more.unit.contribution, places=6)
        self.assertEqual(scenario.build("FR", "private_label", {"model.repeat_orders_90d": 0.0}), one)
        with self.assertRaises(ValueError):
            scenario.build("FR", "private_label", {"model.repeat_orders_90d": 30})
        r = pick("NL", 25_000, markets=["NL"], overrides={"private_label": {"model.repeat_orders_90d": 0.3}})
        self.assertTrue(any("50 own buyers" in n for n in r["notes"]))

    def test_a_developer_without_money_sees_paid_work_first(self):
        r = pick("EG", 0, ad_money=False, skills=["developer"], goal="income")
        self.assertTrue(r["answer"].startswith("paid work as a developer first"))
        self.assertEqual([x["id"] for x in r["income_paths"]], [x["id"] for x in toml("data/dev_paths.toml")["path"][:3]])
        self.assertTrue(all(x["stop_rule"] and x["payout_mena"] for x in r["income_paths"]))
        self.assertNotIn("income_paths", pick("EG", 0, ad_money=False))
        with self.assertRaisesRegex(ValueError, "goal"):
            pick("EG", 0, goal="money")

    def test_language_of_the_messages_follows_the_intake(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "intake.toml"
            for text, want in (('residence = "EG"\nlanguages = ["ar", "en"]', "ar-EG"), ('residence = "HU"\nlanguages = ["hu", "en"]', "en"), ('residence = "MA"\nlanguages = ["fr"]', "en"), ('residence = "MA"\nlanguages = ["ar"]', "ar")):
                f.write_text(text)
                self.assertEqual(cli.owner_language(f), want)
            self.assertIsNone(cli.owner_language(Path(d) / "none.toml"))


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

    def test_one_stop_rule_for_listings(self):
        one, over_all = listings.visit_rule()
        self.assertEqual((one, over_all), (199, 597))
        self.assertIn(f"{one} visits to one listing and no order", pick("EG", 0, ad_money=False)["listing_tests"][0]["first_test"]["stop_rule"])
        for path in ("docs/capital.md", "data/dev_paths.toml", "data/channels.toml", "data/ideas.toml"):
            text = (ROOT / path).read_text(encoding="utf-8")
            self.assertTrue(f"{one} visits" in text or f"{over_all} " in text, path)
            self.assertFalse(re.search(r"\b(300|600) (real |listing )?visits", text), path)

    def test_dealer_countries_in_the_essence(self):
        feas = choose.feasibility()
        ok = {m for m, model, cap in feas if model == "dealer_dropship" and cap == 5000 and choose.ORDER[feas[m, model, cap]["verdict"]] <= 2}
        self.assertEqual(ok, {"NL", "DK", "DE"})
        row = next(x for x in (ROOT / "docs" / "00-essence.md").read_text(encoding="utf-8").splitlines() if x.startswith("| Company in a Stripe"))
        self.assertIn("Netherlands and Denmark (87 and 89% of years lose at 5,000), Germany (93%), Austria from 10,000", row)
        self.assertEqual([round(100 * float(feas[m, "dealer_dropship", 5000]["p_loss"])) for m in ("NL", "DK", "DE")], [87, 89, 93])

    def test_the_intake_step_names_the_stop(self):
        step = (ROOT / "docs" / "runbooks.md").read_text(encoding="utf-8").split("## rb.intake")[1].split("\n## ")[0]
        self.assertIn("--stop <stop_this_bet_after_losing_usd>", step)
        live = (ROOT / "docs" / "runbooks.md").read_text(encoding="utf-8").split("\n1b. A store that already runs")[1].split("\n2. ")[0]
        for cap in toml("data/ops/policy.toml")["caps_usd"]:
            self.assertIn(f"`{cap}`", live)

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
