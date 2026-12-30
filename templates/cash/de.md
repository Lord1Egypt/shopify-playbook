<!--
Nachrichten für eine Woche, in der das Geld knapp ist oder festgehalten wird. Zuerst `python3 -m playbook cash state/cash.toml`: Jedes Datum und jeder Betrag unten kommt daraus.
Nur zusagen, was auch dann bezahlt werden kann, wenn das festgehaltene Geld nie kommt. An den Zahlungsanbieter eine einzige, vollständige Antwort: Fehlende Unterlagen können die Auszahlung aufhalten [F:shopify.payments.terms.info_hold].
-->
## supplier_split_payment
Guten Tag {{contact_name}}, wir möchten {{order_qty}} Stück {{product_name}} in zwei Teillieferungen bestellen. Heute zahlen wir {{first_payment}} für {{first_lot_qty}} Stück, die vor dem {{first_arrival_date}} eintreffen, und am {{second_payment_date}} {{second_payment}} für den Rest. Bitte bestätigen Sie uns schriftlich den Stückpreis von {{quoted_price}} und beide Liefertermine und senden Sie uns die Rechnung.

## supplier_ask_terms
Guten Tag {{contact_name}}, seit dem {{first_order_date}} haben wir jede Bestellung pünktlich bezahlt. Ab dieser Bestellung bitten wir für die Hälfte des Betrags um ein Zahlungsziel von {{credit_days}} Tagen. Falls das nicht möglich ist: Welche Menge oder welche Dauer der Zusammenarbeit setzen Sie dafür voraus?

## supplier_late_payment
Guten Tag {{contact_name}}, unsere Zahlung über {{amount_due}} geht erst am {{new_payment_date}} bei Ihnen ein und nicht am {{due_date}}: {{delay_reason}}. Wir sagen es Ihnen heute, damit Sie planen können. {{open_orders_line}}

## gateway_hold_reply
Händlerkonto {{merchant_id}}. Seit dem {{hold_start_date}} werden unsere Auszahlungen zurückgehalten. Anbei in einer Datei: Gewerbe- oder Handelsregisternachweis, Identitätsnachweis des Inhabers, Lieferantenrechnungen der letzten {{invoice_period}}, Rückgabebedingungen und Sendungsnummern aller offenen Bestellungen. Bitte teilen Sie uns schriftlich mit: 1) den Grund, 2) den zurückgehaltenen Betrag, 3) das Datum der Freigabe, 4) welche Unterlagen noch fehlen.

## gateway_hold_followup
Händlerkonto {{merchant_id}}, Vorgang {{case_number}}. Am {{sent_date}} haben wir alle Unterlagen geschickt. {{delivered_share}} der offenen Bestellungen sind inzwischen zugestellt. Bitte bestätigen Sie das Datum der Freigabe oder nennen Sie den Schritt, der noch offen ist.

## courier_cash_late
Guten Tag {{contact_name}}, die Nachnahmebeträge für {{parcel_count}} zugestellte Pakete, zusammen {{amount_due}}, waren am {{due_date}} fällig. Die Liste mit den Sendungsnummern liegt bei. Bitte überweisen Sie bis zum {{new_payment_date}} oder nennen Sie uns die Pakete, die Sie beanstanden. Bis dahin gehen neue Pakete an einen anderen Paketdienst.
