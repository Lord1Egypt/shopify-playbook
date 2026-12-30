# Essence

One page of decisions for the model that runs this. Money in USD. [F:id] = sourced. Everything else is know-how or model output, marked (m) for model output.

## The game
1. A store is a machine that turns ad money or attention into orders. It lives when **contribution per placed order > cost to get that order**. Everything else is detail. `python3 -m playbook unit <market> <model>` gives both sides.
2. The median new store loses. (m) US parcels from China: 11% of stores get an order for less than break-even; with a stop rule a 5,000 owner loses about 1,400 in the middle case, and 6 in 100 end the year ahead. Say this to the owner before the first dollar.
3. So the skill is not finding a winner. It is **losing small, many times, fast**, and having cash left when one works.
4. Results come from few products. One in ten or fewer pays for the rest. Any plan that needs the first product to work is a bad plan.

## What moves profit most (m, `results/sensitivity.csv`)
1. **Order value.** In 7 of 8 tested cases the price of the basket, or the price level of the country, moves the odds more than anything else. US China dropshipping: 1% of stores work at a 29 price, 33% at 59. Under 40 in the US or EU: bundle, or don't advertise.
2. Cost of the click and quality of the offer (what the ad promises and the page proves).
3. Goods cost and duty. In COD markets: delivered share (confirmation x acceptance).
4. Button colours, themes, logos, app count: nothing you can measure (`tactic.test.skip-cosmetic`).

## Rules for every test
- Break-even CPA first. Zero or negative: no test, whatever the product.
- Budget per product: 3 x break-even CPA, 5 at most. Then `adtest`: kill under 10% chance, scale at 60% with 3 orders or more. Two orders are luck.
- 35% of capital is the most the search may cost. 10 products without a winner: the market, price level or skill is wrong, not the eleventh product.
- One change at a time in the offer; three different ideas at a time in the ads.
- Count delivered and kept orders against all money spent. Never platform ROAS.
- When a winner's cost passes 80% of break-even over 7 days, cut its budget by 30%. (m) Cutting at 80% instead of 100% raised mean profit by about two thirds for the US dropship case (71k to 118k at 30% steps) and in Egypt by about 60% (9.5k to 15.5k).

## Where the money hides
- **Same product, local stock**: 2 to 5 day delivery removes most refunds, "where is my order" mail and processor suspicion. Go there at the switch quantity `landed` prints, not before.
- **Prepaid instead of COD**: a prepaid order is delivered far more often (`tactic.cod.move-to-prepaid`). Pay the buyer up to half of the refusal loss to choose it.
- **Second order**: free traffic. Only consumables and collections have it; do not invent it for a one-time gadget.
- **Supplier terms** after 100 orders: ask for 8 to 15% off, 7 days to pay, own label, photos of each parcel, in that order. Volume promises are not leverage; a second supplier's written price is.
- **Returnless refund** under about 15 of goods cost: cheaper than the return label and saves the review.
- **Fees by country and method**: COD and bank transfer orders pay no Shopify fee [F:shopify.third_party_fee.manual_payments].
- **The boring category**: replacement parts, refills, sizes nobody stocks. People search for them, so the click is honest.

## What kills stores, in order (m, `docs/failures.md`)
1. A bad batch shipped to many buyers. Inspect before paying the balance.
2. Payout hold while ads and suppliers are due. Second processor with real volume before you need it.
3. Going viral with no stock. Pause ads on stock cover, automatically.
4. A rule or duty change. Nothing fixes it but price or local stock: know the landed cost of each lane weekly.
5. An agent with a budget and no hard cap. Caps on the ad account and on the card, not in a prompt.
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
| Egypt, under 500 | COD dropshipping through a supplier network, or Etsy with own designs or files |
| Egypt, 500 to 5,000 | COD with small own stock; export by Etsy or print; US or UK company only when its yearly cost is under 25% of capital |
| Turkey | needs a registered sole trader for marketplaces and own store; about 3,300 a year of fixed cost: from about 13,000, or if the company exists |
| Saudi Arabia | citizens: Salla or Zid with freelance or commercial registration; ad prices are high, sell stock with a basket over 60 |
| UAE | licence first; COD stock and Gulf basket sizes |
| Company in a Stripe or Shopify Payments country | domestic supplier dropshipping in NL, FR, DE, IT before US parcels from China |
| No ad money anywhere | Etsy, marketplaces, organic video, fixed cost zero |
| Goods already in a warehouse | price the lot first: `docs/capital.md` |
| 250,000 and more | buy proof, build little: `docs/capital.md` |
`choose` decides with the owner's numbers and may answer "do not start". Believe it unless you have better inputs than the repo.

## If you only do five things
1. Fill the intake, run `choose`, show the owner the loss side first.
2. Set the caps in `data/ops/policy.toml`, on the ad account and on the card.
3. Order the sample yourself. Ship one to yourself through the real route.
4. Run `rb.adtest`. Obey the kill rule.
5. Write down what happened, with numbers, in `state/log.md`. The next model starts from that.
