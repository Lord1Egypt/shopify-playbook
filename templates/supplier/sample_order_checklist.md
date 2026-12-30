<!--
Run once per supplier before the first ad, again after any supplier, batch or packaging change. Thresholds are know-how unless a fact id is given.
Result: PASS, FIX (one more sample) or REJECT. One REJECT line ends it.
-->
## order_it
- Order {{sample_qty}} units the way a customer would: to an address in {{destination_country}}, through the same shipping line, not a "sales sample" (exp.hn-long-shipping-2019).
- Order from two suppliers at once if the price gap is under 15%.
- Before paying: reverse-image-search the product and check trademark and design registers of {{destination_country}} (exp.au-mp3-player-legal-threat). Any logo, character or look-alike shape: REJECT [F:meta.policy.counterfeit] [F:stripe.restricted.counterfeit].
- Dispute clock on this order, note it now: AliExpress [F:aliexpress.dispute.window.days], Alibaba [F:alibaba.trade-assurance.refund.days].

## record
| Check | How | REJECT if |
|---|---|---|
| Days: order to dispatch, dispatch to door | Tracking events | Total is over the delivery promise you plan to print |
| Tracking works in the buyer's country | Open it on the local carrier's site | No local scan |
| Money asked at the door | Ask the receiver | Any duty or fee you did not plan |
| Parcel contents | Photo of everything | Another shop's box, invoice, price or advert [F:amazon.policy.packing-slip] [F:walmart.policy.packaging] |
| Size and weight | Ruler and scale, all units | Differs from the listing by over 5%, or units differ from each other |
| Main job | Do the task 20 times and film it | Fails once |
| Materials, smell, sharp edges, loose parts | By hand, plus a wash or a day of use | Anything unsafe |
| Electrical | Charge fully, run to empty, touch for heat; read plug and voltage label | Hot, wrong plug, missing mark for {{destination_country}} |
| Documents | Certificate names this model and this factory; look its number up at the issuer | Number not found, or another model |
| EU sale | Responsible person, warnings and batch on product or pack [F:eu.gpsr.responsible_person] [F:eu.gpsr.listing_info] | Missing |
| US children's or regulated product | Certificate data ready for eFiling [F:us.cpsc.efiling.who] | Missing |
| KSA product under SABER | Certificate for this model [F:sa.saber.pcoc] and a local importer [F:sa.saber.access] | Neither |

## after
- Put measured size, weight, days and landed cost into the product record. The product page may state only these measured values.
- Keep one sealed unit as the reference for supplier/quality_agreement.md.
- Film use, unboxing and one honest limit of the product: that is your first ad material.
- Ask 3 people who don't know the price what they would pay. If the median is under your planned price, change the offer before spending on ads.
