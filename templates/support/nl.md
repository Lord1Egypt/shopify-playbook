<!--
Eerst de oplossing, dan de uitleg; geef de leverancier of bezorger niet de schuld.
Herroeping [F:eu.consumer.withdrawal_days], wettelijke garantie [F:eu.consumer.legal_guarantee].
Een deel terugbetalen en het artikel laten houden: altijd naast de volledige oplossing aanbieden, nooit in plaats daarvan (tactic.returns.partial-refund-keep).
Reviewverzoek: dezelfde tekst aan iedereen, 5 tot 7 dagen na bezorging (tactic.page.first-five-reviews); een beloning hangt nooit af van het aantal sterren.
NOT IN FACTS: whether a review request by email counts as advertising in the Netherlands and needs consent (know-how, reviewer confirms).
-->
## being_prepared
Onderwerp: Je bestelling {{order_number}}
Hallo {{customer_name}},
We maken je bestelling {{order_number}} klaar en versturen die uiterlijk op {{promised_date}}. Zodra het pakket onderweg is, krijg je het volgnummer per mail.
{{agent_name}}, {{store_name}}

## on_the_way
Onderwerp: Je bestelling {{order_number}} is onderweg
Hallo {{customer_name}},
Je bestelling {{order_number}} is sinds {{ship_date}} onderweg met {{courier_name}} en hoort er uiterlijk op {{expected_by}} te zijn. Hier kun je het pakket volgen: {{tracking_url}}
Is het er dan nog niet, laat het me weten. Dan ga ik erachteraan.
{{agent_name}}, {{store_name}}

## other_address
Onderwerp: Je bericht
Hallo,
Ik help je graag verder. Om de gegevens van onze klanten te beschermen, kan ik alleen over een bestelling praten met het adres waarmee die is geplaatst. Stuur je ons vanaf dat adres nog een bericht, met je bestelnummer?
{{agent_name}}, {{store_name}}

## address_missing
Onderwerp: Je bestelling {{order_number}}: we missen je volledige adres
Hallo {{customer_name}},
We willen je bestelling {{order_number}} versturen, maar het adres is niet compleet. Stuur je ons straat en huisnummer, postcode, plaats en een telefoonnummer voor de bezorger? Daarna gaat je pakket meteen mee.
Horen we vóór {{reply_deadline}} niets, dan annuleren we de bestelling en krijg je het hele bedrag terug.
{{agent_name}}, {{store_name}}

## late_before_shipping
Onderwerp: Je bestelling {{order_number}} is vertraagd, wat heeft je voorkeur?
Hallo {{customer_name}},
Het lukt ons niet om bestelling {{order_number}} vóór {{promised_date}} te versturen. {{delay_reason}} De nieuwe verzenddatum is {{new_date}}.
Is dat goed voor je? Dan is een kort antwoord genoeg. Liever niet? Dan annuleren we en krijg je {{order_total}} volledig terug. Horen we vóór {{reply_deadline}} niets, dan annuleren we en betalen we automatisch terug.
Onze excuses voor het ongemak.
{{agent_name}}, {{store_name}}

## late_in_transit
Onderwerp: Waar is je bestelling {{order_number}}?
Hallo {{customer_name}},
Je pakket is bij {{courier_name}}. Laatste melding: {{last_scan}}. We hebben daar een onderzoek laten starten. Op {{next_update_date}} hoor je weer van me, ook als er geen nieuws is.
Is het pakket er op {{lost_date}} nog niet, dan kies jij: een nieuwe zending of je geld volledig terug.
{{agent_name}}, {{store_name}}

## damaged_item
Onderwerp: Bestelling {{order_number}}: zo lossen we het op
Hallo {{customer_name}},
Wat vervelend dat je bestelling zo is aangekomen. Stuur je ons een foto van het artikel en een van de verpakking? Daarna kies je:
1. Een nieuw exemplaar, binnen {{dispatch_days}} werkdagen verstuurd op onze kosten.
2. {{order_total}} volledig terug.
Retourneren kost je niets.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Onderwerp: Bestelling {{order_number}}: je mogelijkheden
Hallo {{customer_name}},
Bedankt voor de foto's. Je houdt gewoon recht op een nieuw exemplaar of je geld volledig terug. Wil je het artikel toch houden, dan kunnen we je in plaats daarvan {{partial_refund}} terugbetalen. Wat heeft je voorkeur: een nieuw exemplaar, alles terug, of houden en {{partial_refund}} terug?
{{agent_name}}, {{store_name}}

## wrong_item
Onderwerp: Bestelling {{order_number}}: verkeerd artikel
Hallo {{customer_name}},
Dat is onze fout. Het juiste artikel ({{items}}) gaat binnen {{dispatch_days}} werkdagen op de post. Voor het verkeerde krijg je een gratis retourlabel. Heb je liever je geld terug, dan betalen we {{order_total}} terug.
{{agent_name}}, {{store_name}}

## refund_done
Onderwerp: Terugbetaling van bestelling {{order_number}}
Hallo {{customer_name}},
Op {{refund_date}} hebben we {{refund_amount}} terugbetaald via {{refund_method}}, referentie {{refund_reference}}. Staat het bedrag op {{refund_expected_by}} nog niet op je rekening, laat het me dan weten. Dan stuur ik je het bewijs van de betaling.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Onderwerp: Retour van bestelling {{order_number}}
Hallo {{customer_name}},
We hebben je herroeping ontvangen. Stuur het artikel uiterlijk {{return_deadline}} naar {{return_address}} en doe het bestelnummer erbij. De retourkosten zijn in dit geval voor jou. Je krijgt je geld terug binnen {{refund_days}} dagen nadat je herroeping binnen was. We mogen daarmee wachten tot we het artikel of je verzendbewijs hebben.
{{agent_name}}, {{store_name}}

## outside_policy
Onderwerp: Je vraag over bestelling {{order_number}}
Hallo {{customer_name}},
De bedenktijd is op {{return_deadline}} verlopen, dus zonder reden retourneren kan niet meer. Is er iets mis met het artikel, dan ligt dat anders: beschrijf kort wat er aan de hand is en stuur een foto mee. De wettelijke garantie blijft gewoon gelden.
{{agent_name}}, {{store_name}}

## review_request
Onderwerp: Hoe bevalt {{product_name}}?
Hallo {{customer_name}},
Je hebt {{product_name}} nu een paar dagen. Met jouw mening help je anderen kiezen, of die nu positief of kritisch is. Een foto erbij mag ook: {{review_url}}
{{review_incentive_line}}
We plaatsen alle echte reviews, ook kritische. Klopt er iets niet, antwoord dan op dit bericht. Dat lossen we op, los van je review.
{{agent_name}}, {{store_name}}

## review_reply_negative
Bedankt voor je eerlijke review, {{customer_name}}. {{what_went_wrong}} Daarna hebben we {{action_taken}}. Over een nieuw exemplaar of je geld terug hebben we je een persoonlijk bericht gestuurd. Je review blijft staan.
