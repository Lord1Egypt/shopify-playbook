<!--
For an owner who already holds goods and sells them by the lot or to shops. Decide with `python3 -m playbook stock` first; docs/capital.md, "The owner already holds goods".
Order: request_bid to three more traders -> hold_offer to the best -> low_bid_reply or refuse -> handover_receipt. small_lot_offer and sample_note are for shops.
1. No proof of origin or no right to sell the brand: send nothing. Tell every known fault and the expiry date in the first message; a trader who finds it at pickup cuts the price.
2. Never mention another bid, buyer or deadline that doesn't exist in writing.
3. Write by hand to businesses that trade in this category, one by one, one follow-up. No bought lists, no bulk sending (avoid.whatsapp-cold-blast, tactic.b2b.permission-mail). A "no" ends it.
4. Goods leave after the money shows in the owner's own account or the cash is counted. A transfer screenshot is not payment. Never accept an overpayment "to send back".
5. Accepting a bid, a price and the handover are the owner's: ask with approvals first. The owner signs, not you.
NOT IN FACTS (know-how, accountant or lawyer confirms): invoice and tax on a stock sale, transport papers, export papers, warranty between businesses, any "sold as is" wording.
-->
## request_bid
Subject: Stock for sale: {{lot_qty}} units of {{product_name}}, bids until {{decision_date}}
Hello {{buyer_name}},
This is {{agent_name}} writing for {{seller_name}}. We are selling one lot:
Goods: {{lot_description}}
Units: {{lot_qty}}, counted on {{count_date}}
Condition: {{goods_condition}}
Papers: {{origin_papers}}
Location: {{lot_location}}
Photos: {{lot_photos_url}}
If this suits you, please answer in writing:
1. Your price for the whole lot, or for a part of it (which part?).
2. How long the price stands.
3. How and when you pay. We release goods after payment.
4. Who loads and transports.
You can inspect and count before you pay. We ask several buyers the same questions and answer everyone on {{decision_date}}.

## hold_offer
Hello {{buyer_name}}, thank you for looking at the goods. We noted your offer: {{bid_price}} for {{lot_qty}} units of {{product_name}}.
Before we decide, please confirm in writing here:
1. The price is for the lot as you saw it, with no deduction at pickup if the count is right.
2. The offer stands until {{hold_until}}.
3. Payment by {{trade_payment_method}}, before the goods leave.
4. Loading and transport are on: {{transport_side}}.
We are collecting other offers until then, and you will have our answer by {{hold_until}}, yes or no. Nothing is sold until we confirm in writing.

## small_lot_offer
Subject: {{product_name}} for your shop, from {{min_qty}} units
Hello {{buyer_name}},
{{agent_name}} here for {{seller_name}}. We have {{product_name}} in stock in {{lot_location}} and supply shops directly. {{contact_reason}}
Prices per unit:
{{price_list}}
{{trade_tax_note}}
Smallest order: {{min_qty}} units.
Condition: {{goods_condition}}
Payment: {{trade_payment_method}}, before we hand over or ship. Dispatch within {{dispatch_days}} working days after payment.
Delivery: {{trade_delivery_terms}}
Prices are valid until {{price_valid_until}}, as long as we have stock.
Would you like a sample first, or photos and measurements? If it isn't for you, one word is enough and we won't write again.

## low_bid_reply
Hello {{buyer_name}}, thank you for the offer of {{bid_price}}. We can't sell at that price. {{counter_reason}}
Our price for {{lot_qty}} units is {{counter_price}}, paid before the goods leave.
If your budget is fixed, tell us how many units you would take for it and we will look at a smaller lot. Our price stands until {{price_valid_until}}.

## refuse
Hello {{buyer_name}}, thank you for your time and for the offer of {{bid_price}}. We won't be going ahead with it: {{decline_reason}}. If anything changes on our side, may we contact you again? If you'd rather not, just say so.

## handover_receipt
**Goods handover receipt no. {{receipt_number}}**
Date and place: {{handover_date}}, {{handover_place}}
Seller: {{seller_name}}
Buyer: {{buyer_name}}
| | |
|---|---|
| Goods | {{lot_description}} |
| Units handed over | {{handed_qty}} |
| Cartons | {{carton_count}} |
| Condition | {{goods_condition}} |
| Agreed price | {{agreed_price}} |
| Paid | {{paid_amount}}, by {{trade_payment_method}}, reference {{payment_reference}} |
| Still due | {{balance_due}} |
| Invoice | {{invoice_number}} |

The buyer inspected and counted the goods before signing. Differences found at handover: {{handover_differences}}
What we agreed for claims after today: {{after_handover_terms}}
Two copies, one for each side.
Seller, name and signature: ____________________
Buyer, name and signature: ____________________

## sample_note
**Sample: {{product_name}}**
For {{buyer_name}}, from {{seller_name}}, {{sample_date}}
This is {{sample_qty}} from the stock you would receive, not a specially made piece.
Condition: {{goods_condition}}
Size and weight, measured by us: {{dimensions}}, {{weight}}
Price from {{min_qty}} units: {{unit_price}} each, valid until {{price_valid_until}}. {{trade_tax_note}}
Sample cost: {{sample_terms}}
Test it, show it to your customers, and tell us what doesn't work for you. To order or to return it: {{agent_name}}, {{support_whatsapp}}.
