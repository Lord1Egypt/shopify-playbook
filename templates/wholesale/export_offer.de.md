<!--
First letter of a maker outside the EU to an importer, wholesaler or shop in the EU: rb.export step 1. One by one, by hand, one follow-up, a "no" ends it. No bought lists.
Write only what is on paper: price list, weight, test report. {{papers_line}} names the papers in hand and the ones still missing; never promise one. {{origin_line}} = the origin proof the home country gives, or empty.
{{incoterm}}: EXW, FCA or DAP with the place. DDP makes you the importer: not in the first year.
NOT IN FACTS (accountant or forwarder confirms): customs code, duty rate, payment terms between firms.
-->
## export_offer
Betreff: {{product_name}} aus {{origin_country}}, Händlerpreisliste
Guten Tag {{buyer_name}},
{{agent_name}} für {{seller_name}}, Hersteller in {{origin_country}}. {{contact_reason}}
Unser Produkt: {{product_name}}, {{materials}}, {{dimensions}}, {{weight}}.
Händlerpreise je Stück, ohne Mehrwertsteuer:
{{price_list}}
Mindestmenge: {{min_qty}} Stück. Versandbereit {{lead_time_days}} Tage nach Zahlung oder Anzahlung.
Lieferbedingung: {{incoterm}}. Sie wären der Importeur; Zolltarifnummer {{customs_code}}. {{origin_line}}
Unterlagen: {{papers_line}}
Zahlung: {{trade_payment_method}}. Preise gültig bis {{price_valid_until}}.
Dürfen wir Ihnen ein Muster schicken? {{sample_terms}}
Wenn es nicht passt, genügt ein kurzes Nein und wir schreiben nicht noch einmal.

## export_follow_up
Guten Tag {{buyer_name}}, eine kurze Frage zu {{product_name}} aus {{origin_country}}: Ist das für Sie interessant, und welche Menge wäre für eine erste Bestellung sinnvoll? Wenn nicht, genügt ein kurzes Nein.
