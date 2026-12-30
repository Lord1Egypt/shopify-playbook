<!--
Pick the macro, fill it, send it in the buyer's own thread. Solve first, explain second; never blame the supplier.
US delay consent [F:us.ftc.shipping_rule.delay_consent], unasked refund [F:us.ftc.shipping_rule.refund], timing [F:us.ftc.shipping_rule.refund_days].
UK timing [F:uk.consumer.refund_days]; EU guarantee [F:eu.consumer.legal_guarantee].
Keep-it partial refund: always beside the full remedy, never instead of it (tactic.returns.partial-refund-keep).
Reviews: same request to every buyer, reward never tied to the rating and always disclosed [F:us.ftc.fake_reviews.penalty] [F:uk.dmcc.fake_reviews]. Send 5 to 7 days after delivery (tactic.page.first-five-reviews).
Unhappy buyers can end an ad account [F:tiktok.suspension.complaints]; answer inside the reply time you publish.
-->
## being_prepared
Subject: Your order {{order_number}}
Hi {{customer_name}},
Your order {{order_number}} is being prepared and leaves by {{promised_date}}. You'll get a mail with the tracking number the moment it's on its way.
{{agent_name}}, {{store_name}}

## on_the_way
Subject: Your order {{order_number}} is on its way
Hi {{customer_name}},
Your order {{order_number}} left on {{ship_date}} with {{courier_name}} and should reach you by {{expected_by}}. Follow it here: {{tracking_url}}
If it isn't there by then, write to me and I'll chase it.
{{agent_name}}, {{store_name}}

## other_address
Subject: Your message
Hi,
I'd like to help. To protect our customers' details, I can only talk about an order with the address it was placed with. Please write to us again from that address, with your order number.
{{agent_name}}, {{store_name}}

## address_missing
Subject: Your order {{order_number}}: we need your full address
Hi {{customer_name}},
We'd like to send your order {{order_number}}, but the address isn't complete. Please reply with street and number, postcode, city and a phone number for the courier. Once we have it, your parcel goes out next.
If we don't hear from you by {{reply_deadline}}, we'll cancel the order and refund you in full.
{{agent_name}}, {{store_name}}

## late_before_shipping
Subject: Your order {{order_number}} is delayed: please choose
Hi {{customer_name}},
We can't ship order {{order_number}} by {{promised_date}}. {{delay_reason}} The new shipping date is {{new_date}}.
Reply 1 to keep the order with the new date.
Reply 2 to cancel. We refund {{order_total}} in full.
If we don't hear from you by {{reply_deadline}}, we cancel it and refund you automatically.
I'm sorry for the wait.
{{agent_name}}, {{store_name}}

## late_in_transit
Subject: Where your order {{order_number}} is now
Hi {{customer_name}},
Your parcel is with {{courier_name}}. The last scan was {{last_scan}}. I've asked them to trace it, and I'll write to you again on {{next_update_date}} whether or not I have news.
If it hasn't arrived by {{lost_date}}, you choose: a new parcel or a full refund.
Tracking: {{tracking_url}}
{{agent_name}}, {{store_name}}

## damaged_item
Subject: Order {{order_number}}: let's fix this
Hi {{customer_name}},
I'm sorry it arrived like that. Please send one photo of the item and one of the packaging. Then choose:
1. A replacement, sent within {{dispatch_days}} working days at our cost.
2. A full refund of {{order_total}}.
You don't need to pay for a return.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Subject: Order {{order_number}}: your options
Hi {{customer_name}},
Thank you for the photos. You're entitled to a replacement or a full refund, and that stays open. If the item still works for you and you'd rather keep it, we can refund {{partial_refund}} instead. Your call: replacement, full refund, or keep it with {{partial_refund}} back?
{{agent_name}}, {{store_name}}

## wrong_item
Subject: Order {{order_number}}: we sent the wrong item
Hi {{customer_name}},
That's our mistake. The right item, {{items}}, leaves within {{dispatch_days}} working days. We'll send a prepaid label or a pickup for the wrong one, so please don't pay for anything. Prefer a refund? Say so and we'll refund {{order_total}}.
{{agent_name}}, {{store_name}}

## refund_done
Subject: Refund sent for order {{order_number}}
Hi {{customer_name}},
We refunded {{refund_amount}} to {{refund_method}} on {{refund_date}}. Reference: {{refund_reference}}. Your bank decides how fast it shows; if it isn't there by {{refund_expected_by}}, write to me and I'll send you proof.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Subject: Returning order {{order_number}}
Hi {{customer_name}},
No problem. Send the item back by {{return_deadline}} to {{return_address}} with your order number inside. For a change of mind the return postage is yours; please keep the receipt. We refund you within {{refund_days}} days {{refund_start}}.
{{agent_name}}, {{store_name}}

## outside_policy
Subject: Order {{order_number}}
Hi {{customer_name}},
I checked your request. The return window ended on {{return_deadline}}, so we can't take a change-of-mind return. If anything is wrong with the item itself, that's different: tell me what happened and send a photo, because your legal rights on faulty goods still apply.
{{agent_name}}, {{store_name}}

## review_request
Subject: How is your {{product_name}}?
Hi {{customer_name}},
You've had your {{product_name}} for a few days. Would you tell other buyers what you think, good or bad? A photo helps most: {{review_url}}
{{review_incentive_line}}
We publish every genuine review, including critical ones. If something is wrong, reply here first and we'll fix it either way.
{{agent_name}}, {{store_name}}

## review_reply_negative
Thank you for saying this plainly, {{customer_name}}. {{what_went_wrong}} We've {{action_taken}}. I've written to you privately about a replacement or refund, and your review stays up.
