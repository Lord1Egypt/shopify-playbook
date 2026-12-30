# Capital plans: 0 to 100M USD

For the model planning an owner's money. Pick the row, then run `choose` with the owner's intake: it overrides this page.
Capital = money the owner can lose completely. All amounts USD. Simulated figures come from `results/feasibility.csv`, `portfolio.csv`, `organic.csv`: first year, new store,
benchmark ad prices, owner's time not counted. They are a model, not a track record. Allocation shares and gates are (know-how).

## What the simulation says about size
| Finding | Rows |
|---|---|
| Under about 500 there is no test, only a fee: setup eats it. Exception: Egypt COD dropshipping, about 3 product tests from 300 | EG cod_dropship 300: loss 0.92, median -194 |
| 1,000 to 100,000 in one new store: more money does not raise the odds, it only raises the ceiling of a win. The loss stops growing because the stop rule ends tests after about 10 products | US china_dropship: loss 0.97 at 1,000, 0.94 at 5,000 and 0.94 at 1,000,000; median -637, -1,371, -1,373 |
| Splitting 1,000 to 5,000 over five stores is worse than one | US 5,000: chance to lose half 0.02 with one store, 0.91 with five |
| From about 25,000, five different models and platforms beat five copies | 25,000: loss 0.61 mixed, 0.84 five US stores, 0.93 one US store. The mixed median is still a loss (-7,278) |
| Own-brand stock needs 10,000 to 50,000 before a first lot plus tests fits, and still mostly loses | DE private_label 50,000: loss 0.74, NL 0.68 |
| The profit sits in few runs: the mean is positive, the median is not | US 5,000: mean +7,174, median -1,474 |

So capital buys (1) enough tests, (2) stock and cash for a winner, (3) above 25,000, different bets, (4) above 250,000, the option to buy proof instead of making it. It never buys a good offer.

## Plans
| Capital | First move | Split of the money | Stop | Move up when |
|---|---|---|---|---|
| 0 | `rb.organic` or `rb.etsy` with own files or designs; take orders for local goods by chat before buying them | listing fees only | 60 posts with under 3 orders, or 600 listing visits with under 2: new offer | 20 paid orders from strangers |
| 100 | same, plus samples. No ads: one clean ad test costs 3 x break-even plus set-up, so 100 cannot give an answer | 60 samples, 20 listings, 20 kept | money gone or 90 days | 20 orders, contribution over 0 |
| 300 to 500 | Egypt: `cod_dropship` with a supplier network, 3 to 6 product tests at 3 x break-even. Elsewhere: Etsy or organic; paid test only with break-even over 25 | 60% ads, 15% samples, 25% kept | 35% of capital lost | one product at `scale` in `adtest` |
| 1,000 | one market, one model, one store. 3 products in the US or EU, 8 in Egypt | 45% ads, 15% store and samples, 40% kept for the winner's cash gap | 350 lost, or 10 products failed | 30 delivered orders at CPA under 80% of break-even |
| 5,000 | same store, 8 to 10 products in 90 days, then all money behind one winner; second payment processor from the start | 30% tests, 10% set-up, 60% kept for scaling and holds | 1,750 lost | 3 months positive after all costs |
| 10,000 to 25,000 | winner known: small local lot (`landed` finds the switch quantity), 3PL, second ad channel. No winner: treat as 5,000 | 35% stock, 25% ads, 10% people, 30% cash | stock over 90 days of sales, 30% of capital lost | repeat orders or a second winner |
| 50,000 to 100,000 | 3 to 5 bets that fail for different reasons: domestic supplier store, own brand in one country, marketplace listing, Etsy or digital line. 5,000 to 10,000 each, then fund only the best one | 40% bets, 40% held for the winner, 20% never touched | each bet has its own cap; kill at month 4 without proof | 1 bet pays its operator a wage |
| 250,000 to 1M | build one proven bet and buy one small profitable store; hire an operator before a second store | 30% build, 40% buy, 30% cash and stock lines | purchase: see gates below | profit covers a manager |
| 10M | holding: 2 to 4 brands with own product, one shared team for buying, finance and media. Dropshipping only as a demand test at under 1% | 50% purchases at staged payments, 20% stock, 10% build, 20% liquid | any single deal over 20% | audited monthly close in 10 days |
| 100M | not a store question: distribution rights, a wholesaler, logistics, or a listed-company stake; e-commerce tests stay under 0.5% | set by an investment committee with counsel | committee rule | - |

Not simulated: people, taxes, and anything above 1M. Above 1M use the page for structure and gates only.
Baseline for every row: the after-tax yield of a treasury bill in the owner's currency, with zero hours. Look it up on the day. A plan whose median is below it needs the owner's explicit choice.

## With and without ad money
| | With | Without |
|---|---|---|
| 0 to 500 | Egypt or India COD tests, from 300 | Etsy, organic video, marketplaces, chat orders |
| Speed of an answer | 3 to 14 days per product | 60 to 180 days |
| Simulated first six months, one post a day | - | median 23 orders; 70% end below zero with a 95 a month US store, 0% when fixed cost is 0. View counts are sourced, view-to-order is a guess |
| What it buys | the right to stop early | an audience you keep |
Without ad money: fixed cost must be 0 until the 20th order. Marketplace and Etsy accounts, no paid store.

## Several stores
1. Second store only when the first pays its fixed cost and one person can be away for a week. Under 25,000 a second store is a second way to lose.
2. Good reasons for a second store: another country with its own currency and law, another buyer, another failure risk (platform, processor, supplier). Bad reason: "more niches".
3. Same owner, same address, all stores declared. Several stores never serve to get round a ban, a one-account rule or a rating.
4. Per store: own processor account, own ad account, own P&L, own caps in `policy.toml`. Shared: supplier terms, support macros, designs, the test log.
5. Cost of five Shopify stores = five plans [F:shopify.multistore.plan_per_store]. Mixed set worth testing from 25,000: Shopify (paid traffic) + Etsy (own designs) + Amazon or noon (demand that exists) + a local COD page + a digital product.

## The owner already holds goods
Ask: units, age, what a trader pays today for the lot, monthly storage, expiry, proof of origin, right to sell the brand online.
1. Money already paid is gone. Compare only: lot price today against `python3 -m playbook stock <units> <price> <weekly sales> <elasticity> <weeks> --cost-per-sale .. --fees .. --ads .. --holding .. --salvage ..`.
2. Weekly sales unknown: list 20 units on a marketplace at the going price for 14 days. That number replaces every guess here.
3. By value of goods: to 5,000: marketplace and local groups, no store. 5,000 to 100,000: marketplace + own store for the 20% of items that sell, lots of 50 to 100 for shops for the rest. 100,000 to 1M: wholesale first, 3 bids per lot, own store only as a price signal. Over 1M: brokered lots by country, inspection by the buyer, payment before release; keep retail for the best 5% of lines.
4. Reprice weekly with real sales; under `floor_price`, sell the lot. Never "wait for the season" when storage for the wait costs more than 10% of the lot price.
5. No proof of origin or no brand permission: do not list. See `find authenticity`, `find invoice`.

## Buying a store
| Fact | Value |
|---|---|
| Average e-commerce sale on Flippa, first half of 2026 | 1.55 x yearly profit; best quarter 2.75 [F:acq.flippa.multiple.profit.ecom.2026h1] [F:acq.flippa.multiple.profit.top_quartile.2026h1] |
| Empire Flippers average, all models, 2025 | 23.93 x monthly profit, 270,803 a deal [F:acq.ef.multiple.monthly.2025] [F:acq.ef.sale_price.avg.2025] |
| Distressed | 13.7 x monthly profit [F:acq.ef.multiple.distressed.2025] |
| Dropshipping stores it sold in all of 2025 | 9 [F:acq.ef.deals.dropshipping.2025]; it rejects 90 to 95% of submissions [F:acq.ef.submission.rejected] |
| Paid later or by the seller's loan | 33.7% of deals [F:acq.ef.earnout.share.2025]; 68 to 70% cash at closing [F:acq.ef.upfront.share] |

`python3 -m playbook buy 270000 11300`: with 20% of stated profit lost in checking, a 30% yearly decline and 40 owner hours a month at 15, the average deal does **not** pay back in 36 months; it would at up to about 143,000. With no decline (`--trend 0`) it does. So the price is a bet on the decline rate: spend the checking time there.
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
