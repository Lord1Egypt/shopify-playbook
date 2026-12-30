<!--
Run on every ad, caption, creator script and product page before it goes live. One "no" = rewrite, not "try and see": repeat violations restrict the whole account [F:meta.policy.account.integrity.repeat].
Policy pages change: re-read the live page if a fact here is over 90 days old. TikTok and Snapchat category lists (health, alcohol, finance) are NOT IN FACTS.
-->
## every_platform
1. Every factual sentence has a proof file (sample measurement, test report, invoice, screenshot). No proof: delete the sentence.
2. Ad price, discount, delivery and stock equal the page right now [F:google.merchant.unavailable.offers] [F:tiktok.policy.price.mismatch].
3. The page shows the same product, same claims, full cost, real dispatch country, real business name [F:meta.policy.review.landing] [F:google.merchant.hidden.costs] [F:google.ads.misrep.hiding].
4. No invented reviews, ratings, sales counts, "as seen in", expert or celebrity [F:us.ftc.fake_reviews.penalty] [F:uk.dmcc.fake_reviews] [F:meta.policy.celebrity.bait].
5. No countdown, "last pieces" or "today only" unless it is read live from the store and really ends [F:uk.dmcc.false_urgency].
6. "Was" price only if it is the lowest price of the last 30 days (EU) [F:eu.pricing.discount_30_days].
7. All footage, music and photos are ours or licensed in writing (avoid.copied-creatives). No logo, character or look-alike [F:meta.policy.counterfeit] [F:stripe.restricted.counterfeit].
8. No absolute words: best, 100%, never, always, guaranteed, miracle, permanent, risk-free.

## meta
| Don't | Write instead | Fact |
|---|---|---|
| "Suffering from back pain?", "Are you overweight?" | "Backrest with three height settings" | [F:meta.policy.personal.attributes] [F:meta.policy.personal.attributes.example] |
| "Cures", "treats", "detox", "burns fat" | What the object does, in measured terms | [F:meta.policy.health.claims.deceptive] |
| "Earn", "guaranteed results", "works for everyone" | The tested condition and the limit | [F:meta.policy.deceptive.claims] |
| Before and after for cosmetics | Texture, shade range, how to apply | [F:meta.policy.before.after.cosmetic] |
| Side-by-side weight loss | Nothing. Drop the angle | [F:meta.policy.weightloss.sidebyside] |
| Beauty or weight ads open to minors | Set minimum age 18 | [F:meta.policy.health.age18] |
| A new account after a rejection | Fix the ad, then appeal | [F:meta.policy.circumvention] [F:meta.policy.appeal] |

## tiktok
| Don't | Write instead | Fact |
|---|---|---|
| Any before and after comparison, even a tidy drawer | The product being used once, uncut | [F:tiktok.policy.before.after] |
| Promised effect ("clear skin in 7 days") | What is in it and how it is used | [F:tiktok.policy.exaggerated] |
| Swapping the landing page under a live ad | A new ad for the new page | [F:tiktok.suspension.landing.change] |
| AI-made or AI-voiced content without a label | Label it: caption, sticker or the platform's switch | [F:tiktok.ads.ai_disclosure] [F:tiktok.ads.ai_label_methods] [F:tiktok.ads.ai_voice_clone] |
| Product or colour that differs from the site | Film the unit you ship | [F:tiktok.policy.site.mismatch] |

## google_and_merchant_center
| Don't | Write instead | Fact |
|---|---|---|
| "Fast local shipping" for a parcel from abroad | Dispatch country and real days | [F:google.merchant.unavailable.offers] |
| Fees that show up at the last step | Total cost on the page and in the feed | [F:google.merchant.hidden.costs] |
| Missing address, invented office or company name | Legal name and real address | [F:google.ads.misrep.hiding] [F:google.ads.misrep.suspension] |

## payments_and_marketplaces
- Stripe: exaggerated claims, misleading testimonials and pressure upsells can close the payment account [F:stripe.restricted.claims]. Unsafe supplements or harmful claims [F:stripe.restricted.nutra]. Hidden trial pricing [F:stripe.restricted.deceptive].
- Etsy: own photos only [F:etsy.policy.photos]; name the production partner [F:etsy.policy.production-partner].

## by_country
| Market | Rule | Fact |
|---|---|---|
| Egypt | Misleading ad fine; contests need prior notice to the agency | [F:eg.penalty.misleading_ads.max] [F:eg.contest.notice] |
| Saudi Arabia | The ad is part of the contract; false claims banned; hire only creators with a Mawthooq licence | [F:sa.ads.binding] [F:sa.ads.false_claims] [F:sa.ads.mawthooq.business_duty] |
| UAE | Hired creators need the advertiser permit; own products on a personal account are exempt | [F:ae.ads.permit.scope] [F:ae.ads.permit.own_products] [F:ae.ads.permit.fine] |
| UK | Fake reviews and false urgency banned; fine up to a share of turnover | [F:uk.dmcc.fake_reviews] [F:uk.dmcc.false_urgency] [F:uk.dmcc.max_penalty_pct] |
| EU | Total price; 30-day reference price; safety contact on the offer | [F:eu.pricing.total_price] [F:eu.pricing.discount_30_days] [F:eu.gpsr.listing_info] |
| US | Shipping date in the ad binds you; review rule | [F:us.ftc.shipping_rule.default_days] [F:us.ftc.fake_reviews.penalty] |
| Australia | Misleading-claim rules reach reviews and overseas sellers | [F:au.consumer.reviews] [F:au.consumer.overseas_sellers] |
