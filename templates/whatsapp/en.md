<!--
Utility messages: no offers, no codes. Price per message by market, for example [F:whatsapp.utility.ae.2027] [F:whatsapp.utility.gb.2027] [F:whatsapp.utility.us.2027] [F:whatsapp.utility.de.2027].
Opt-in text must name the store [F:whatsapp.optin.statement] [F:whatsapp.optin.name]. Free-form replies only inside [F:whatsapp.service.window].
Timing: cod_confirm at once, cod_reminder at 3 h, cod_call_script at the times of rb.cod step 3 (tactic.cod.confirm-before-ship), and with no answer to the last call cod_no_answer, never cod_cancelled, failed_attempt within 2 to 4 h (tactic.cod.rescue-first-failed-attempt).
US: a slipped shipping date needs consent, use support/en.md late_before_shipping, not a WhatsApp notice alone [F:us.ftc.shipping_rule.delay_consent].
The free WhatsApp Business app has no buttons: replace the Buttons line with "Just reply with a number: 1 confirm, 2 change, 3 cancel", in the order of the buttons. A number alone = that choice; a person reads anything else. Buttons need the WhatsApp Business Platform (API).
price_reply answers a buyer who asked the price: price in the first line.
-->
## price_reply
Hi 👋 {{product_name}} is {{price}}, delivery {{shipping_cost}}.
{{one_line_summary}}
Arrives between {{delivery_from_date}} and {{delivery_to_date}}. Payment: {{payment_methods}}. Returns within {{return_window_days}} days of delivery.
{{fit_question}}
To order, send your name, full address and phone number.

## cod_confirm
Hi {{customer_name}} 👋
This is {{store_name}}. We have your order {{order_number}}:
{{items}}
To pay on delivery: {{order_total}}, delivery included
Address: {{delivery_address}}
Expected: {{delivery_date}}
Please confirm so we can pack it.
Buttons: Confirm | Change | Cancel

## cod_reminder
Hi {{customer_name}}, order {{order_number}} is waiting for your confirmation. We won't ship it until you confirm, and cancelling is free.
Buttons: Confirm | Change | Cancel

## cod_call_script
1. Hello, this is {{agent_name}} from {{store_name}} about order {{order_number}}. Is now a good time?
2. You ordered {{items}}, and the amount on delivery is {{order_total}} including delivery. Is that right?
3. The address I have is {{delivery_address}}. Any landmark or second number for the driver?
4. Delivery is expected on {{delivery_date}}. Does that day work?
5. If they hesitate: we can cancel it now, no problem at all.
Log the result: confirmed / changed / cancelled / no_answer. After two attempts with no answer, do not ship.

## cod_confirmed
Thanks {{customer_name}}, order {{order_number}} is confirmed. You pay {{order_total}} on delivery, expected {{delivery_date}}. We'll send the tracking number when it leaves.

## cod_cancelled
Order {{order_number}} is cancelled as you asked, and you owe nothing. If the reason is something we can fix, just reply here.

## cod_no_answer
We did not receive your confirmation, so order {{order_number}} is cancelled and you owe nothing. If you still want it, just reply here and we will prepare it.

## cod_deposit_request
Hi {{customer_name}}. Before we send order {{order_number}} we need the delivery fee ({{deposit_amount}}) in advance. It comes off your total. The reason: {{deposit_reason}}.
You can pay by {{deposit_method}}. If the order doesn't arrive because of us, you get it all back. Cancelling is free.
Buttons: I've paid | Cancel order

## order_confirmed
Thanks {{customer_name}}, we have your order {{order_number}} and your payment of {{order_total}}.
{{items}}
Expected delivery: {{delivery_date}}. Your invoice is in your email. Need a change before it ships? Reply here.

## shipped
Your order {{order_number}} is on its way with {{courier_name}}. Tracking number {{tracking_number}}, link: {{tracking_url}}
Expected {{delivery_date}}. Any question, just reply here.

## delivery_day
Good morning {{customer_name}} ☀️ Order {{order_number}} is out for delivery today with {{courier_name}}.
Amount to pay: {{amount_due}}
Please keep your phone on. If today doesn't work, tell us now and we'll change the day.
Buttons: Today works | Another day | Change address

## failed_attempt
Hi {{customer_name}}. The courier recorded that order {{order_number}} could not be delivered today. The reason given: {{courier_reason}}.
If nobody called or came, tell us and we'll take it up with them. What would you like to do?
Buttons: Another day | Change address | Cancel

## refused_parcel
Hi {{customer_name}}. The courier told us order {{order_number}} was not accepted and is coming back to us. You owe nothing.
We'd like to know why so we can fix it: the product, the price, the delay or the driver? If it was a mix-up and you still want it, we can send it again.
Buttons: I still want it | No, thanks | There was a problem
