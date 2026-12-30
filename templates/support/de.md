<!--
Erst die Lösung, dann die Erklärung; keine Schuldzuweisung an Lieferant oder Paketdienst.
Widerruf [F:eu.consumer.withdrawal_days], Gewährleistung [F:eu.consumer.legal_guarantee].
Teilerstattung mit Behalten der Ware immer nur neben der vollen Lösung anbieten (tactic.returns.partial-refund-keep).
Bewertungsanfrage: gleicher Text an alle, 5 bis 7 Tage nach Zustellung (tactic.page.first-five-reviews), Belohnung nie an Sterne knüpfen.
NOT IN FACTS (know-how, reviewer confirms):
in Germany a review request by email counts as advertising and normally needs consent; `ops answer` asks for it with --set consent=yes.
A concluded contract does not end because the buyer says nothing: late_before_shipping and address_missing ask and never announce a cancellation.
Refund after a withdrawal: 14 days from the day it arrived (§ 357 BGB); the shop may wait until the goods or the proof of posting are there.
-->
## being_prepared
Betreff: Ihre Bestellung {{order_number}}
Guten Tag {{customer_name}},
Ihre Bestellung {{order_number}} wird gerade vorbereitet und geht spätestens am {{promised_date}} auf den Weg. Die Sendungsnummer bekommen Sie dann sofort per E-Mail.
{{agent_name}}, {{store_name}}

## on_the_way
Betreff: Ihre Bestellung {{order_number}} ist unterwegs
Guten Tag {{customer_name}},
Ihre Bestellung {{order_number}} ist seit dem {{ship_date}} mit {{courier_name}} unterwegs und sollte bis zum {{expected_by}} bei Ihnen sein. Sendungsverfolgung: {{tracking_url}}
Ist sie dann noch nicht da, schreiben Sie mir bitte, und ich kümmere mich darum.
{{agent_name}}, {{store_name}}

## other_address
Betreff: Ihre Nachricht
Guten Tag,
ich helfe Ihnen gern weiter. Zum Schutz der Daten unserer Kunden kann ich über eine Bestellung nur mit der Adresse sprechen, mit der sie aufgegeben wurde. Bitte schreiben Sie uns noch einmal von dieser Adresse aus und nennen Sie die Bestellnummer.
{{agent_name}}, {{store_name}}

## address_missing
Betreff: Ihre Bestellung {{order_number}}: Uns fehlt noch Ihre vollständige Adresse
Guten Tag {{customer_name}},
wir möchten Ihre Bestellung {{order_number}} verschicken, die Adresse ist aber unvollständig. Bitte antworten Sie bis zum {{reply_deadline}} mit Straße und Hausnummer, Postleitzahl, Ort und einer Telefonnummer für den Paketdienst. Dann geht Ihr Paket als Nächstes raus.
Ohne vollständige Adresse können wir nicht liefern. Möchten Sie lieber stornieren, genügt eine kurze Nachricht, und wir erstatten den vollen Betrag.
{{agent_name}}, {{store_name}}

## late_before_shipping
Betreff: Ihre Bestellung {{order_number}} verzögert sich, bitte wählen Sie
Guten Tag {{customer_name}},
Ihre Bestellung {{order_number}} verzögert sich leider. Zugesagt war der Versand bis zum {{promised_date}}. {{delay_reason}} Der neue Versandtermin ist der {{new_date}}.
Bitte teilen Sie uns bis zum {{reply_deadline}} mit, ob Sie warten oder stornieren möchten. Wenn Sie stornieren, erstatten wir {{order_total}} vollständig. Hören wir nichts von Ihnen, versenden wir zum neuen Termin.
Bitte entschuldigen Sie die Umstände.
{{agent_name}}, {{store_name}}

## late_in_transit
Betreff: Stand Ihrer Bestellung {{order_number}}
Guten Tag {{customer_name}},
Ihr Paket ist bei {{courier_name}}, letzte Meldung: {{last_scan}}. Wir haben einen Nachforschungsauftrag gestellt. Ich melde mich am {{next_update_date}} wieder, auch wenn es nichts Neues gibt.
Ist das Paket bis zum {{lost_date}} nicht da, entscheiden Sie: neue Lieferung oder volle Erstattung.
{{agent_name}}, {{store_name}}

## damaged_item
Betreff: Bestellung {{order_number}}: So lösen wir das
Guten Tag {{customer_name}},
es tut mir leid, dass die Ware so angekommen ist. Bitte senden Sie uns je ein Foto von Artikel und Verpackung. Dann haben Sie die Wahl:
1. Ersatz, Versand innerhalb von {{dispatch_days}} Werktagen auf unsere Kosten.
2. Volle Erstattung von {{order_total}}.
Rücksendekosten entstehen Ihnen nicht.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Betreff: Bestellung {{order_number}}: Ihre Möglichkeiten
Guten Tag {{customer_name}},
vielen Dank für die Fotos. Ihr Anspruch auf Ersatz oder volle Erstattung bleibt bestehen. Falls Sie den Artikel trotzdem behalten möchten, können wir Ihnen stattdessen {{partial_refund}} erstatten. Was ist Ihnen lieber: Ersatz, volle Erstattung oder behalten und {{partial_refund}} zurück?
{{agent_name}}, {{store_name}}

## wrong_item
Betreff: Bestellung {{order_number}}: falscher Artikel
Guten Tag {{customer_name}},
das war unser Fehler. Der richtige Artikel ({{items}}) geht innerhalb von {{dispatch_days}} Werktagen raus. Für den falschen erhalten Sie ein kostenloses Rücksendeetikett. Möchten Sie lieber Ihr Geld zurück, erstatten wir {{order_total}}.
{{agent_name}}, {{store_name}}

## refund_done
Betreff: Erstattung zu Bestellung {{order_number}}
Guten Tag {{customer_name}},
wir haben am {{refund_date}} {{refund_amount}} über {{refund_method}} erstattet, Referenz {{refund_reference}}. Sollte der Betrag bis zum {{refund_expected_by}} nicht eingegangen sein, schreiben Sie mir bitte. Ich schicke Ihnen dann den Nachweis.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Betreff: Rücksendung zu Bestellung {{order_number}}
Guten Tag {{customer_name}},
Ihr Widerruf ist bei uns eingegangen. Bitte senden Sie die Ware bis zum {{return_deadline}} an {{return_address}} und legen Sie die Bestellnummer bei. Die Rücksendekosten tragen in diesem Fall Sie. Sie erhalten Ihr Geld innerhalb von {{refund_days}} Tagen ab Eingang Ihres Widerrufs zurück. Mit der Erstattung dürfen wir warten, bis die Ware oder Ihr Versandnachweis bei uns ist.
{{agent_name}}, {{store_name}}

## outside_policy
Betreff: Ihre Anfrage zu Bestellung {{order_number}}
Guten Tag {{customer_name}},
die Widerrufsfrist ist am {{return_deadline}} abgelaufen, eine Rückgabe ohne Grund ist deshalb nicht mehr möglich. Anders ist es bei einem Mangel: Beschreiben Sie ihn bitte kurz und fügen Sie ein Foto bei. Ihre gesetzlichen Gewährleistungsrechte gelten weiterhin.
{{agent_name}}, {{store_name}}

## review_request
Betreff: Wie zufrieden sind Sie mit {{product_name}}?
Guten Tag {{customer_name}},
vor einigen Tagen haben Sie {{product_name}} erhalten. Ihre Meinung hilft anderen bei der Entscheidung, ob positiv oder kritisch, gern mit Foto: {{review_url}}
{{review_incentive_line}}
Wir veröffentlichen alle echten Bewertungen, auch kritische. Falls etwas nicht stimmt, antworten Sie einfach hier. Wir kümmern uns in jedem Fall darum.
{{agent_name}}, {{store_name}}

## review_reply_negative
Vielen Dank für Ihre offenen Worte, {{customer_name}}. {{what_went_wrong}} Wir haben daraufhin {{action_taken}}. Wegen Ersatz oder Erstattung haben wir Ihnen persönlich geschrieben. Ihre Bewertung bleibt online.
