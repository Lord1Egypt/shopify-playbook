<!--
DRAFT, HAVE A LOCAL PROFESSIONAL REVIEW. Remove this block only after the review.
Cancel [F:uk.consumer.cancel_days], then send back [F:uk.consumer.return_days], refund after it arrives [F:uk.consumer.refund_days].
VAT: a seller based outside the UK registers from the first sale [F:uk.vat.overseas_seller] and charges VAT on small parcels [F:uk.vat.135_rule].
Northern Ireland needs an EU-style responsible operator [F:uk.ni.gpsr.reo]: keep BT postcodes excluded until that is in place, or delete that line.
Penalty ceiling [F:uk.dmcc.max_penalty_pct] [F:uk.dmcc.max_penalty_fixed].
NOT IN FACTS (know-how, reviewer confirms): refund of standard outbound delivery on cancellation; who may be made to pay return postage; short-term right to reject faulty goods; UK GDPR wording and ICO registration.
{{tax_line}} = "Prices include VAT." only for a seller registered for VAT, else leave it out.
-->
## shipping
### Delivery
**Sent from.** {{ship_from_country}}.
**When.** Dispatched within {{dispatch_days}} working days by {{courier_name}}, usually delivered {{delivery_days_min}} to {{delivery_days_max}} working days later. The dates at checkout are the ones we commit to.
**Cost.** {{shipping_cost}}, shown before you pay. {{tax_line}} Prices include any import charges, so there is nothing to pay at the door.
**Where.** Great Britain. We don't currently deliver to Northern Ireland.
**If we're late.** We write before the date with a new one. You can cancel instead and get a full refund.

## returns
### Cancellations, returns and refunds
**Changed your mind.** Tell us within 14 days of receiving your order. Any clear message will do, for example an email to {{support_email}} with your order number. You then have another 14 days to send it back to {{return_address}}.
**Refund.** Within 14 days of the item reaching us, to your original payment method, including our standard delivery charge. We may deduct an amount if the item was used more than needed to check it.
**Return postage.** You pay it if you changed your mind (about {{return_shipping_cost}}). We pay it if the item is faulty, damaged or wrong.
**Not returnable unless faulty.** {{return_exclusions}}.
**Faulty, damaged or not as described.** Email a photo to {{support_email}}. We repair, replace or refund at our cost. This is on top of your statutory rights, which this policy does not limit.

## privacy
### Privacy summary
**What we collect.** Name, address, email, phone and order details. Our payment provider handles card details; we never see them.
**Why.** To perform your order, meet our legal and tax duties, prevent fraud, and, only with your consent, send marketing.
**Who receives it.** {{store_platform}}, {{payment_providers}}, our warehouse or supplier and the courier (name, address, phone), and, if you accept marketing cookies, {{ad_platforms}}. Some are outside the UK: {{transfer_countries}}.
**How long.** Order records {{order_retention}}; marketing data until you withdraw consent.
**Your rights.** Access, correction, deletion, objection, portability, and withdrawing consent at any time: {{privacy_email}}. You can also complain to the Information Commissioner's Office.
Last updated: {{last_updated}}

## contact
### Contact us
{{legal_name}}
{{legal_address}}
Company number: {{registration_number}}. VAT number: {{vat_id}}
Email: {{support_email}}
Phone: {{support_phone}}
Hours: {{support_hours}}. We answer within {{reply_hours}} hours on working days.
