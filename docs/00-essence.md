# Essence

One page of decisions for the model that runs this. Money in USD. [F:id] = sourced. Everything else is know-how or model output, marked (m) for model output.

## The game
1. A store is a machine that turns ad money or attention into orders. It lives when **contribution per placed order > cost to get that order**. Everything else is detail. `python3 -m playbook unit <market> <model>` gives both sides.
2. The median new store loses. (m) US parcels from China: 11% of stores get an order for less than break-even; with a stop rule an owner with 5,000 loses about 1,300 in the middle case, and 96% of runs end in loss. Say this to the owner before the first dollar.
3. So the skill is not finding a winner. It is **losing small, many times, fast**, and having cash left when one works.
4. Results come from few products. One in ten or fewer pays for the rest. Any plan that needs the first product to work is a bad plan.

## What moves profit most (m, `results/sensitivity.csv`)
1. **Order value.** In 7 of 8 tested cases the price of the basket, or the price level of the country, moves the odds more than anything else. US China dropshipping with the same goods cost: 1% of stores work when the item sells at 29, 33% at 59. This is about finding a product people pay more for, or a real bundle, not about raising the tag: buyers and goods cost both move. Under 40 in the US or EU: bundle, or don't advertise.
   (m) `results/win.csv`, 5,000 USD: of 46 market and model pairs that can still reach an even chance, 42 reach it by a higher order value inside this repo's price range, 12 by cheaper goods alone, 19 by cheaper ads alone, 9 by second orders alone; 16 by the price only. The ranges are mostly guesses, not reports. A dearer product also costs more to test: 5 to 10 of them fit under the stop instead of about 10, so count again before money moves (`products_that_fit_your_stop`). The prices, goods costs and ad costs needed per market: `docs/results.md`, or `win <market> <model> <money>`. It assumes that buyers follow the price as in the ad benchmarks: test it, do not believe it.
2. Cost of the click and quality of the offer (what the ad promises and the page proves).
3. Goods cost and duty. In COD markets: delivered share (confirmation x acceptance).
4. Button colours, themes, logos, app count: nothing you can measure (`tactic.test.skip-cosmetic`).

## Rules for every test
- Break-even CPA first. Zero or negative: no test, whatever the product.
- Look every day with `adtest`: drop under a 10% chance, keep at 60% with 3 orders or more, drop what is undecided after 5 x break-even. Two orders are luck.
- 35% of capital is the most the search may cost. 10 products without a winner: the market, price level or skill is wrong, not the eleventh product.
- One change at a time in the offer; three different ideas at a time in the ads.
- Count orders that were not cancelled against all money spent; returns and refused parcels already sit inside the break-even that `unit` prints. Never platform ROAS.
- (m) The start limit on ads, about 20 a day, is for finding out. Once a product is proven, ask the owner for 100, then 300: winners held at 20 do not pay for the losers (`docs/results.md`, daily limit).
- When a winner's cost passes 80% of break-even over 7 days, cut its budget by 30%. (m) For a store that already works, cutting at 80% instead of 100% raised the mean from 70,000 to 113,000 in the US case and from 9,000 to 15,200 in Egypt; the gain is smaller where stock is held.

## Where the money hides
- **Same product, local stock**: 2 to 5 day delivery removes most refunds, "where is my order" mail and processor suspicion. Go there at the switch quantity `landed` prints, not before.
- **Prepaid instead of COD**: a prepaid order is delivered far more often (`tactic.cod.move-to-prepaid`). Pay the buyer up to half of the refusal loss to choose it.
- **Second order**: free traffic. Only consumables and collections have it; do not invent it for a one-time gadget.
- **Supplier terms** after 100 orders: ask for 8 to 15% off, 7 days to pay, own label, photos of each parcel, in that order. Volume promises are not leverage; a second supplier's written price is.
- **Returnless refund** under about 15 of goods cost: cheaper than the return label and saves the review.
- **Fees by country and method**: COD and bank transfer orders pay no Shopify fee [F:shopify.third_party_fee.manual_payments].
- **The boring category**: replacement parts, refills, sizes nobody stocks. People search for them, so the click is honest.

## What kills stores that already work (m, `docs/failures.md`)
1. A bad batch shipped to many buyers. Inspect before paying the balance.
2. Going viral with no stock. Pause ads on stock cover, automatically.
3. Payout hold while ads and suppliers are due. Second processor with real volume before you need it.
4. An agent with a budget and no hard cap. Caps on the ad account and on the card, not in a prompt.
5. A rule or duty change: slow, and nothing fixes it but price or local stock. Know the landed cost of each lane weekly.
6. Ad ban, then a second account: the second step is the fatal one.

## Traps that look like opportunities
- "Winning product" lists: you meet every other reader of the list in the auction.
- Revenue screenshots; 100k of sales with 25% refunds, 45% ads and 35% goods is a loss.
- Fake timers, bought reviews, hidden delivery times: they raise week one and end the processor account in month two.
- Three stores at once under 25,000. A cheap country with cheap ads and no payment or courier you can reach.
- Course, "automated store" and agency offers paid before proof.
- Launching in the last quarter with no history: ads cost most exactly when you know least.

## Choosing in one minute
| Owner | First look |
|---|---|
| Egypt, no money | paid-in-advance work, then own files: plan 0 in `docs/capital.md` |
| Egypt, under 500 | Etsy or files with own designs. Etsy opens at 120. A COD dropshipping test is possible from about 400 (one test and a month of store plan; more tests with a free landing page), and most such tests end at the stop, about a third of the money |
| Egypt, 500 to 5,000 | COD through a supplier network to find the item, then small own stock; export by Etsy or print; US or UK company only when its yearly cost is under 25% of capital |
| Turkey | needs a registered sole trader for marketplaces and own store; about 3,300 a year of fixed cost: from about 13,000, or if the company exists |
| Saudi Arabia | citizens: Salla or Zid with freelance or commercial registration; ad prices are high: sell stock with a basket over about 80 USD, at 60 almost no goods price is low enough (`show SA`, `product_must`) |
| UAE | licence first; COD stock and Gulf basket sizes |
| Company in a Stripe or Shopify Payments country | approved dealer of a brand, as a bounded test and only where the simulation lets one pass: Netherlands and Denmark (87 and 89% of years lose at 5,000), Germany (93%), Austria from 10,000. In the US, the UK, France, Hungary and every other country `choose` answers "do not start" for it: take what it puts first there. Read the click price of the product in Keyword Planner first: it sets the dealer price you need (`floor NL dealer_dropship --set market.google_click_usd=1.05`, `product_must`). (m) Netherlands, dealer price half of the shop price before tax: works from an order of 92 at a click of 0.42, from 229 at a click of 1.05, the home and garden price [F:gshop.bench.home.2026]. At an order of 125 goods may cost 59% of the price before tax at the first click price, 29% at the second; at 167, 65% and 40%. Approved dealers get 35 to 50% off, so under a dear click only big orders pass. No written dealer price under that limit: no test, this route loses: open catalogues give 5 to 22% off [F:costway.dropship.discount.l1] [F:dropxl.discount.typical]. Then own designs on Etsy, or small stock on a marketplace |
| No ad money anywhere | Etsy, marketplaces, organic video, with fixed cost near zero |
| Goods already in a warehouse | price the lot first: `docs/capital.md` |
| 250,000 and more that the owner accepts to risk | buy proof, build little: `docs/capital.md`. Which row of its table: the rule above that table |
`choose` decides with the owner's numbers and may answer "do not start". Believe it unless you have better inputs than the repo.

## If you only do five things
1. Fill the intake, run `choose`, show the owner the loss side first.
2. Set the caps in `data/ops/policy.toml`, on the ad account and on the card.
3. Order the sample yourself. Ship one to yourself through the real route.
4. Run `rb.adtest`. Obey the kill rule.
5. Write down what happened, with numbers, in `state/log.md`. The next model starts from that.
