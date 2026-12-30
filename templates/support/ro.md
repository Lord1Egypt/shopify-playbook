<!--
Întâi soluția, apoi explicația; nu dați vina pe furnizor sau pe curier.
Retragere [F:eu.consumer.withdrawal_days], garanție legală [F:eu.consumer.legal_guarantee], termenul promis obligă [F:ro.delivery.agreed_term].
Rambursarea parțială cu păstrarea produsului: întotdeauna pe lângă soluția completă, niciodată în locul ei (tactic.returns.partial-refund-keep).
Cererea de recenzie: același text pentru toți, la 5 până la 7 zile după livrare (tactic.page.first-five-reviews), recompensa nu depinde de notă [F:ro.reviews.fake_ban].
Mesajele comerciale prin e-mail cer acord prealabil [F:ro.marketing.optin]; dacă cererea de recenzie intră aici confirmă un jurist local.
Client care a plătit ramburs: refund_done numește metoda reală (--set nu o poate schimba, corectați textul de mână), pentru că la ramburs banii nu se întorc pe card.
-->
## being_prepared
Subiect: Comanda dumneavoastră {{order_number}}
Bună ziua, {{customer_name}},
Pregătim comanda {{order_number}} și o expediem cel târziu pe {{promised_date}}. De îndată ce pleacă, primiți un e-mail cu numărul de urmărire.
{{agent_name}}, {{store_name}}

## on_the_way
Subiect: Comanda {{order_number}} este pe drum
Bună ziua, {{customer_name}},
Comanda {{order_number}} a plecat pe {{ship_date}} cu {{courier_name}} și ar trebui să ajungă până pe {{expected_by}}. O puteți urmări aici: {{tracking_url}}
Dacă nu ajunge până atunci, scrieți-mi și mă ocup eu.
{{agent_name}}, {{store_name}}

## other_address
Subiect: Mesajul dumneavoastră
Bună ziua,
Vă ajut cu plăcere. Pentru a proteja datele clienților noștri, pot vorbi despre o comandă numai cu adresa de la care a fost făcută. Vă rog să ne scrieți din nou de la acea adresă și să menționați numărul comenzii.
{{agent_name}}, {{store_name}}

## address_missing
Subiect: Comanda {{order_number}}: avem nevoie de adresa completă
Bună ziua, {{customer_name}},
Am vrea să expediem comanda {{order_number}}, dar adresa este incompletă. Vă rog să ne răspundeți până pe {{reply_deadline}} cu strada și numărul, codul poștal, localitatea, județul și un număr de telefon pentru curier. Imediat ce le avem, coletul pleacă.
Fără adresa completă nu putem livra. Dacă preferați să anulați, un mesaj scurt este de ajuns și vă returnăm toți banii.
{{agent_name}}, {{store_name}}

## late_before_shipping
Subiect: Comanda {{order_number}} întârzie: vă rog să alegeți
Bună ziua, {{customer_name}},
Nu putem expedia comanda {{order_number}} până pe {{promised_date}}. {{delay_reason}} Noua dată de expediere este {{new_date}}.
Răspundeți cu 1 dacă păstrați comanda cu data nouă.
Răspundeți cu 2 dacă o anulați. Vă returnăm integral suma de {{order_total}}.
Vă rog să ne răspundeți până pe {{reply_deadline}}.
Îmi cer scuze pentru așteptare.
{{agent_name}}, {{store_name}}

## late_in_transit
Subiect: Unde se află comanda {{order_number}}
Bună ziua, {{customer_name}},
Coletul dumneavoastră este la {{courier_name}}. Ultima scanare: {{last_scan}}. Am cerut curierului să îl caute și vă scriu din nou pe {{next_update_date}}, fie că am noutăți, fie că nu.
Dacă nu ajunge până pe {{lost_date}}, alegeți dumneavoastră: un colet nou sau toți banii înapoi.
Urmărire: {{tracking_url}}
{{agent_name}}, {{store_name}}

## damaged_item
Subiect: Comanda {{order_number}}: rezolvăm
Bună ziua, {{customer_name}},
Îmi pare rău că produsul a ajuns așa. Vă rog să ne trimiteți o fotografie cu produsul și una cu ambalajul. Apoi alegeți:
1. Un produs nou, expediat în cel mult {{dispatch_days}} zile lucrătoare, pe cheltuiala noastră.
2. Toți banii înapoi, {{order_total}}.
Nu plătiți nimic pentru retur.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Subiect: Comanda {{order_number}}: ce puteți alege
Bună ziua, {{customer_name}},
Vă mulțumesc pentru fotografii. Aveți dreptul la un produs nou sau la toți banii înapoi, și acest drept rămâne valabil. Dacă produsul vă este totuși util și preferați să îl păstrați, vă putem returna în schimb {{partial_refund}}. Ce alegeți: produs nou, toți banii înapoi sau îl păstrați și primiți înapoi {{partial_refund}}?
{{agent_name}}, {{store_name}}

## wrong_item
Subiect: Comanda {{order_number}}: am trimis alt produs
Bună ziua, {{customer_name}},
Este greșeala noastră. Produsul corect, {{items}}, pleacă în cel mult {{dispatch_days}} zile lucrătoare. Pentru cel greșit vă trimitem o etichetă de retur plătită sau un curier care îl ridică, deci nu plătiți nimic. Preferați banii înapoi? Spuneți-mi și vă returnăm {{order_total}}.
{{agent_name}}, {{store_name}}

## refund_done
Subiect: V-am returnat banii pentru comanda {{order_number}}
Bună ziua, {{customer_name}},
Pe {{refund_date}} v-am returnat {{refund_amount}} prin {{refund_method}}. Referință: {{refund_reference}}. De bancă depinde cât de repede apare suma; dacă nu o vedeți până pe {{refund_expected_by}}, scrieți-mi și vă trimit dovada.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Subiect: Returul comenzii {{order_number}}
Bună ziua, {{customer_name}},
Am primit cererea dumneavoastră de retur. Vă rog să trimiteți produsul până pe {{return_deadline}} la {{return_address}}, cu numărul comenzii în colet. Fiindcă v-ați răzgândit, transportul de retur este plătit de dumneavoastră; păstrați chitanța. Vă returnăm banii în {{refund_days}} zile de la primirea cererii; putem aștepta până primim produsul sau dovada expedierii.
{{agent_name}}, {{store_name}}

## outside_policy
Subiect: Comanda {{order_number}}
Bună ziua, {{customer_name}},
Am verificat cererea. Termenul de retur s-a încheiat pe {{return_deadline}}, așa că nu mai putem primi un retur fără motiv. Dacă produsul are un defect, situația este alta: descrieți-l pe scurt și trimiteți o fotografie. Drepturile din garanția legală rămân valabile.
{{agent_name}}, {{store_name}}

## review_request
Subiect: Ce părere aveți despre {{product_name}}?
Bună ziua, {{customer_name}},
Aveți {{product_name}} de câteva zile. Ne spuneți ce părere aveți, bună sau critică? Îi ajută pe alți cumpărători să aleagă, mai ales cu o fotografie: {{review_url}}
{{review_incentive_line}}
Publicăm toate recenziile reale, și pe cele critice. Dacă ceva nu este în regulă, răspundeți la acest mesaj și rezolvăm, indiferent de recenzie.
{{agent_name}}, {{store_name}}

## review_reply_negative
Vă mulțumim pentru sinceritate, {{customer_name}}. {{what_went_wrong}} Între timp am {{action_taken}}. V-am scris în privat despre un produs nou sau returnarea banilor, iar recenzia dumneavoastră rămâne publicată.
