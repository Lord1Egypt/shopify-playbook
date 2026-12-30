# Failures: the chains that kill, and the daily checks

Full register: `data/failures.toml` (look up by id). Numbers: `results/stress.csv`, copied as written there; row key = market, capital (USD), chain, fix.
Cells are **insolvency / loss / median profit USD** (`p_insolvent`/`p_loss`/`profit_p50`), 1,200 simulated runs, a store that already works.
Shock sizes are assumptions, not frequencies: use the ranking and the gap between fixes, not the odds. Models: US = china_dropship, EG = cod_stock, DE = private_label.
Chains 1 to 5 rank by average insolvency; 6 to 8 are the others with the highest average loss (refusals ran in EG only). DE 2000 is left out: it loses in every run even with no shock. If the study is re-run, re-copy the numbers.
Baselines, no shock: US 2000 0/0.0825/2.42e+04 · EG 2000 0/0.305/1233 · DE 10000 0.02917/0.3992/5383.

## The eight chains

`✂` = the cheapest place to cut. After it, only damage control is left.

1. **Bad batch** `product.defective_batch -> customers.refund_wave -> cash.gap` (side branch `customers.rating_drop -> ads.creative_fatigue`)
   US 2000 0.6617/0.775/-3139 · EG 2000 0.7975/0.9908/-2485. Best fix is the daily ad cap: US 10000 0.4983/0.7208/-7873 -> 0/0.31/1.262e+04; at EG 2000 it hardly helps: 0.7558/0.9433/-2152.
   ✂ Before the lot ships: inspection, balance paid after it. Then: 3 same-defect reports unpublish the SKU. A reserve does not save it (US 2000 `reserve_35` 0.6783).
2. **Everything in one month** `ads.peak_season_cost -> customers.refund_wave -> payments.hold -> cash.gap`, with `ads.account_ban` on top (`perfect_storm`)
   US 2000 0.3975/0.53/-1211 · EG 2000 0.8033/0.9817/-2490. All guards: DE 10000 0.6558 -> 0.1742 insolvent, but loss stays 0.91.
   ✂ At link 1: cap ads at break-even CPA in peak weeks and stop on the first late-parcel signal. Once two links are live, stop selling and refund.
3. **Viral, then empty** `market.viral_spike -> supplier.stockout -> customers.refund_wave / payments.hold -> cash.gap`
   US 2000 0.1875/0.4542/3269 -> `pause_on_stockout` 0/0.2/1.261e+04. DE 10000 0.4592/0.8608/-6521 -> all guards 0.02333/0.7133/-4460.
   ✂ Order cap = confirmed stock, and stock sync that pauses ads by itself.
4. **Payout hold** `supplier.late_dispatch -> payments.hold -> cash.gap -> supplier.late_dispatch` (a loop)
   US 2000 0.3625/0.1083/1.344e+04 -> `two_processors` 0/0.095/1.847e+04; `reserve_35` 0.05917. High insolvency with low loss: profitable stores die waiting.
   ✂ Second processor carrying real volume before the hold; supplier bills paid from bank cash only.
5. **Runaway agent** `auto.guard_off / auto.wrong_store -> auto.runaway_budget -> cash.gap`
   US 2000 0.1392/0.14/1.371e+04 -> `daily_cap` 0/0.09583/4113 · EG 2000 0.06083/0.4092/507 -> 0/0.3/1181.
   ✂ Spending limit on the ad platform and the card, plus a separate pause-only watchdog. A limit in the prompt is not a limit.
6. **Duty step** `market.rule_change -> logistics.duty_step -> product.thin_margin -> cash.profit_on_paper`
   US 2000 0/0.8025/-1205; all guards 0/0.8358/-1202. **No cash or ad control fixes it.**
   ✂ Weekly landed cost per lane; new price or local source within 7 days, or close the product.
7. **Ad ban** `ads.page_changed_behind_ad / auto.noncompliant_claim -> ads.account_ban -> cash.gap` (often then `ads.ban_evasion`, which has no way back)
   DE 10000 0.01167/0.725/-6123; the best simulated fix (`daily_cap`) leaves 0.6858. US 2000 only 0/0.1633/1.761e+04: stock already paid for is the likely reason the ban hurts DE more (inference).
   ✂ Claim scan and page lock on live ads; a second channel already spending.
8. **Refusals** (cash on delivery) `cod.confirmation_backlog / cod.fake_orders -> cod.refusal_spike -> cash.gap`
   EG 2000 0/0.4667/189.6 against 0/0.305/1233 with no shock. No cash or ad fix helps (`daily_cap` 0/0.4683/162.1).
   ✂ No confirmation = not shipped; judge ads on delivered orders; pay affiliates on delivered orders.

Two traps in the fixes: a cap frozen at 2% of starting capital costs growth (US 2000, no shock: 2.42e+04 -> 4374), so raise it with capital. `slow_scaling` alone made US 2000 worse in bad batch (0.7667) and payout hold (0.3983).

## First-hour check, every day, in this order

Trip limits are know-how unless the register cites a fact. A tripped line stops the matching automation before anything else runs.

| # | Read (live, not cached) | Trip | Do now | Register id |
|---|---|---|---|---|
| 1 | Watchdog heartbeat, last success and rows per job | 2 missed runs or 0 rows | Ads off, run by hand, backfill | `auto.silent_job` |
| 2 | Caps on ad platform and card = policy file | any difference | Stop all writes | `auto.guard_off` |
| 3 | Yesterday's and today's spend by platform | 110% of cap | Pause on the platform, revoke token | `auto.runaway_budget` |
| 4 | Account notices: store, processor, ads, marketplace | 1 notice | Freeze edits, collect documents, tell owner | `platform.store_suspended`, `ads.account_ban` |
| 5 | Bank cash, payouts due against received, lowest week of 13 | payout 2 business days late; under 15% of capital | Cut ads to what cash can fulfil | `payments.hold`, `cash.gap` |
| 6 | Orders by API against orders processed and supplier orders | 1 missing or 1 double | Backfill or cancel | `auto.webhook_loss`, `auto.duplicate_supplier_order` |
| 7 | Prices, currency and product count against last snapshot | change over 20%, under cost, count down 5% | Restore snapshot, hold orders | `auto.wrong_price`, `auto.product_deletion` |
| 8 | Stock cover, unshipped age, tracking without a scan | 3 days; 48 h; 72 h | Pause that product's ads, message buyers | `supplier.stockout`, `supplier.fake_tracking` |
| 9 | Refunds, disputes, same-defect tags, unanswered mail | 10% of orders; 0.5%; 3; 24 h | Unpublish the SKU or refund first | `product.defective_batch`, `payments.dispute_spike` |
| 10 | Test checkout, purchase events / orders, blended CPA; COD delivered rate | 2 failed; outside 0.6 to 1.2; above break-even 3 days; 10 points under plan | Ads off, roll back, cut budget by half | `store.checkout_down`, `ads.tracking_broken`, `cod.refusal_spike` |
