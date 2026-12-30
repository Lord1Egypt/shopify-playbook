<!--
Timing, consent and stop rules: flows.toml. Subject is for email only. Append email_footer to email and whatsapp_optout to WhatsApp marketing messages.
Email rules US: postal address and opt-out [F:us.canspam.address] [F:us.canspam.optout_days]. Canada: a cart gives no consent [F:ca.casl.abandoned_cart].
WhatsApp opt-in [F:whatsapp.optin.statement]; marketing price, for example [F:whatsapp.marketing.us.2027] [F:whatsapp.marketing.gb.2027].
No stock counts, countdowns or "last chance" unless read live from the store [F:uk.dmcc.false_urgency].
NOT IN FACTS: UK and EU consent rules for marketing email and WhatsApp, and US SMS consent (know-how: assume opt-in).
-->
## welcome
Subject: Welcome to {{store_name}}
Hi {{customer_name}},
Thanks for signing up. We sell {{store_focus}}, sent from {{ship_from_country}} and usually delivered in {{delivery_days_min}} to {{delivery_days_max}} working days. Returns within {{return_window_days}} days.
{{offer_line}}
Have a question before you buy? Reply to this message and a person will answer.

## cart
Subject: Still thinking about {{product_name}}?
Hi {{customer_name}},
You left {{product_name}} in your cart. The full cost is {{order_total}} with delivery, expected by {{delivery_date}}, and you can return it within {{return_window_days}} days.
Your cart: {{cart_url}}
Not sure about something? Reply and ask. If you've changed your mind, ignore this. We won't send another reminder.

## delivered_check
Subject: Did order {{order_number}} arrive safely?
Hi {{customer_name}},
{{courier_name}} says order {{order_number}} was delivered. Is everything as it should be? If anything is missing, damaged or wrong, reply here with a photo and we'll replace or refund it.

## referral
Subject: Know someone who'd use {{product_name}}?
Hi {{customer_name}},
{{referred_line}}
If a friend orders with your link, {{referral_reward}}. We send it once their order is delivered.
Your link: {{referral_url}}
Please tell them that you get something for it too.

## winback
Subject: What's new at {{store_name}}
Hi {{customer_name}},
It's been a while since you ordered {{product_name}}. {{whats_new_line}}
{{offer_line}}
Take a look: {{store_url}}
Or tell us what you were missing last time. We read every reply.

## email_footer
{{legal_name}}, {{legal_address}}
You get this because you signed up at {{store_url}} on {{consent_date}}. Unsubscribe: {{unsubscribe_url}}

## whatsapp_optout
Reply STOP and we won't message you about offers again.
