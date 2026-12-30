# Plans by weeks

For the model that turns an answer of `choose` into dates. Four usual owners. Take the money lines from the owner's own `choose` run: figures here are places for them, not sums to copy.
Hours are guesses [K]: write the real ones into `state/log.md` from week 1 and correct the plan. "You" = the model, "owner" = the person.
A gate that is not passed stops the plan at that week: no later line starts.

## A. No store yet, cash on delivery with a supplier network or a small lot
| Week | Work | Who, hours | Money | Gate |
|---|---|---|---|---|
| 1 | `rb.intake`: `choose`, the `win` line, `legal <country>`; ask five suppliers for the goods cost that `win` needs, VAT inside or not | you; owner 3 h | 0 | one written price at or under it, papers named. None: stop here, nothing is lost |
| 2 | `rb.supplier` steps 2 to 4: samples of two products. Two couriers' written offers | owner 4 h | samples, 20 to 150 | sample passes; refusal price known |
| 3 | `rb.open-store`, `rb.product`: one page, test order, returned once | you; owner 5 h | one month of plan | money came back; delivery days true |
| 4 to 5 | `rb.adtest`: one or two products at once. Rerun `choose` with the real price and goods cost first | owner 1 h a day for calls | `ads_per_product_usd` each, never over the stop | `adtest` says scale, or drop |
| 6 to 8 | next products until `products_affordable_now` is used up, or a winner: `rb.cod` ledger, 30 delivered orders | owner 1 to 2 h a day | rest of the stop | cost per order on delivered orders: 70% of break-even or less `rb.scale`, up to 80% keep it running, over it `rb.close` |

## B. A shop that already sells on a marketplace
| Week | Work | Who, hours | Money | Gate |
|---|---|---|---|---|
| 1 | `rb.next` step 1a: settlement file into rows, `calibrate --counts`, `floor` | you; owner 2 h | 0 | contribution per item known, every item under zero named |
| 2 | end or reprice the losing items; `cash state/cash.toml` | owner signs prices | 0 | lowest day of 90 above zero |
| 3 to 4 | ads by item, last 7 days: lower 30% over 80% of break-even, pause over 130% or when the item is under zero, raise 30% at 70% or less | you prepare, owner clicks, 20 min a day | the ad money it spends today, no more | contribution in money rises two weeks in a row |
| 5 to 8 | one line of the table in `rb.next`: second item, own store, or a second marketplace | owner 5 h a week | profit of the last three months at most | the number in the column "Keep if" |

## C. A maker outside the EU who wants EU buyers
| Week | Work | Who, hours | Money | Gate |
|---|---|---|---|---|
| 1 | `legal FR --goods "<words>" --seller <home>`, customs code, trade price from cost upwards | you; owner 3 h | 0 | trade price under half of the shop price there and above cost, post and packing |
| 2 | list of 20 importers and shops found by hand; `export_offer.<fr/de/en>` one by one | you prepare, owner sends 3 h | 0 | 5 answers by week 4 |
| 3 to 4 | samples to those who answer, ten at most; two lab or safety quotes in writing | owner 4 h | samples and post, quoted first | two shops say yes in writing with a quantity. None by week 6: other product or price |
| 5 to 6 | papers of `rb.export` step 2 or the migration test, for one product | owner signs | the quotes of week 4 | papers in hand before the parcel leaves |
| 7 to 8 | first parcel, paid before it leaves or half and half | owner 4 h | freight, duty by the buyer | invoice paid, clearance paper filed |

## D. No money, or paid work first
| Week | Work | Who, hours | Money | Gate |
|---|---|---|---|---|
| 1 | plan 0 in `docs/capital.md`: one offer from `templates/service/`, 20 written answers to people who ask for such work | owner 8 h | 0 | 3 real talks |
| 2 to 3 | deliver the first job paid in advance; one own file or design from it | owner 10 h a week | 0 | money in the bank |
| 4 | listing test with part of that money (`etsy <price> <cost>`, `organic`) | you; owner 4 h | set-up fee of the place | the visit rule of `listing_tests` |
| 5 to 8 | repeat what was paid for; no ads | owner 10 h a week | 0 | 20 paid orders from strangers, then plan A with money that may be lost |
