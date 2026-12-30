# Backlog

Ordered by value to a real decision. Take the first open item. Done means its acceptance line holds and `python3 -m playbook check` and the tests pass. Update `PROGRESS.md` in the same commit.

## Open
- [ ] **B20 First live week, read-only.** Needs the owner's store and ad account: `rb.connect`, then `ops connect check` until "ready to read". Accept: `ops live read` equals the dashboards for 7 days (`rb.go-live`).
- [ ] **B49 Shopify API 2027-01**, verdict from its release notes on 2026-12-30: nothing it removes or changes is used by `playbook/ops/shopify.py`, so `API_VERSION` stays 2026-10 (served until October 1, 2027) until a dev store passes on the new one [F:shopify.api.2027-01.stable]. Repaired on the way: ids stop growing with time from January 18, 2027 in every version [F:shopify.ids.no_order], so disputes are asked by day. Accept: contract samples and a dev store on 2027-01, before July 2027. Same check for Google Ads v27 (January 2027) and Meta's next version.
- [ ] **B21 Ad prices that carry a verdict but are guesses:** Meta CPM in Jordan, Bahrain, Oman, Morocco, Iraq, Libya, Sri Lanka, Ghana, Peru, Vietnam, Thailand, Kenya (`grep 'cpm = .*"K"' data/model/markets.toml`); Indonesia, Pakistan and Nigeria have a published range without a sample. Refusals per Gulf country rest on vendor claims. Accept: sourced fact, or 30 USD of ads measured and logged in `state/log.md`.
- [ ] **B22 Seller access still unknown:** cells marked `unknown` in `docs/coverage.md`. Accept: official page or a written answer from the platform.
- [ ] **B24 Payouts and disputes of Stripe and PayPal by API** (Shopify Payments is read).
- [ ] **B27 Quote re-check of the 200 facts that carry a price or a ban**, before each quarter. `python3 -m playbook sources <file>`; unreadable pages by hand.
- [ ] **B28 People and tax in the simulation** above 100,000 USD.
- [ ] **B30 Google Shopping, what is still open:** season of garden goods, spend limits of new Google accounts.
- [ ] **B32 Supplier prices behind a login** (BigBuy, AW Dropship, Avasam, Griffati, Doba, Taager). Needs the owner's account. Accept: `goods_share` filled from 20 items each.

- [ ] **B36 Papers for food supplements, creators and courier cash rules** are missing in most legal lists: gaps in the `legal_round*.toml` files.
- [ ] **B37 Payout to Egypt, Morocco and Tunisia unclear** for Mostaql, Payhip, Envato, Salla partners and the Shopify Partner programme: gaps in `income_levers.toml`. Accept: page of the platform or its written answer.
- [ ] **B38 Prices that stop the export route:** fiscal representative in France, customs representative, Ankorstore's payout countries: gaps in `round9.toml`. Accept: two written quotes or a price page.
- [ ] **B39 Texts:** Romanian WhatsApp file, Hungarian and Bangla policies and support, one native read of every language.
- [ ] **B40 What the six new marketplace cards leave open:** dropshipping in the words of Shopee, Skroutz, Worten and CDON, papers of Jumia in Nigeria and Ghana, cards for Amazon.ie and Amazon.co.jp. Accept: official page or a written answer.
- [ ] **B44 Wood and food contact:** French and German rules on woods and finishes, start date and code list of the EU deforestation rule for small firms, price of a migration test: gaps in `round10.toml`. Until then the lines are [K]. Accept: Commission page and one page per country as facts.
- [ ] **B45 Parcel price from China with one meaning.** The widest list says duty is inside its price; the model reads it as if it were not. Accept: a written quote for one 0.4 kg parcel to the US, DE and SA that names duty in or out.
- [ ] **B46 The product shelf:** page text behind the corrected Jumia prices of washer tablets and cable kit; one sample of each of the nine candidates that pay their ads; does anybody pay the sum price of a set (`price_basis = "guess"`)?
- [ ] **B47 Hours in `docs/plans.md`** are guesses. Accept: two weeks of one owner's log.
- [ ] **B51 Real headers for `shop`:** the panel Excel of Trendyol, Hepsiburada, Jumia, Taager and EasyOrders shows its columns only after a login, so they go through guessed names (`data/shop_columns.toml`, basis "guess"). Accept: the header line of one real file each, and `kept` equal to the platform's own total.

## Done
B23 budgets on TikTok and Google lowered by code, read back (TikTok a day later); never seen on a real account, part of B20 · B48 a shop outside Shopify: settlement file into money per item (`shop`) · B50 first week with real accounts (`ops connect`) · B40a six marketplace cards (Shopee, Skroutz, Worten, CDON, Trade Me, Jumia in Africa) · B43a plans by weeks (`docs/plans.md`) · B25 hand-off to the supplier by file · B31 legal lists for every simulated country · B41 win conditions (`win`) · B42 maker outside the EU (`rb.export`) · B43 next step of a running store (`rb.next`) · B26 ten more countries, legal lists for all 57 · B33 practice store behind the real clients · B34 approvals signed on the phone · B35 robustness and daily-limit studies · B01 facts and linter · B03 platforms · B04 research · B05 unit economics · B06 simulation · B07 feasibility · B08 capital plans · B09 marketing tables · B10 guarded automation (fakes only) · B11 countries · B12 other models · B13 ideas · B14 product research · B15 templates · B16 sensitivity · B17 source re-check tool · B18 calibration from exports · B19 command line and entry page.
