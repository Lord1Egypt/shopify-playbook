<!--
Messages for a week when money is tight or held. Run `python3 -m playbook cash state/cash.toml` first: every date and amount below comes from it.
Promise only what the case "held money never comes" can pay. One reply to a gateway, complete: papers can keep a payout waiting [F:shopify.payments.terms.info_hold].
-->
## supplier_split_payment
Hello {{contact_name}}, we want {{order_qty}} pieces of {{product_name}} in two lots. We pay {{first_payment}} today for {{first_lot_qty}} pieces that arrive before {{first_arrival_date}}, and {{second_payment}} on {{second_payment_date}} for the rest. Please confirm in writing: unit price {{quoted_price}}, both delivery dates, and the invoice.

## supplier_ask_terms
Hello {{contact_name}}, we have paid every order on time since {{first_order_date}}. From this order on we ask for {{credit_days}} days to pay on half of the amount. If that is not possible, what volume or history would you need to see?

## supplier_late_payment
Hello {{contact_name}}, our payment of {{amount_due}} will arrive on {{new_payment_date}}, not on {{due_date}}: our card processor is holding payouts. We are telling you today so you can plan. Your open orders for our customers are paid and not affected.

## gateway_hold_reply
Merchant account {{merchant_id}}. Payouts have been on hold since {{hold_start_date}}. Attached in one file: company registration, identity of the owner, supplier invoices for the last {{invoice_period}}, refund policy, and tracking numbers for all open orders. Please answer in writing: 1) the reason for the hold, 2) the amount held, 3) the release date, 4) any document still missing.

## gateway_hold_followup
Merchant account {{merchant_id}}, case {{case_number}}. We sent all documents on {{sent_date}}. {{delivered_share}} of the open orders now show delivery. Please confirm the release date or name the step that is still open.

## courier_cash_late
Hello {{contact_name}}, cash for {{parcel_count}} delivered parcels, {{amount_due}} in total, was due on {{due_date}}. The list with tracking numbers is attached. Please transfer it by {{new_payment_date}} or tell us which parcels you dispute. Until then new parcels go to another courier.
