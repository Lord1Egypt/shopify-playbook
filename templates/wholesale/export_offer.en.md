<!--
First letter of a maker outside the EU to an importer, wholesaler or shop in the EU: rb.export step 1. One by one, by hand, one follow-up, a "no" ends it. No bought lists.
Write only what is on paper: price list, weight, test report. {{papers_line}} names the papers in hand and the ones still missing; never promise one. {{origin_line}} = the origin proof the home country gives, or empty.
{{incoterm}}: EXW, FCA or DAP with the place. DDP makes you the importer: not in the first year.
NOT IN FACTS (accountant or forwarder confirms): customs code, duty rate, payment terms between firms.
-->
## export_offer
Subject: {{product_name}} from {{origin_country}}, trade price list
Hello {{buyer_name}},
{{agent_name}} here for {{seller_name}}, a maker in {{origin_country}}. {{contact_reason}}
What we make: {{product_name}}, {{materials}}, {{dimensions}}, {{weight}}.
Trade prices per unit, before VAT:
{{price_list}}
Smallest order: {{min_qty}} units. Ready to ship {{lead_time_days}} days after payment or deposit.
Delivery term: {{incoterm}}. You would be the importer; customs code {{customs_code}}. {{origin_line}}
Papers: {{papers_line}}
Payment: {{trade_payment_method}}. Prices are valid until {{price_valid_until}}.
Shall we send one sample? {{sample_terms}}
If it isn't for you, one word is enough and we won't write again.

## export_follow_up
Hello {{buyer_name}}, one short question about {{product_name}} from {{origin_country}}: is it of interest, and which quantity would make sense for a first order? If not, just say no and we close the matter.
