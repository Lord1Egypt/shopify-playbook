# Failures: the chains that kill, and the daily checks

Full register: `data/failures.toml` (`python3 -m playbook show <id>`). Numbers for every chain, with and without each fix: `docs/results.md`, first table.
Shock sizes are assumptions, not frequencies: use the ranking and the gap between fixes, not the odds.

## The eight chains

`✂` = the cheapest place to cut. After it, only damage control is left. "Small" = 2,000 USD, "mid" = 10,000.

1. **Bad batch** `product.defective_batch -> customers.refund_wave -> cash.gap` (side branch `customers.rating_drop -> ads.creative_fatigue`)
   The deadliest: most small stores end without cash. With mid capital a daily ad cap and all guards save about half of the US cases; at small size almost nothing helps after the lot has shipped.
   ✂ Before the lot ships: inspection, balance paid after it. Then: 3 same-defect reports unpublish the SKU. A cash reserve does not save it.
2. **Everything in one month** `ads.peak_season_cost -> customers.refund_wave -> payments.hold -> cash.gap`, with `ads.account_ban` on top (`perfect_storm`)
   Guards cut insolvency, not the loss.
   ✂ At link 1: cap ads at break-even CPA in peak weeks and stop on the first late-parcel signal. Once two links are live, stop selling and refund.
3. **Viral, then empty** `market.viral_spike -> supplier.stockout -> customers.refund_wave / payments.hold -> cash.gap`
   The most fixable: all guards together bring it close to the no-shock result in the US and Egypt. Pausing ads on stock does most of it.
   ✂ Order cap = confirmed stock, and stock sync that pauses ads by itself.
4. **Payout hold** `supplier.late_dispatch -> payments.hold -> cash.gap -> supplier.late_dispatch` (a loop)
   Profitable small stores die waiting: high insolvency, hardly any extra loss for those that survive.
   ✂ Second processor carrying real volume before the hold; supplier bills paid from bank cash only.
5. **Runaway agent** `auto.guard_off / auto.wrong_store -> auto.runaway_budget -> cash.gap`
   A hard daily cap removes nearly all of it.
   ✂ Spending limit on the ad platform and the card, plus a separate pause-only watchdog. A limit in the prompt is not a limit. The repo's own loop sees an overspend only after the day's money is gone.
6. **Duty step** `market.rule_change -> logistics.duty_step -> product.thin_margin -> cash.profit_on_paper`
   Most stores that were healthy end in loss, and **no cash or ad control fixes it.**
   ✂ Weekly landed cost per lane; new price or local source within 7 days, or close the product.
7. **Ad ban** `ads.page_changed_behind_ad / auto.noncompliant_claim -> ads.account_ban -> cash.gap` (often then `ads.ban_evasion`, which has no way back)
   Hurts most where stock is already paid (own brand); a store without stock mostly loses time.
   ✂ Claim scan and page lock on live ads; a second channel already spending.
8. **Refusals** (cash on delivery) `cod.confirmation_backlog / cod.fake_orders -> cod.refusal_spike -> cash.gap`
   No cash or ad fix helps.
   ✂ No confirmation = not shipped; judge ads on delivered orders; pay affiliates on delivered orders.

Two traps in the fixes: a cap frozen at 2% of starting capital costs a small winner most of its growth, so raise it with capital. Slower scaling alone is not a protection.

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
| 9 | Refunds, disputes, same-defect tags, unanswered mail | 10% of orders; 0.5% (`rb.dispute` for the steps); 3; 24 h | Unpublish the SKU or refund first | `product.defective_batch`, `payments.dispute_spike` |
| 10 | Test checkout, purchase events / orders, blended CPA; COD delivered rate | 2 failed; outside 0.6 to 1.2; above break-even 3 days; 10 points under plan | Checkout down: ads off, roll back. Refusals: stop the worst city and campaign, halve the rest | `store.checkout_down`, `ads.tracking_broken`, `cod.refusal_spike` |
