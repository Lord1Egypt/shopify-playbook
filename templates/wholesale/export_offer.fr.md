<!--
First letter of a maker outside the EU to an importer, wholesaler or shop in the EU: rb.export step 1. One by one, by hand, one follow-up, a "no" ends it. No bought lists.
Write only what is on paper: price list, weight, test report. {{papers_line}} names the papers in hand and the ones still missing; never promise one. {{origin_line}} = the origin proof the home country gives, or empty.
{{incoterm}}: EXW, FCA or DAP with the place. DDP makes you the importer: not in the first year.
NOT IN FACTS (accountant or forwarder confirms): customs code, duty rate, payment terms between firms.
-->
## export_offer
Objet : {{product_name}}, fabrication en {{origin_country}}, tarif professionnel
Bonjour {{buyer_name}},
{{agent_name}}, pour {{seller_name}}, fabricant en {{origin_country}}. {{contact_reason}}
Nos produits : {{product_name}}, {{materials}}, {{dimensions}}, {{weight}}.
Prix professionnels par unité, hors TVA :
{{price_list}}
Commande minimale : {{min_qty}} unités. Prêt à expédier {{lead_time_days}} jours après paiement ou acompte.
Incoterm : {{incoterm}}. Vous seriez l'importateur ; code douanier {{customs_code}}. {{origin_line}}
Documents : {{papers_line}}
Paiement : {{trade_payment_method}}. Prix valables jusqu'au {{price_valid_until}}.
Souhaitez-vous recevoir un échantillon ? {{sample_terms}}
Si cela ne vous intéresse pas, un mot suffit et nous n'écrirons plus.

## export_follow_up
Bonjour {{buyer_name}}, une courte question au sujet de {{product_name}} ({{origin_country}}) : est-ce que cela vous intéresse, et quelle quantité aurait du sens pour une première commande ? Sinon, un simple non suffit.
