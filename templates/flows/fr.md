<!--
Délais, consentement et règles d'arrêt : flows.toml. L'objet ne sert que pour l'e-mail.
NOT IN FACTS (know-how, reviewer confirms): marketing e-mail to consumers in France needs prior consent, with a narrow exception for existing customers.
Jamais de stock, de compte à rebours ou de « dernière chance » qui ne soit pas vrai.
-->
## welcome
Objet : bienvenue chez {{store_name}}
Bonjour {{customer_name}},
Merci pour votre inscription. Nous vendons {{store_focus}}, expédié depuis {{ship_from_country}} et livré en général en {{delivery_days_min}} à {{delivery_days_max}} jours ouvrés, avec {{return_window_days}} jours pour changer d'avis.
{{offer_line}}
Une question avant d'acheter ? Répondez à ce message, une personne de l'équipe vous répondra.

## cart
Objet : une hésitation sur {{product_name}} ?
Bonjour {{customer_name}},
{{product_name}} est toujours dans votre panier. Le total est de {{order_total}}, livraison et TVA comprises, pour une réception prévue le {{delivery_date}}. Vous avez {{return_window_days}} jours pour le retourner.
Votre panier : {{cart_url}}
Un doute ? Posez-nous la question. Et si vous avez changé d'avis, aucun souci : nous n'enverrons pas d'autre rappel.

## delivered_check
Objet : votre commande {{order_number}} est-elle bien arrivée ?
Bonjour {{customer_name}},
Le transporteur nous indique que la commande {{order_number}} a été livrée. Tout est en ordre ? S'il manque quelque chose ou si un article est abîmé ou erroné, répondez avec une photo : nous le remplaçons ou le remboursons.

## referral
Objet : {{product_name}} pourrait servir à quelqu'un que vous connaissez ?
Bonjour {{customer_name}},
{{referred_line}}
Si un proche commande avec votre lien, {{referral_reward}}. Nous vous l'envoyons une fois sa commande livrée.
Votre lien : {{referral_url}}
Merci de lui préciser que vous y gagnez aussi quelque chose.

## winback
Objet : du nouveau chez {{store_name}}
Bonjour {{customer_name}},
Votre dernière commande ({{product_name}}) remonte à quelque temps. {{whats_new_line}}
{{offer_line}}
La boutique : {{store_url}}
Quelque chose vous a déplu la dernière fois ? Dites-le-nous, nous lisons toutes les réponses.

## email_footer
{{legal_name}}, {{legal_address}}
Vous recevez cet e-mail suite à votre inscription sur {{store_url}} le {{consent_date}}. Se désinscrire : {{unsubscribe_url}}

## whatsapp_optout
Répondez STOP pour ne plus recevoir nos offres.
