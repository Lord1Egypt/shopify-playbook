# Backlog

Ordered by value to a real decision. Take the first open item. Done means its acceptance line holds and `python3 -m playbook check` and the tests pass. Update `PROGRESS.md` in the same commit.

## Open
- [ ] **B20 First live week, read-only.** Needs the owner's store and ad account. Accept: `ops live read` equals the dashboards for 7 days (`rb.go-live`).
- [ ] **B21 Ad prices that carry a verdict but are guesses:** Meta CPM in Jordan, Bahrain, Oman, Morocco, Pakistan, Indonesia, Nigeria (`grep 'cpm = .*"K"' data/model/markets.toml`), refusals per Gulf country. Superads has no page for them. Accept: sourced fact, or 30 USD of ads measured and logged in `state/log.md`.
- [ ] **B22 Seller access still unknown:** cells marked `unknown` in `docs/coverage.md`. Accept: official page or a written answer from the platform.
- [ ] **B23 Budgets on TikTok and Google lowered by code.** Pausing one tagged ad works. TikTok changes a daily budget at the next midnight only (`tests/contracts/tiktok/adgroup_budget_update.json`), so the read-back has to wait a day.
- [ ] **B24 Payouts and disputes of Stripe and PayPal by API** (Shopify Payments is read).
- [ ] **B27 Quote re-check of the 200 facts that carry a price or a ban**, before each quarter. `python3 -m playbook sources <file>`; unreadable pages by hand.
- [ ] **B28 People and tax in the simulation** above 100,000 USD.
- [ ] **B30 Google Shopping, what is still open:** season of garden goods, spend limits of new Google accounts.
- [ ] **B32 Supplier prices behind a login** (BigBuy, AW Dropship, Avasam, Griffati, Doba, Taager). Needs the owner's account. Accept: `goods_share` filled from 20 items each.

- [ ] **B36 Papers for food supplements, creators and courier cash rules** are missing in most legal lists: gaps in the `legal_round*.toml` files.
- [ ] **B37 Payout to Egypt, Morocco and Tunisia unclear** for Mostaql, Payhip, Envato, Salla partners and the Shopify Partner programme: gaps in `income_levers.toml`. Accept: page of the platform or its written answer.
- [ ] **B38 Prices that stop the export route:** fiscal representative in France, customs representative, Ankorstore's payout countries: gaps in `round9.toml`. Accept: two written quotes or a price page.
- [ ] **B39 Texts:** Romanian WhatsApp file, Hungarian and Bangla policies and support, one native read of every language.
- [ ] **B40 Marketplace cards** for Skroutz, Worten, CDON, Shopee, Trade Me: the simulation has their fees, no card says who may sell.

## Done
B25 hand-off to the supplier by file · B31 legal lists for every simulated country · B41 win conditions (`win`) · B42 maker outside the EU (`rb.export`) · B43 next step of a running store (`rb.next`) · B26 ten more countries, legal lists for all 57 · B33 practice store behind the real clients · B34 approvals signed on the phone · B35 robustness and daily-limit studies · B01 facts and linter · B03 platforms · B04 research · B05 unit economics · B06 simulation · B07 feasibility · B08 capital plans · B09 marketing tables · B10 guarded automation (fakes only) · B11 countries · B12 other models · B13 ideas · B14 product research · B15 templates · B16 sensitivity · B17 source re-check tool · B18 calibration from exports · B19 command line and entry page.
