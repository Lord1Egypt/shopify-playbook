<!--
Send to 5 or more suppliers with the same wording so answers compare. Put answers straight into supplier/quote_comparison.csv.
Keep talk and payment on the platform: payment elsewhere removes its cover [F:alibaba.trade-assurance.cost]. Never share your store URL or sales figures yet (know-how).
EU buyers: a supplier without a responsible person in the EU can't be used there [F:eu.gpsr.responsible_person].
-->
## first_message
Subject: Quote request: {{product_name}}, {{first_order_qty}} units to {{destination_country}}

Hello,

We are looking for a long-term supplier for {{product_name}}. Reference: {{reference_link}}. Please quote and answer each point by number.

1. Are you the factory or a trading company? Which city?
2. Unit price for {{first_order_qty}}, {{second_qty}} and {{third_qty}} units, and the trade term (EXW, FOB or DDP).
3. Minimum order: per model, or per colour and size?
4. Material, size, net weight, and packed size and weight per unit.
5. Production time after deposit, and how many units you have in stock today.
6. Certificates and test reports for {{destination_country}}: {{required_certificates}}. Please send copies that name this model.
7. Can you ship single parcels to customers with no price list, supplier name or advertising inside? Time from order to tracking number?
8. Shipping cost and days to {{destination_country}} for one unit and for {{first_order_qty}} units. Are duty and tax included?
9. What do you do about faulty or missing units, and within how many days must we report them?
10. Payment terms.
11. Sample price and shipping for {{sample_qty}} units. If we order, is the sample cost deducted?
12. May we use your photos and videos in our shop? Please confirm in writing.

We decide on {{decision_date}}.

Best regards,
{{agent_name}}, {{legal_name}}

## follow_up
Hello, a short reminder about our request for {{product_name}}. We still need your answers to points {{missing_points}} before {{decision_date}}. Without them we can't include you in the comparison. Thank you.

## negotiate
Hello, thank you for the quote. Your price for {{first_order_qty}} units is {{quoted_price}}. We can place the order at {{target_price}} if you {{trade_condition}}. If that isn't possible, what would you need from us to get closer to it?

## decline
Hello, thank you for your time. We've chosen another supplier for this order because of {{decline_reason}}. We'll keep your details for the next one.
