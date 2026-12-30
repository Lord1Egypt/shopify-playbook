<!--
الحل الأول والشرح بعده، وما نرميش الغلط على المورد أو شركة الشحن.
المواعيد القانونية: رد الفلوس [F:eg.refund.deadline.days]، العيب [F:eg.return.defect.days]، التأخير [F:eg.delivery.late.days].
الاحتفاظ بالمنتج مع رد جزء: دايما جنب الحل الكامل مش بداله (tactic.returns.partial-refund-keep).
طلب التقييم لكل المشترين بنفس الصيغة بعد الاستلام بـ 5 لـ 7 أيام (tactic.page.first-five-reviews)، والهدية مش مربوطة بعدد النجوم. التقييم المزيف إعلان مضلل [F:eg.penalty.misleading_ads.max].
طلب التقييم رسالة تسويقية: لازم موافقة [F:eg.pdpl.marketing_consent].
-->
## being_prepared
أهلا {{customer_name}}، أوردر {{order_number}} بيتجهز وهيخرج في معاد أقصاه {{promised_date}}. أول ما يتحرك هيوصلك رقم التتبع.
معاك {{agent_name}} من {{store_name}}.

## on_the_way
أهلا {{customer_name}}، أوردر {{order_number}} خرج يوم {{ship_date}} مع {{courier_name}}، والمفروض يوصلك لحد {{expected_by}}. تقدر تتابعه من هنا: {{tracking_url}}
لو ما وصلش لحد اليوم ده، ابعتلي وأنا أتابع معاهم.
معاك {{agent_name}} من {{store_name}}.

## other_address
أهلا بيك، حابب أساعدك. عشان نحافظ على بيانات عملائنا، بنتكلم عن الأوردر بس مع نفس الإيميل أو الرقم اللي اتعمل بيه. ابعتلنا تاني منه ومعاه رقم الأوردر.
معاك {{agent_name}} من {{store_name}}.

## address_missing
أهلا {{customer_name}}، عايزين نبعتلك أوردر {{order_number}} بس العنوان ناقص. ابعتلنا المحافظة والمنطقة واسم الشارع ورقم العمارة والشقة وعلامة مميزة ورقم موبايل للمندوب، وأول ما يوصلنا الشحنة تطلع.
لو ما وصلناش رد لحد {{reply_deadline}} هنلغي الأوردر ونرجع اللي دفعته كامل.
معاك {{agent_name}} من {{store_name}}.

## late_before_shipping
أهلا {{customer_name}}، آسفين جدا: أوردر {{order_number}} مش هيلحق معاد {{promised_date}}. {{delay_reason}} المعاد الجديد {{new_date}}.
لو مناسب، نكمل عليه. لو لأ، نلغيه ونرجع {{order_total}} كاملة. لو ما وصلناش رد لحد {{reply_deadline}} هنلغيه ونرجع الفلوس من نفسنا.
معاك {{agent_name}} من {{store_name}}.

## late_in_transit
أهلا {{customer_name}}، أوردر {{order_number}} مع {{courier_name}}، وآخر حركة ليه: {{last_scan}}. فتحنا معاهم متابعة، وهكلمك تاني يوم {{next_update_date}} سواء في جديد أو لأ.
لو ما وصلش لحد {{lost_date}}، الاختيار ليك: أوردر جديد أو فلوسك ترجع كاملة.
معاك {{agent_name}} من {{store_name}}.

## damaged_item
أهلا {{customer_name}}، حقك علينا إن الأوردر وصل كده. محتاجين صورة للمنتج وصورة للعلبة، وبعدها الاختيار ليك:
1. بديل يخرج خلال {{dispatch_days}} يوم عمل على حسابنا.
2. فلوسك ترجع كاملة: {{order_total}}.
مفيش أي مصاريف إرجاع عليك.
معاك {{agent_name}} من {{store_name}}.

## damaged_keep_option
شكرا على الصور يا {{customer_name}}. حقك في بديل أو رد الفلوس كاملة قائم زي ما هو. ولو المنتج شغال والأنسب إنه يفضل معاك، ممكن نرجع {{partial_refund}} من غير إرجاع. إيه الأنسب: بديل، فلوسك كاملة، ولا يفضل معاك مع رد {{partial_refund}}؟

## wrong_item
أهلا {{customer_name}}، الغلط من عندنا: بعتنا منتج غير اللي طلبته. الصح ({{items}}) هيخرج خلال {{dispatch_days}} يوم عمل، والمندوب هياخد المنتج الغلط وهو جاي من غير أي مصاريف. ولو الأفضل فلوسك ترجع، نرجع {{order_total}} كاملة.
معاك {{agent_name}} من {{store_name}}.

## refund_done
أهلا {{customer_name}}، رجعنا {{refund_amount}} على {{refund_method}} يوم {{refund_date}}. رقم العملية {{refund_reference}}. لو ما ظهرتش لحد {{refund_expected_by}}، رسالة هنا كفاية وهبعت إثبات التحويل.
معاك {{agent_name}} من {{store_name}}.

## return_change_of_mind
أهلا {{customer_name}}، مفيش مشكلة. المنتج يرجع لـ {{return_address}} قبل {{return_deadline}} ومعاه رقم الأوردر، بحالته اللي استلمته بيها. شحن المرتجع عليك في حالة تغيير الرأي، والفلوس بترجع خلال {{refund_days}} أيام من وصول المنتج لينا.
معاك {{agent_name}} من {{store_name}}.

## outside_policy
أهلا {{customer_name}}، راجعت الطلب. فترة الإرجاع خلصت يوم {{return_deadline}}، فمش هنقدر نرجعه بسبب تغيير الرأي. لكن لو المنتج نفسه فيه عيب الموضوع مختلف: احكي لي اللي حصل ومعاه صورة، وحقك محفوظ.
معاك {{agent_name}} من {{store_name}}.

## review_request
أهلا {{customer_name}}، {{product_name}} معاك بقاله كام يوم. رأيك هيفيد اللي بيفكر يشتري، حلو أو وحش، ولو معاه صورة يبقى أحسن: {{review_url}}
{{review_incentive_line}}
بننشر كل التقييمات الحقيقية حتى اللي فيها انتقاد. ولو في مشكلة، إحنا هنا وهنحلها في كل الأحوال.
معاك {{agent_name}} من {{store_name}}. لإيقاف الرسائل: كلمة "إيقاف".

## review_reply_negative
شكرا على الصراحة يا {{customer_name}}. {{what_went_wrong}} وإحنا {{action_taken}}. بعتنا لحضرتك رسالة خاصة بخصوص البديل أو رد الفلوس، وتقييمك هيفضل منشور زي ما هو.
