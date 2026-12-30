<!--
D'abord la solution, ensuite l'explication ; ne jamais accuser le fournisseur ou le transporteur.
Rétractation [F:eu.consumer.withdrawal_days], garantie [F:eu.consumer.legal_guarantee].
Remboursement partiel en gardant l'article : toujours à côté de la solution complète (tactic.returns.partial-refund-keep).
Demande d'avis : même texte pour tous, 5 à 7 jours après la livraison (tactic.page.first-five-reviews), récompense jamais liée à la note.
NOT IN FACTS: French rules on publishing online reviews and on consent for review emails (know-how, reviewer confirms).
-->
## being_prepared
Objet : votre commande {{order_number}}
Bonjour {{customer_name}},
Votre commande {{order_number}} est en préparation et partira au plus tard le {{promised_date}}. Vous recevrez le numéro de suivi par e-mail dès son départ.
{{agent_name}}, {{store_name}}

## on_the_way
Objet : votre commande {{order_number}} est en route
Bonjour {{customer_name}},
Votre commande {{order_number}} est partie le {{ship_date}} avec {{courier_name}} et devrait arriver d'ici le {{expected_by}}. Pour la suivre : {{tracking_url}}
Si elle n'est pas là à cette date, écrivez-moi et je relance le transporteur.
{{agent_name}}, {{store_name}}

## other_address
Objet : votre message
Bonjour,
Je veux bien vous aider. Pour protéger les données de nos clients, je ne peux parler d'une commande qu'avec l'adresse qui a servi à la passer. Merci de nous réécrire depuis cette adresse, avec le numéro de commande.
{{agent_name}}, {{store_name}}

## address_missing
Objet : votre commande {{order_number}} : il nous manque votre adresse complète
Bonjour {{customer_name}},
Nous voulons expédier votre commande {{order_number}}, mais l'adresse est incomplète. Répondez-nous avec le numéro et la rue, le code postal, la ville et un numéro de téléphone pour le livreur. Votre colis part juste après.
Sans réponse d'ici le {{reply_deadline}}, nous annulons la commande et vous remboursons en totalité.
{{agent_name}}, {{store_name}}

## late_before_shipping
Objet : votre commande {{order_number}} a du retard, à vous de choisir
Bonjour {{customer_name}},
Nous ne pourrons pas expédier votre commande {{order_number}} avant le {{promised_date}}. {{delay_reason}} La nouvelle date est le {{new_date}}.
Si elle vous convient, répondez simplement à ce message. Sinon, nous annulons et remboursons {{order_total}} en totalité. Sans réponse de votre part d'ici le {{reply_deadline}}, nous annulons et remboursons automatiquement.
Toutes nos excuses pour ce contretemps.
{{agent_name}}, {{store_name}}

## late_in_transit
Objet : où en est votre commande {{order_number}}
Bonjour {{customer_name}},
Votre colis est chez {{courier_name}}. Dernière étape connue : {{last_scan}}. Nous avons ouvert une enquête auprès du transporteur. Je vous réécris le {{next_update_date}}, même s'il n'y a rien de nouveau.
S'il n'est pas arrivé le {{lost_date}}, vous choisissez : nouvel envoi ou remboursement intégral.
{{agent_name}}, {{store_name}}

## damaged_item
Objet : commande {{order_number}}, voici nos solutions
Bonjour {{customer_name}},
Toutes nos excuses, l'article n'aurait pas dû arriver dans cet état. Envoyez-nous une photo de l'article et une de l'emballage, puis choisissez :
1. Un remplacement, expédié sous {{dispatch_days}} jours ouvrés, à nos frais.
2. Un remboursement intégral de {{order_total}}.
Vous n'avez aucun frais de retour à payer.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Objet : commande {{order_number}}, vos options
Bonjour {{customer_name}},
Merci pour les photos. Votre droit à un remplacement ou à un remboursement intégral reste entier. Si vous préférez garder l'article malgré tout, nous pouvons vous rembourser {{partial_refund}}. Que préférez-vous : remplacement, remboursement intégral, ou garder l'article avec {{partial_refund}} remboursés ?
{{agent_name}}, {{store_name}}

## wrong_item
Objet : commande {{order_number}}, erreur de notre part
Bonjour {{customer_name}},
Nous vous avons envoyé le mauvais article, l'erreur vient de nous. Le bon ({{items}}) part sous {{dispatch_days}} jours ouvrés. Pour l'autre, vous recevrez une étiquette de retour prépayée. Vous préférez être remboursé ? Nous vous rendons {{order_total}}.
{{agent_name}}, {{store_name}}

## refund_done
Objet : remboursement de la commande {{order_number}}
Bonjour {{customer_name}},
Nous avons remboursé {{refund_amount}} par {{refund_method}} le {{refund_date}}, référence {{refund_reference}}. Si le montant n'apparaît pas d'ici le {{refund_expected_by}}, écrivez-moi et je vous enverrai le justificatif.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Objet : retour de la commande {{order_number}}
Bonjour {{customer_name}},
C'est bien noté. Renvoyez l'article avant le {{return_deadline}} à {{return_address}}, avec votre numéro de commande dans le colis. Pour un changement d'avis, les frais de retour sont à votre charge. Le remboursement intervient sous {{refund_days}} jours à compter de votre rétractation ; nous pouvons attendre d'avoir reçu l'article ou votre preuve d'expédition.
{{agent_name}}, {{store_name}}

## outside_policy
Objet : votre demande, commande {{order_number}}
Bonjour {{customer_name}},
Le délai de rétractation a pris fin le {{return_deadline}} ; nous ne pouvons donc plus reprendre l'article pour un changement d'avis. Si l'article présente un défaut, c'est différent : décrivez-le et joignez une photo, la garantie légale s'applique toujours.
{{agent_name}}, {{store_name}}

## review_request
Objet : que pensez-vous de {{product_name}} ?
Bonjour {{customer_name}},
Vous avez {{product_name}} depuis quelques jours. Votre avis, positif ou non, aide les autres acheteurs. Une photo est la bienvenue : {{review_url}}
{{review_incentive_line}}
Nous publions tous les avis authentiques, y compris les critiques. En cas de problème, répondez ici : nous le réglerons dans tous les cas.
{{agent_name}}, {{store_name}}

## review_reply_negative
Merci pour votre franchise, {{customer_name}}. {{what_went_wrong}} Depuis, nous avons {{action_taken}}. Nous vous avons écrit en privé pour un remplacement ou un remboursement. Votre avis reste en ligne.
