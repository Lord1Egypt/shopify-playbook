# Product and supplier: from no idea to 3 candidates with samples ordered

Records: `data/sources.toml` (where to look, what is allowed), `data/product_score.toml` (rules, weights, documents), `data/product.example.toml` (fields),
`playbook/product.py` (`main_product`, `score`, `score_supplier`, `log_rejections`). Numbers without a fact id are know-how or hypotheses, labelled in the TOML.
Facts are cited as [F:id]; print one with `python3 -m playbook show <id>`.

## 0. Before looking for products
1. `python3 -m playbook choose state/intake.toml` gives market, model and money. No option there: stop, a product can't fix it.
2. `python3 -m playbook find <word> --kind candidate` and `--kind rejected`: products already looked at, section 1b.
3. `python3 -m playbook unit <MARKET> <model> --set model.base_price=.. model.goods=..`: learn the price band that can pay for ads before you meet a product you like.

## 1. Ideas (target 30, one afternoon, 0 USD)
Take ideas from complaints and searches, not from "winning product" lists: those are what 1,000 others test the same week.
| Order | Source | Query | Keep if |
|---|---|---|---|
| 1 | `src.marketplace-pages`, by hand | Best-seller list of 3 categories in the target country, then reviews of 3 stars or less | One complaint repeats and a factory can fix it |
| 2 | `src.amazon-opportunity` or `src.google-merchant`, if the owner has the account | Niches with growing searches; best sellers with rising demand | Click share is not held by one brand |
| 3 | `src.google-trends` | 5 years, target country, local spelling, with an anchor term you know | Flat or rising, not one spike |
| 4 | `src.tiktok-creative-center`, `src.meta-ad-library` | Category, country, oldest ad still running | Someone has paid for it for 30 days or more |
| 5 | `src.youtube`, `src.reddit` by hand | "worth it", "broke", "alternative" | Buyers name what is missing |
| 6 | `src.comtrade`, `src.census-trade` | Imports of the HS code, 3 years | Only before a bulk order |

Reading rules. `automated = "no"` in `data/sources.toml` means one page at a time, by the owner or by an agent opening a single allowed page.
- Fetch robots.txt first; if it can't be reached, treat the site as closed [F:robots.rfc9309.unreachable]. It is not permission either [F:robots.rfc9309.not_permission].
- Shopify stores: open product pages; don't collect products.json, it stays under the API Terms [F:shopify.storefront.products_json] [F:shopify.api_terms.data_collection].
- eBay API: no average selling prices [F:ebay.api.avg_price_banned]. Etsy API: no research use [F:etsy.api.analytics_ban]. Trustpilot, 1688 and WIPO: no bots [F:trustpilot.terms.automation] [F:1688.terms.automation] [F:wipo.branddb.automation].
- Google Trends website numbers from two queries can't be joined; only the alpha API is consistently scaled [F:trends.api.scaling] [F:googletrends.api.status].
- Meta's API shows commercial ads only if they reached the EU [F:meta.adlibrary.non_eu]; for other markets read the website.
- YouTube: 100 searches a day [F:youtube.api.search_calls]; delete statistics within 30 days [F:youtube.api.storage_days].

## 1b. The shelf: 93 products somebody already looked at
`python3 -m playbook find <word> --kind candidate`, `show <id>` (computes break-even, ad cost and test money now), `find <word> --kind rejected` for what failed and what would reopen it. File `data/candidates.toml`, prices of 2026-12-30: Egypt, Saudi Arabia, UAE, Turkey, prints and files for the US, UK and Germany.
What the round taught:
- An open wholesale price is mostly no wholesale price. Of 88 pairs with a goods cost 69 were over 0.45 of the lowest shop price before tax, 22 at or over it; the middle was 0.63. Boards and web shops "for traders" sell to the public at marketplace level. The price that pays comes from the maker, a full carton or a written quote.
- A cheap single item cannot pay a parcel. Tablets, sharpeners, brushes passed on goods share (0.23 to 0.41) and lose on every order under about 5 USD. They belong inside a bigger order.
- 16 passed the share; 9 of them also pay the ads of a typical new listing at the middle shop price (`show` computes it). Eight are sets, pairs or gifts of 11 to 34 USD at the lowest price: `eg.cand.cabinet-locks-20`, `eg.cand.diffuser-pair`, `eg.cand.tailor-scissors-pair` (only at the middle price), `eg.cand.snack-tray-pair`, `tr.cand.journal-quill-box`, `tr.cand.quill-seal-set`, `tr.cand.flower-wall-panels`, `tr.cand.first-home-box`. The ninth, the German file `de.cand.euer-excel-bundle`, only just.
- Six of those nine prices are the reader's own sum of single pieces (`price_basis = "guess"`): no shop asks them for the set. The first thing to test is whether anybody pays the sum.
- What passed is not sampled, not checked for rights, and one wholesale board stands behind the Egyptian rows. Before money: read both pages again, ask whether VAT is inside, one sample, `legal <country> --goods`.
Your own finds go into `state/candidates.toml` (section 2), not here. A row for this shelf: fields and lint in `playbook/records.py` (`CANDIDATE`, `REJECTED`).

## 2. Cut 30 to 10 (one hour, 0 USD)
Write one `[product.<id>]` table per idea and market in `state/candidates.toml`, then:
`python3 -m playbook product state/candidates.toml`
Fill first: `market, model, price_usd, goods_usd, flags, price_high_usd`. That is enough to see blockers and `price_needed_usd`.
Price is what live sellers get, not what you hope for. Goods cost: `python3 -m playbook find price <item>`, then a wholesale listing at your quantity.

Kill at once:
| Kill if | Source |
|---|---|
| Class in `[refuse]`, or needs papers nobody will show | `data/product_score.toml` |
| Logo, character or shape of someone else | avoid.counterfeit-lookalikes; up to 200,000 USD per mark in the US [F:us.ip.counterfeit.damages_standard_max] |
| Price needed for 0.8 x expected CPA is above the dearest live seller | failure product.thin_margin |
| Interest over 40% under its peak, season excluded | tactic.product.search-demand |
| 5 or more sellers on the same picture, one 20% cheaper, and you have no difference | failure product.copied |
| Same type recalled for a fault your version shares | failure product.unsafe; `src.cpsc-recalls`, `src.safety-gate`, `src.uk-recalls` |
| COD market: contribution negative at the top of the category's refusal range | tactic.cod.refusal-by-category |

## 3. Cut 10 to 5 (one day, 0 USD)
Work down the `missing` list the scorer prints; it is ordered with fields that hold the verdict first.
1. Law: match `flags` with the table in section 6. A class with no rule for the market stops the verdict until you read that authority and add the fact.
2. Rights: `src.uspto`, `src.euipo-tmview`, `src.wipo-brand` by hand for name, logo and shape; reverse image search. A database search is one step, not a clearance [F:uspto.search.scope].
3. Demand: Keyword Planner needs an Ads account with billing entered: owner's step [F:keyword_planner.access]. Goods sold by video may have no searches: use `longest_ad_days` or paid pre-orders (tactic.product.preorder).
4. Difference: 200 bad reviews, one complaint of 15% or more that your version does not have (tactic.product.mine-reviews).
5. Duty: `src.usitc-hts`, `src.taric`, `src.uk-tariff`; put it in `duty_rate`. Never take the duty from the supplier.

Read the result in this order: `blockers`, `reasons_to_reject`, `economics`, `missing`, `ranking`. The score is a range from guessed weights.
Use it to choose what to sample first, never to justify a purchase. `maximum_loss_usd` is what the owner approves.

## 4. Suppliers for the best 5 (one week, 0 USD)
| Step | Do | Template | Stop if |
|---|---|---|---|
| 0 | Pick from the cards first: `python3 -m playbook suppliers --into <country> --max-share 0.65`, then `show <id>` for terms, returns, connection and first step | none | A card's `avoid_when` fits you |
| 1 | Same message to 5 suppliers per product, same day | `supplier.first_message.en`, `supplier.first_message.zh`, `supplier.first_message.tr`, `supplier.first_message.ar-eg`; to a brand or maker with its own dealers: `supplier.dealer_application.<language>` | No answer after one reminder |
| 2 | One column per quote, same quantity and trade term | `supplier.quote_comparison` | Won't state weight or terms |
| 3 | Licence: number in the official register, active, scope covers the product; name = invoice = bank account | `src.national-registers`, `src.companies-house` | Any mismatch, personal account, or a changed bank |
| 4 | Papers for this exact model; look each number up at the issuer | section 6 | Other model, other factory, or not found |
| 5 | Landed cost, not unit price | `python3 -m playbook landed <file>` | Over your maximum from `economics` |
| 6 | Samples from two suppliers, 2 or 3 units, through the customer's own line | `supplier.sample_checklist` | One REJECT line |
| 7 | Written terms before any lot | `supplier.quality_agreement` | Refuses inspection or fault terms |

- Pay inside the platform's protected order; Trade Assurance costs the buyer nothing [F:alibaba.trade-assurance.cost]. Claim days start at delivery [F:alibaba.trade-assurance.refund.days] [F:aliexpress.dispute.window.days].
- An agent's "free" service hides a markup [F:agent.fee.free-model.hidden]: ask for the factory invoice.
- `score_supplier` prints `defect_rate_could_be_up_to`: 3 clean samples still fit a 63% defect rate, 59 clean units a 5% one. Samples prove the model, inspection proves the lot [F:inspection.cn.man-day.low].
- Deposit at most 10% and first lot at most 20% of capital. Second supplier sampled before the first ad (exp.baby-shoes-supplier-theft-recovered).
- Buying the sample is a payment: owner's yes with item, supplier, total and address (`place_supplier_order` in `data/ops/policy.toml`).

## 5. Done when
Three products have verdict `order samples`, no blocker, five quotes each, two sample orders approved by the owner, and dispute dates noted. After the parcels arrive,
fill `sample_*` fields and run again. Only `bounded paid test` may get ads, up to `test.ads_usd`, judged with `python3 -m playbook adtest`.
Fewer than three after 30 ideas: report that, change category or market, and don't lower the thresholds.

## 6. Papers by product class
"Importer" = you, if goods are shipped in for you (parcel or stock). Bought from a local dealer: ask for the dealer's invoice and the importer's papers.
"No rule here" = nobody has read it yet: unknown, not free. The machine copy is the `[[document]]` table; a paper counts only if it names your model.

| Class | US | UK | EU |
|---|---|---|---|
| Any product | No rule here | Northern Ireland needs a responsible operator [F:uk.ni.gpsr.reo] | Responsible person in the EU, on the listing too [F:eu.gpsr.responsible_person] [F:eu.gpsr.listing_info] |
| Toys, children | Certificate issued by the importer after an accepted lab's test, filed at import [F:us.toys.cpc.issuer] [F:us.cpsc.efiling.who] | CE or UKCA declaration [F:uk.ce.recognition] | CE declaration [F:eu.ce.importer_docs]; new rules in 2030 [F:eu.toys.new_regulation.start] |
| Electrics | FCC if it emits radio frequency [F:us.fcc.authorization] | CE or UKCA [F:uk.ce.recognition] | CE [F:eu.ce.importer_docs]; Germany: registration and representative first [F:de.weee.registration] [F:de.weee.authorised_rep], fine up to 100,000 EUR [F:de.weee.fine] |
| Bluetooth, Wi-Fi | FCC certification [F:us.fcc.authorization] | CE or UKCA [F:uk.ce.recognition] | CE [F:eu.ce.importer_docs] |
| Lithium battery | UN 38.3 test summary [F:us.battery.test_summary] | same test summary | same test summary |
| Button cell | Locked compartment, warnings, certificate [F:us.button_cell.compartment] | No rule here | No rule here |
| Cosmetics | Factory registered, product listed [F:us.cosmetics.facility_registration] [F:us.cosmetics.product_listing] | UK responsible person, safety assessment, notification [F:uk.cosmetics.responsible_person] [F:uk.cosmetics.safety_assessment] [F:uk.cosmetics.scpn] | EU responsible person, safety report, notification [F:eu.cosmetics.responsible_person] [F:eu.cosmetics.safety_report] [F:eu.cosmetics.cpnp] |
| Food, supplements | Facility registration, prior notice [F:us.food.facility_registration] [F:us.food.prior_notice] | Register 28 days before trading [F:uk.food.registration_days] | Seller is liable [F:eu.food.supplement_seller_duty]; national notices not read |
| Medical, or a medical claim | Registration; 510(k) by class [F:us.medical.registration] [F:us.medical.premarket] | MHRA, UK responsible person [F:uk.medical.mhra] [F:uk.medical.responsible_person] | Authorised representative, EUDAMED [F:eu.medical.authorised_rep] [F:eu.medical.eudamed] |
| Touches food | No rule here | No rule here | Maker's declaration for the item, finish included [K]; polyamide or melamine from China: declaration and lab report per consignment [F:eu.foodcontact.china_declaration] |
| Wood | No rule here | No rule here | Deforestation rule: importer files species, country and plot; start dates for small firms not read here [K]. French and German rules on wood that touches food: a gap |

| Class | Gulf | Egypt | Turkey |
|---|---|---|---|
| Any product | Saudi Arabia: SABER if on the list, through a local importer [F:sa.saber.pcoc] [F:sa.saber.shipment_cert] [F:sa.saber.access] | Listed goods: factory registered with GOEIC [F:eg.goeic.factory_registration]; Arabic label before import [F:eg.label.arabic] [F:eg.label.no_later] | Consumer goods pass TAREKS checks [F:tr.tareks.consumer_goods] |
| Toys, children | Gulf type certificate and G mark [F:gcc.gmark.toys]; Dubai: Montaji [F:ae.montaji.registration] | On the GOEIC list | Import inspection [F:tr.import.toys_inspection] |
| Electrics | 13 listed categories: Gulf type certificate [F:gcc.gmark.low_voltage]; UAE: ECAS [F:ae.ecas.regulated] | On the GOEIC list | TSE inspection [F:tr.import.electrical_tse] |
| Bluetooth, Wi-Fi | Saudi Arabia: SABER [F:sa.saber.pcoc]; telecom approval: no rule here | NTRA approval for communication devices [F:eg.import.phones.ntra] | No rule here |
| Lithium battery | same test summary | same test summary | Import inspection [F:tr.import.batteries_inspection] |
| Cosmetics | Saudi Arabia: SFDA listing by the maker or its agent [F:sa.cosmetics.listing] [F:sa.cosmetics.listing_applicant]; Dubai: Montaji [F:ae.montaji.registration] | Drug Authority import approval [F:eg.cosmetics.import_docs] | Local responsible person, notification [F:tr.cosmetics.responsible_person] [F:tr.cosmetics.notification] |
| Food, supplements | Saudi Arabia: importer and product registered [F:sa.food.product_registration]; Dubai supplements: Montaji | NFSA importer licence; supplements registered, up to 60 days [F:eg.food.importer_licence] [F:eg.food.supplement_registration] [F:eg.food.registration_days] | No rule here |
| Medical, or a medical claim | Saudi Arabia: marketing authorization [F:sa.medical.mda] | Registration, local representative [F:eg.medical.eda] [F:eg.medical.local_rep] | Import inspection [F:tr.import.medical_inspection] |
| Touches food | No rule here | No rule here | No rule here |

First product: prefer goods with `flags = []`. In 2026 the Turkish ministry reported 81% unsafe items among those it tested from foreign sites [F:tr.import.unsafe_share].
A posture belt or massager with a health claim is a medical question, and payment and ad platforms act on such claims too [F:stripe.restricted.nutra] [F:meta.policy.health.claims.deceptive].

## 7. Log every rejection
`python3 -c 'from playbook import product as p; print(p.log_rejections(p.main_product("state/candidates.toml")["ranked"]))'`
appends blocked and rejected items to `data/rejected_products.toml` (created on first use, commit it) with market, reasons, `retry_only_if` and date.
- One row per name and market. `main_product` puts an old rejection at the top of `notes`; retry only when its condition changed, and say which.
- Products that die later (sample failed, ad test killed) are logged too: add a `[[rejected]]` row by hand with the same keys, spend and orders in `reasons`.
- No supplier contacts, customer data or copied reviews in the log. After 20 rows compare scores with results and correct `data/product_score.toml`.
