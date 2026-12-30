# Marketing decision tables

For a model choosing and running marketing. Cards with set-up, kill and scale rules: `data/channels.toml` (`python3 -m playbook show channel.<id>`). Unproven ideas: `data/ideas.toml`. Money = USD of ad money a month. BE = break-even CPA from `python3 -m playbook unit <market> <model>`.

## 0. Gate: is paid traffic allowed at all?
| Check | Go | Otherwise |
|---|---|---|
| `unit`: share of stores that beat BE | >= 30%: test. 10% to 30%: bounded test, total cap = 3 x BE per product | < 10%: no ads. Raise price, bundle, change goods, or use the zero-money rows |
| Cash (not ad money) after the test | 35 days of cost left (tactic.finance.runway-35-days) | Zero-money rows only |
| Order event = real order, server and browser agree | within 0.6 to 1.2 (failure ads.tracking_broken) | Fix first |
| Page shows total price, delivery date, returns, real address | yes | Fix first: it is also the ad-account rule |

Beat share in the model, defaults: US dropship 11%, US print 18%, US high ticket 28%, US digital 38%; GB dropship 13%, GB domestic 22%; DE domestic 30%, DE own brand 41%; SA COD dropship 1%, SA COD stock 11%; AE COD stock 37%; EG COD stock 36%, EG COD dropship 22%; TR COD stock 77%, TR domestic 62%; IN COD stock 52%. At 500 of capital the feasibility study calls almost every one of these too small or a bounded test (`results/feasibility.csv`): 100 a month buys an answer about one product, not a business.

## 1. First channel by market, product and ad money

Codes: OV organic short video, PO Pinterest organic, SE SEO pages, GF Google free listings, AI assistants' feeds, CM communities, CR creator gifting or UGC, WL creator's post as ad, AF affiliate, LO local shops, B2 shops and offices, LV live, MK marketplace listing without ads, EA Etsy Ads, AZ Amazon ads, NN noon ads, TY Trendyol/Hepsiburada ads, PC price comparison, GS Google Shopping, PM Performance Max, TX Google text, ME Meta, WA click-to-WhatsApp, TT TikTok ads, TS TikTok Shop, SN Snapchat, PA Pinterest ads, YT Demand Gen, NA native, EM email flows, WO WhatsApp to opted-in buyers.
Section 0 overrides every cell. Read `A > B` as: run A, open B only when A's blended CPA is under BE or A failed its kill rule. `+` = together; a cell starting with `+` adds to the cell on its left. EM (or WO) starts with the first order everywhere it is lawful. Consumables may pay up to contribution x orders per buyer in 90 days, once measured on 50 own buyers (know-how). The product-to-channel choice is (know-how) built on the CPM, CPC, CPA and fee facts in the cards.

### US, UK, EU
| Product | 0 | 100 | 500 | 2k | 10k | 100k+ |
|---|---|---|---|---|---|---|
| Known demand | GF + MK > SE | GF + GS on 2 products | GS > PC (EU) | GS + AZ if FBA stock | GS + PM > ME | GS + PM + AZ + ME, holdouts each quarter |
| Impulse | OV > TS if resident | OV + CR (10 gifts) | WL of the best OV post > ME | ME > TT | ME + TT + CR monthly | ME + TT + YT + TS + AF |
| Niche design | MK (Etsy) + PO | MK + EA 2 a day | EA + PO > PA | PA or ME, broad audience | ME + PA + CR | ME + PA + YT + B2 |
| High ticket | SE + CM, phone line | hold: 100 buys about 25 US clicks | TX exact models, 1 brand | TX + GS | TX + GS + PC (EU) | TX + GS + PM + YT + B2 |
| Consumable | OV + CM > B2 | CR samples | MK or AZ on 1 item | AZ + ME, value = 90-day contribution | ME + AZ + AF, subscription test | all + retail and B2 |
| Local COD | not a normal model here: offer card and wallet, treat as impulse | same | same | same | same | same |

### Gulf (SA, AE, KW, QA)
| Product | 0 | 100 | 500 | 2k | 10k | 100k+ |
|---|---|---|---|---|---|---|
| Known demand | MK (Amazon, noon) + GF | AZ or NN on 1 item | GS (AE, SA) > AZ | GS + AZ + PC | GS + PM + AZ + NN | same + ME |
| Impulse | OV in Gulf dialect | OV + CR with licensed creators | SN (SA, KW) or ME (AE) | SN + TT > ME | SN + ME + TT | SN + ME + TT + YT + CR |
| Niche design | OV + CM | CR | ME > SN | ME + SN, gifts before Eid | + CR | + pop-up shops |
| High ticket | CM + orders by chat | hold | TX + WA | TX + WA + instalments | TX + GS + WA | + YT + showroom |
| Consumable | OV + LO | CR samples | WA > SN | SN + WO | ME + SN + AZ + WO | + retail |
| Local COD | OV + orders by chat | AE: WA on 1 item; SA: hold | AE, KW: WA + SN; SA only with own stock and BE over 15 | SN + ME, prepaid test beside COD | SN + ME + TT, own confirmation team | same, courier per lane |

### Egypt
| Product | 0 | 100 | 500 | 2k | 10k | 100k+ |
|---|---|---|---|---|---|---|
| Known demand | MK (Amazon.eg, Jumia) + CM | ME on 2 products | GS + ME | ME + GS + AZ | + NN, PM | + B2 |
| Impulse | OV + CM (Facebook groups) | ME, 6 products x 15 | ME + CR | ME + TT | ME + TT + SN | + YT, retail |
| Niche design | OV; export: MK (Etsy) digital files | ME | ME + CR | ME + export through MK | + Gulf stock | + Gulf ads |
| High ticket | CM + orders by chat | WA | WA + TX | WA + TX + instalments | + YT | + showroom |
| Consumable | OV + LO | CR samples + LO | ME, reorder by service message | ME + TT | + AZ, retail | + Gulf |
| Local COD | OV + orders by chat, zero fixed cost | ME, stocked item, 3 x BE = 15 each | ME + WA | ME + TT, confirm + courier by lane | + SN | + own hubs |

### Turkey
| Product | 0 | 100 | 500 | 2k | 10k | 100k+ |
|---|---|---|---|---|---|---|
| Known demand | MK (Trendyol, Hepsiburada) needs a company; else Amazon.com.tr individual | TY floor budgets + PC | TY + GS | GS + TY + PC | + PM, ME | + YT, own stores |
| Impulse | OV | ME on 3 products | ME + CR | ME + TT | + TY | + YT, export |
| Niche design | MK (Etsy, micro-export) + PO | EA 2 a day | EA + ME | ME + PA to US, EU | + B2 | + EU stock |
| High ticket | SE + MK | hold | TX + PC | TX + GS + instalments | + PM | + YT |
| Consumable | OV + MK | TY | ME + TY | ME + TY + EM after IYS | + AF | + retail |
| Local COD | OV + orders by chat | ME, 3 x BE = 42 | ME + WA | ME + TT | + TY | + own cargo contract |

### India (sell from India only through an Indian entity; cross-border parcels pay 30.98% [F:in.import.personal.duty_total])
| Product | 0 | 100 | 500 | 2k | 10k | 100k+ |
|---|---|---|---|---|---|---|
| Known demand | MK (Amazon.in, Flipkart, Meesho) | AZ | GS + AZ | GS + AZ + ME | + PM | + retail |
| Impulse | OV on Reels and Shorts | ME, 6 products x 14 | ME + CR | ME + YT | + AZ | + CR at scale |
| Niche design | OV + MK; export: Etsy | ME | ME + CR | ME + export | + B2 | + shops |
| High ticket | CM + orders by chat | hold | TX + WA | TX + GS + EMI | + YT | + stores |
| Consumable | OV + LO | CR samples | ME + MK | ME + AZ + WO | + quick-commerce listing | + retail |
| Local COD | OV + orders by chat | ME, 3 x BE = 14 | ME, prepaid nudge | ME + pin-code rules | + second courier | same |

## 2. Creative testing with small numbers
| Step | Rule |
|---|---|
| How many concepts | money for the test / (2 x BE). US dropship 500: 18 cells in theory; run 3 products x 3 concepts. Egypt COD 100: 10 cells. Under 3 cells: do not buy ads, test on organic video |
| Vary first | the idea: demonstration, problem, objection answered, comparison, full-cost breakdown, founder. Briefs: `templates/ads/briefs/` |
| Then | first 2 seconds of the winner (3 versions), then format, then person |
| Never first | button, colour, font, thumbnail border (tactic.test.skip-cosmetic: about 0%) |
| Source of clips | own phone and buyers' hands first; AI images may help (tactic.creative.genai-images) but show the real item; label AI scenes |
| Day 1 to 3 | faults only: page loads, event fires, price in ad = price on page |
| Early sort (not a verdict) | click rate needs volume: 2.51% to see +30% takes 7,760 impressions per version = 125 in the US, 14 in Egypt (`abtest 0.0251 0.3`) |
| Verdict on money | `adtest <spend> <orders> <BE> <median>` per product, not per ad. Kill P < 0.10, scale P >= 0.60 with 3+ orders |
| Page tests | 1.5% base, +20% needs 28,304 visitors per arm; +100% needs 1,534. Under 3,000 visitors a month change only big things, before and after, one at a time |

Fewest orders to go on / to scale, by spend in break-evens:
| Case (BE, median CPA) | 1 | 2 | 3 | 5 | 10 |
|---|---|---|---|---|---|
| US dropship (13.3, 38.3) | 1 / 3 | 2 / 5 | 3 / 6 | 4 / 8 | 8 / 13 |
| DE domestic (13.0, 20.7) | 0 / 3 | 1 / 4 | 2 / 5 | 3 / 7 | 7 / 12 |
| EG COD stock (4.8, 6.6) | 0 / 3 | 1 / 4 | 2 / 5 | 3 / 7 | 7 / 12 |
| TR COD stock (14.0, 7.3) | 0 / 3 | 0 / 3 | 0 / 3 | 2 / 6 | 6 / 11 |

## 3. Offer and conversion levers, by strength of evidence

Evidence grade is the registry's: A test or large data, B platform rule, C one seller, D opinion. Do them in this order; skip what does not fit.
| # | Lever | Evidence | Where |
|---|---|---|---|
| 1 | First 5 genuine reviews before scaling; keep critical ones | A: purchase likelihood +270% with 5 reviews (observed) | tactic.page.first-five-reviews, tactic.page.keep-bad-reviews |
| 2 | Total cost early: shipping, tax, COD fee on the product page | A: surveys, top reason to leave a cart | tactic.checkout.total-cost-early |
| 3 | Fewer fields, guest checkout | A | tactic.checkout.fewer-fields-guest |
| 4 | Fast mobile page | A: 0.1 s faster, +9.1% add to basket | tactic.page.mobile-speed |
| 5 | Instant pre-sale answers in the buyer's language | A | tactic.service.presale-ai-chat |
| 6 | One relevant add-on before checkout or after card payment | A: 8.7% take rate after purchase | tactic.upsell.pre-checkout-popup, tactic.upsell.post-purchase |
| 7 | Bundles of things bought together | A; one seller C | tactic.offer.bundle-co-viewed, exp.first-year-30k-bundles |
| 8 | Real delivery date you keep | A | tactic.page.delivery-date-promise |
| 9 | True low-stock count | A: +2.9% revenue per visitor | tactic.page.true-stock-pointer |
| 10 | Instalments on large baskets | A: baskets about 10% higher | tactic.checkout.instalments |
| 11 | Free-shipping threshold, never blanket | A | tactic.offer.threshold-not-blanket |
| 12 | Price test both ways on profit per visitor | C | tactic.price.test-down-too |
| COD | Prepaid share, address check, courier by lane, prepaid nudge after the order | A to D | `find cod --kind tactic` |

## 4. Retention
| Situation | Do | Limit |
|---|---|---|
| Any lawful email consent | flows before newsletters: welcome, cart at 24 h, delivery, review, win-back (tactic.retention.flows-before-campaigns, tactic.cart.reminder-late) | free up to 10,000 a month on Shopify [F:shopify.email.free.monthly] |
| Consumable | reminder at the measured reorder day; subscription only on true consumables (tactic.retention.subscription) | reminder without an offer = service message; with an offer = marketing |
| Egypt | marketing by email, SMS or WhatsApp needs a licence and consent [F:eg.pdpl.marketing_licence]: use order messages, inserts, own channel | fine up to 2m EGP [F:eg.pdpl.fine.marketing.max] |
| Saudi Arabia | opt-in, no existing-customer exception [F:sa.pdpl.marketing_consent] | 0.0662 a WhatsApp message |
| Turkey | IYS registration first [F:tr.iys.registration] | WhatsApp 0.0125, SMS 0.03 |
| US | email and SMS; WhatsApp marketing is blocked [F:whatsapp.marketing.us.blocked] | opt-out in 10 business days |
| Parcel | handwritten note; printed ones did nothing [F:insert.handwritten.repeat] | not on Amazon parcels for reviews or contact |
| Price of a message | send only if expected orders per message x contribution > price: 1.5% in Egypt, 1.2% in SA, 0.1% in TR | hold out half until proven |

## 5. Which number to trust
| Question | Trust | Not |
|---|---|---|
| Are we making money? | bank and courier cash - goods - all ad money; blended CPA = all ad money / all delivered orders | platform ROAS |
| COD orders | delivered orders after the parcels close | placed orders |
| Is this product alive? | `adtest` | 2-day ROAS |
| Which channel to raise? | change in total orders when it is raised or paused | sum of channel reports (they overlap) |
| TikTok | test period + 9 days | same-week last click |
| Brand search, remarketing, coupon affiliates | assume near zero extra until a pause test says otherwise | their ROAS |

Pause test for small budgets (derived: orders needed = 7.84 x (2 + x) / x^2, two-sided 5%, power 80%, Poisson orders; pause the channel in half of the weeks or regions, chosen by coin, no other change):
| If the channel really adds this over the rest | Orders needed in the OFF half |
|---|---|
| +100% (doubles sales) | 24 |
| +50% | 79 |
| +20% | 432 |
Under 24 orders a month: no holdout, use one channel at a time and look at total orders. Google's own experiment starts at 5,000 [F:google.lift.min]; Meta lift with 10% to 20% held out [F:meta.lift.holdout.advice] fits 10k a month or more.

## 6. Keep accounts alive
| Rule | Why |
|---|---|
| One business identity, one account per platform, real address and phone; two admins; a card with room for 3 days x 1.25 of the cap | failures ads.account_ban, ads.billing_failure |
| Freeze page, price and product while an ad runs; change = pause, edit, new review | [F:tiktok.suspension.landing.change] |
| Claims only from a file of proof; no before/after, no "you have X", no invented discount | [F:meta.policy.personal.attributes] [F:tiktok.policy.before.after] |
| Ship on the promised day, tracking uploaded, refunds inside a day; ads stop when stock covers under 3 days | failure customers.late_silence |
| Second channel spending before peak season; own list or channel as a third | exp.honey-gifts-ad-ban-error |
| Agent: read, pause, lower alone; activate, raise, send, publish with approval | `data/ops/policy.toml` |
| Restricted? Stop edits, one appeal with papers, move money to the other channel | never a new account |

## 7. Never
| Never | Record |
|---|---|
| Fake, bought, imported or hidden reviews; rewards for five stars | avoid.fake-reviews [F:us.ftc.fake_reviews.penalty] |
| New, rented or borrowed account after a ban | avoid.new-account-after-ban, avoid.bought-accounts |
| Messages to people who did not opt in; bought lists; scraped numbers | avoid.whatsapp-cold-blast |
| Fake timer, fake stock, false "was" price, hidden fee or hidden delivery time | avoid.fake-countdown, avoid.false-was-price, avoid.hidden-fees, avoid.long-shipping-hidden |
| Cloaking, copied videos, rival's name in the ad, replicas | avoid.cloaking, avoid.copied-creatives, avoid.rival-trademark-in-ad, avoid.counterfeit-lookalikes |
| Creators without disclosure or the local licence | [F:us.ftc.endorsement.free-product] [F:ae.ads.permit.scope] [F:sa.ads.mawthooq.business_duty] |
