# Capital plans: 0 to 100M USD

For the model planning an owner's money. Pick the row by the rule under "Plans", then run `choose` with the owner's intake: it overrides this page.
Capital = money put into the business (`capital_usd`). `total_loss_limit_usd` = the most of it the owner accepts to lose for good, always asked, at most the same sum. The search for a product stops at 35% of the capital even when all of it may be lost. All amounts USD. Simulated figures come from `results/feasibility.csv`, `portfolio.csv`, `organic.csv`: first year, new store,
benchmark ad prices, owner's time not counted. They are a model, not a track record. Allocation shares and gates are (know-how).

## What the simulation says about size
Every run stops at 35% of capital lost. Bills already under way go past it: up to 1,000 USD some runs lose more than half (column `p_lose_half`), from 2,500 almost none. The question is how often the stop is reached. Tables: `docs/results.md`, `docs/coverage.md`.
"Turns when" = the guess that reverses the finding, from `results/robust.csv`. Before betting on a row, measure that guess for the owner's product.
| Finding | Rows | Turns when |
|---|---|---|
| Under about 300 there is no ad test, only a fee: set-up eats it | EG cod_dropship 300: loss 96%, median -131 | set-up is free: no store plan, own photos |
| One new store: more money does not raise the odds, only the size of a win. The stop rule ends tests after about 10 products | US china_dropship: loss 99% at 1,000, 96% at 5,000, 96% at 1,000,000; medians -405, -1,256, -1,249 | the average product pays, as in the Turkish row |
| Under 25,000 several stores do not improve the typical year | 5,000: loss 96% with one US store, 97% with five; 87% with one Dutch dealer store, 89% with four; medians -1,200 against -2,000 and -700 against -2,100. Five Egyptian COD stores lose less often than one, 76% against 82%, and four times as much in the middle case | no single guess found |
| From 25,000 several stores lower the chance of a losing year, because more products get tested. Which market and model matters more than whether they differ | 25,000: loss 96% with one US store, 90% with five; 87% with one Dutch store selling as approved dealer, 78% with four; 78% with four different European bets; 81% with one Egyptian COD store, 70% with five. Worst twentieth: -5,600 for the four Dutch dealer stores, -5,800 for the mix | one bad supplier, platform or law hits all copies: not simulated |
| At 5,000 the typical year is below zero in every case but two, own stock sold for cash in Turkey and a marketplace listing in Indonesia. With 10,000 a listing in Thailand joins them, with 25,000 one in Malaysia. Elsewhere the gain sits in the few runs that find a winner | 100,000: median -2,700 for four Dutch dealer stores, -10,500 for four European bets, -6,000 for five US stores. TR cod_stock 5,000: loss 47%, median 1,815 | Turkey: ads at 4.40 per thousand views instead of 2.45 bring the loss to about half of the years; the published price covers all campaign types, and purchase campaigns pay more. The ad price in Indonesia and Thailand is a guess. Spend 30 there and read the price first |
| Own-brand stock alone needs 50,000 before it is even a bounded test, and still mostly loses | DE private_label 50,000: loss 80%, NL 76% | - |
| The average year is above zero only because of a few runs | US 5,000: mean 6,500, median -1,256; without the best twentieth of runs the mean is -1,299 | - |
| **A daily limit on ads costs only the winners.** The start limit of 20 a day is for finding out; kept after a product is proven it makes the whole plan a loss | mean year at 20, 100 and 300 a day: US china_dropship -1,153, -393, 805; EG cod_stock -104, 2,951, 6,154; NL dealer_dropship 526, 3,398, 4,196 (`results/caps.csv`) | - |
| The verdict rests on guesses, not on the sum of money. All of them half way to their bad end: 86 to 100% of years lose in every case; half way to the good end: 6 to 33% | biggest single movers: price and goods cost, cost per order, how much worse a new store buys than the average one, returns | the owner's own first 100 orders: `calibrate` |

So capital buys (1) enough tests, (2) stock and cash for a winner, (3) above 25,000, more bets, (4) above 250,000, the option to buy proof instead of making it. It never buys a good offer.

## Plans
**Which row.** Take the smaller of `capital_usd` and 3 x `total_loss_limit_usd` (the search for a product stops at 35% of the money it may use, so a loss limit carries about three times its sum). `choose` prints it as `capital_row_usd`. Money above it stays where it is. 1,000,000 put in with 200,000 to lose is the row of 600,000, not of 1M.
**In every row** all bets and any purchase together never cost more than `total_loss_limit_usd`. The shares below are shares of the row's money, and this line cuts them.
| Row money, from and up to | First move | Split of the money | Stop | Move up when |
|---|---|---|---|---|
| 0 to 100 | plan 0 below: paid-in-advance work first, own files at once, Etsy from the first 120 earned | nothing | 60 posts with under 3 orders, or 597 listing visits with fewer than 2: new offer | 20 paid orders from strangers |
| 100 to 300 | same, plus samples. No ads: one clean ad test costs 3 x break-even plus set-up, so 100 cannot give an answer. Etsy opens at 120 | 60 samples, 40 kept | money gone or 90 days | 20 orders, contribution over 0 |
| 300 to 1,000 | Egypt: from 400 `cod_dropship` with a supplier network, 1 to 3 product tests at 3 x break-even and a month of store plan; 3 or 4 with a free landing page (`"model.fixed_month" = 0`). Elsewhere: Etsy or organic; paid test only with break-even over 25 | ads up to the stop and no more, about 25%; 10% samples; the rest kept for the winner's goods | 35% of capital lost, bills included | one product at `scale` in `adtest` |
| 1,000 to 5,000 | one market, one model, one store; as many products as `choose` prints under `products_affordable_now` | 45% ads, 15% store and samples, 40% kept for the winner's cash gap | 35% lost: 350 at 1,000, where bills under way can take it to about 540; or 10 products failed | 30 delivered orders at CPA under 80% of break-even |
| 5,000 to 10,000 | same store, 8 to 10 products in 90 days, then all money behind one winner; second payment processor from the start | 30% tests, 10% set-up, 60% kept for scaling and holds | 35% lost: 1,750 at 5,000 | 3 months positive after all costs |
| 10,000 to 50,000 | winner known: small local lot (`landed` finds the switch quantity), 3PL, second ad channel. No winner: treat as 5,000; `choose` puts 6,250 into the one untested store and keeps the rest back; from 25,000 a second and third bet beside it, a quarter each | 35% stock, 25% ads, 10% people, 30% cash | stock over 90 days of sales, 30% of capital lost | repeat orders or a second winner |
| 50,000 to 250,000 | 3 to 5 bets that fail for different reasons: a dealer store with a signed dealer price, own brand in one country, marketplace listing, Etsy or digital line. 5,000 to 10,000 each without stock; own brand only after a bet proved the item, since 10,000 is too little for a first lot plus tests; then fund only the best one | 40% bets, 40% held for the winner, 20% never touched | each bet has its own cap; kill at month 4 without proof | 1 bet pays its operator a wage |
| 250,000 to 1M | a store that already runs comes first: `running_store` in `choose`. Then build one proven bet and buy one small profitable store; hire an operator before a second store | 30% build, 40% buy, 30% cash and stock lines | purchase: see gates below | profit covers a manager |
| 1M to 10M | release 1M: `choose` for the first bets, one purchase only at or under `buy` with paid staff in it. Second release after 6 months, on audited profit | the rest in treasury bills | half of the loss limit reached: nothing new | one store pays its team for 6 months |
| 10M to 100M | 2 to 4 brands with own product, one shared team for buying, finance and media. Dropshipping only as a demand test at under 1% | purchases at staged payments; 20% stock, 10% build, the rest liquid | a single deal over a third of the loss limit | audited monthly close in 10 days |
| 100M and more | not a store question: distribution rights, a wholesaler, logistics, or a listed-company stake; e-commerce tests stay under 0.5% | set by an investment committee with counsel | committee rule | - |

Not simulated: people, taxes, and anything above 1M. Above 1M use the page for structure and gates only.
Baseline for every row: the after-tax yield of a treasury bill in the owner's currency, with zero hours. Look it up on the day. A plan whose median is below it needs the owner's explicit choice.

## Plan 0: no capital, a skill and hours
A store needs money before it earns any; a skill does not. Order: (1) paid custom work, (2) the same work as files, (3) a shop.
1. Week 1: one narrow offer (drawing from a photo, menu design, invitation, planner), three samples, one price. Texts: `templates/service/`. Half in advance, one revision, final file after the balance. No unsolicited messages: own profile, groups that allow offers, people who ask.
2. Tax, before the first foreign sale (an Upwork or Fiverr client abroad counts): income is taxable from the first sale, and exports from Egypt register from day one [F:eg.vat.export_register]. Ask an accountant now, `legal EG`.
3. Platforms that bring buyers, and what they keep: Khamsat 20% [F:khamsat.commission], money held 14 working days [F:khamsat.hold.days], bank withdrawal from 250 USD [F:khamsat.withdraw.bank.min] or PayPal from 25 [F:khamsat.withdraw.paypal.min]. Fiverr pays out 80% [F:fiverr.share] after 14 days [F:fiverr.hold.days]. Upwork 0 to 15% [F:upwork.fee.range], 0.99 USD to an Egyptian bank [F:upwork.withdraw.local-bank.eg].
4. Turn every third order into a file that sells without you: Gumroad (nothing monthly, 10% + 0.50 [F:gumroad.direct_fee]), Amazon KDP books and planners (50 or 60% of the paperback price less printing [F:amazon.kdp.royalty.paperback], paid to Egyptian banks in EGP [F:amazon.kdp.payout.eg]). Redbubble keeps half of a new seller's earnings [F:redbubble.fee.standard]: use it as a window, not an income.
5. Etsy when 120 USD is earned: 30 listings 6 USD [F:etsy.listing.fee], the unpublished set-up fee [F:etsy.setup.fee], Payoneer 29.95 a year when income is low [F:payoneer.annual.fee], which may take a quarter of the money at most (`choose` opens it at the same sum). `python3 -m playbook etsy 9 0 --home EG` shows what one sale leaves.
6. Stop and change the offer: 60 posts or 30 honest replies to requests with under 3 paid orders. Raise the price 20% after every 5 orders until one in three says no.

**A developer.** Same order, other goods: `python3 -m playbook find developer --kind path` (12 paths with fee, payout to Egypt and the region, what may run alone, stop rule). Start with one fixed-price integration for shops (courier, WhatsApp confirmation, orders into a sheet). What three clients asked for becomes a file on Polar (5% + 0.50 USD [F:polar.fee.free], pays out to Egypt [F:polar.payout.countries]) or Gumroad; what they would pay for every month becomes a Shopify app (0% of the first million [F:shopify.apps.revshare.free_tier]; whether Shopify pays out to Egypt is not confirmed: look into the payout form before writing code). Automated from there: checkout, delivery, licences, billing. Never: identity, reviews by the platform, support that was promised. Designs written or listed by a machine alone are banned on Etsy [F:etsy.ai.full_automation_ban], patterns and plans written by AI too [F:etsy.ai.instructions_ban].

## With and without ad money
| | With | Without |
|---|---|---|
| 0 to 500 | COD tests: Egypt from 400, India from 500 | Etsy, organic video, marketplaces, chat orders |
| Speed of an answer | 3 to 14 days per product | 60 to 180 days |
| Simulated first six months, one post a day, US dropship | - | median 4 orders, best tenth 19 or more; 13% get none, 98% end below zero with a 95 a month store. View counts are sourced, view-to-order is a guess |
| What it buys | the right to stop early | an audience you keep |
Without ad money: fixed cost must be 0 until the 20th order. Marketplace and Etsy accounts, no paid store.

## Several stores
0. Order of moves for a store that sells, with the test and the number that decides: `rb.next`.
1. Second store only when the first pays its fixed cost and one person can be away for a week. Under 25,000 it does not improve the odds.
2. Good reasons for a second store: another country with its own currency and law, another buyer, another failure risk (platform, processor, supplier). Bad reason: "more niches".
3. Same owner, same address, all stores declared. Several stores never serve to get round a ban, a one-account rule or a rating.
4. Per store: own processor account, own ad account, own P&L, own copy of the repo folder with its own `policy.toml` and `state/` (the loop runs one store). `python3 -m playbook ops total <folder>,<folder> --limit <USD>` after the daily runs adds them up and stops all at the owner's total loss. Shared: supplier terms, support macros, designs, the test log.
5. Cost of five Shopify stores = five plans [F:shopify.multistore.plan_per_store]. From 25,000 put the money where `docs/coverage.md` shows the highest share of winning stores and a written supplier price exists: with an EU company, one brand's goods as approved dealer in two or three countries. Mix models to spread what the simulation cannot know (a platform ban, a law, a supplier), not to raise the odds: `bets 25000 NL:dealer_dropship DE:dealer_dropship ...` compares sets. Elsewhere Shopify (paid traffic) + Etsy (own designs) + a marketplace + a local COD page + a digital product.

## The owner already holds goods
Ask: units, age, what a trader pays today for the lot, monthly storage, expiry, proof of origin, right to sell the brand online.
1. Money already paid is gone. Compare only: lot price today against `python3 -m playbook stock <units> <price> <weekly sales> <elasticity> <weeks> --cost-per-sale .. --fees .. --ads .. --holding .. --offer ..`. It also prints the split: most goods to the trader, a tenth or a quarter sold one by one.
2. Weekly sales unknown: run `stock` with a guess, read `weekly_sales_needed_to_beat_the_offer`, and list as many units as `test_first` says. 20 units can only prove 10 a week. Before testing, ask the trader to hold the offer in writing until a date (`templates/wholesale/`, key hold_offer): losing a sure price to run a test is the most common mistake here.
3. By value of goods: to 5,000: marketplace and local groups, no store. 5,000 to 100,000: marketplace + own store for the 20% of items that sell, lots of 50 to 100 for shops for the rest. 100,000 to 1M: wholesale first, 3 bids per lot, own store only as a price signal. Over 1M: brokered lots by country, inspection by the buyer, payment before release; keep retail for the best 5% of lines.
4. Reprice weekly with real sales; under `floor_price`, sell the lot. Never "wait for the season" when storage for the wait costs more than 10% of the lot price.
5. No proof of origin or no brand permission: do not list. See `find authenticity`, `find invoice`.

## Buying a store
| Fact | Value |
|---|---|
| Average e-commerce sale on Flippa, first half of 2026 | 1.55 x yearly profit; the best-priced fourth of stores 2.75 [F:acq.flippa.multiple.profit.ecom.2026h1] [F:acq.flippa.multiple.profit.top_quartile.2026h1] |
| Empire Flippers average, all models, 2025 | 23.93 x monthly profit, 270,803 a deal [F:acq.ef.multiple.monthly.2025] [F:acq.ef.sale_price.avg.2025] |
| Distressed | 13.7 x monthly profit [F:acq.ef.multiple.distressed.2025] |
| Dropshipping stores it sold in all of 2025 | 9 [F:acq.ef.deals.dropshipping.2025]; it rejects 90 to 95% of submissions [F:acq.ef.submission.rejected] |
| Paid later or by the seller's loan | 33.7% of deals [F:acq.ef.earnout.share.2025]; 68 to 70% cash at closing [F:acq.ef.upfront.share] |

`python3 -m playbook buy 270000 11300`: with 20% of stated profit lost in checking, a 30% yearly decline and 40 owner hours a month at 15, the average deal does **not** pay back in 36 months; `most_to_pay_for_..._payback` gives the price that would, for 24 and 36 months. With no decline (`--trend 0`) it does. So the price is a bet on the decline rate: spend the checking time there.
Gates before paying: (1) store, processor, bank and ad account opened live, read-only, and totals matched for 24 months; (2) refunds, disputes and ad spend by month; (3) last 90 days not bought by a discount or one viral post; (4) supplier confirms price and terms to you; (5) accounts can be transferred by the platform's own rules, no rented or banned account; (6) brand, domain, photos and customer data can lawfully move; (7) you ran one week of it beside the seller. Pay through escrow [F:acq.escrow.fee.50000_200000], at least 30% later and tied to profit. A seller who refuses 1 or 5: leave.
Never buy a "turnkey dropshipping store" without sales history: see exp.click-profit-buyers, exp.ecom-genie-buyers.

## Leaving dropshipping
| Sign, measured over 60 days | Move |
|---|---|
| 3 or more orders a day of one item for 30 days, refund rate under 5% | lot from `landed`'s switch quantity, inspected, air first, sea after |
| 15% of buyers come back in 90 days | bundle, own packaging, email flows |
| Reviews ask for the same change twice in ten | ask the factory for that change: this is the own product |
| One supplier or lane carries over 70% of profit | second source before more ads |
| Retail shops ask to buy | trade price list, minimum 50 units, payment first |
