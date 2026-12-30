<!--
Internal pack plus one letter to the bank. File early: the deadline is short [F:shopify.chargeback.respond.days] and the decision slow [F:shopify.chargeback.resolve.days].
Reason-by-reason lists are know-how; the processor's dispute screen names the fields it accepts and wins over this list.
-->
## decide
1. Refund instead of fighting when the buyer is right, when proof of delivery is missing, or when the fees exceed the order value. Example fees: [F:shopify.chargeback.fee.us], Stripe US [F:stripe.dispute.fee.us] plus [F:stripe.dispute.counter.us] to respond, PayPal [F:paypal.chargeback.other].
2. A refund sent after the chargeback opened does not close it. Never refund and lose the dispute as well: check the state first (know-how).
3. Count every dispute, won or lost: card-scheme limits use count and ratio [F:visa.vamp.formula] [F:mastercard.ecm.both].

## evidence_always
- Order record: number, date and time, items, amount, currency.
- Product page as it was on the order date (dated screenshot): price, delivery dates, returns.
- Policy text accepted at checkout, and how it was accepted.
- Order confirmation and shipping message, with time sent and delivered.
- Full message thread with the buyer. Cut nothing that hurts you; a gap is worse.
- Refunds already made, with reference.

## evidence_by_reason
| Reason | Add this |
|---|---|
| Not received | Carrier name, tracking number, delivery scan with city and date, signature or photo; the promised date next to the real date |
| Not as described or faulty | Product page, photos of the shipped batch, your replacement or refund offer and the buyer's answer |
| Unauthorised | Address check and card-code result, 3-D Secure result, IP country, earlier undisputed orders by the same buyer, delivery to the billing address |
| Credit not processed | Refund reference and date, or the return policy and proof that nothing came back |
| Duplicate | Two order records with different items or times, or the refund of the second charge |
| Cancelled subscription | Sign-up screen with price and interval, reminder messages, cancellation log |

## never_send
Full card numbers, identity documents of the buyer, edited screenshots, or messages written after the fact.

## letter
Re: dispute {{dispute_id}}, order {{order_number}}, {{order_total}}, {{order_date}}

The cardholder's stated reason is "{{dispute_reason}}". The records show otherwise:

1. On {{order_date}} the buyer ordered {{items}} from {{store_url}} and accepted the delivery and return terms shown in Exhibit A.
2. {{courier_name}} delivered the parcel on {{delivered_date}} to the address the buyer entered. Tracking {{tracking_number}}, Exhibit B.
3. The buyer {{buyer_contact_summary}}, Exhibit C.

We ask that the charge be upheld. Every exhibit is an unedited copy from our records.

{{legal_name}}, {{support_email}}
