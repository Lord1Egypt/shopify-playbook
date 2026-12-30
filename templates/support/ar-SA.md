<!--
نبدأ بالحل ثم التوضيح، ولا نلوم المورد أو شركة الشحن.
تأخير أكثر من [F:sa.delivery.late.days] يعطي حق الإلغاء واسترداد المبلغ؛ الاسترجاع [F:sa.return.days]؛ الإمارات [F:ae.return.window].
رد جزء من المبلغ مع الاحتفاظ بالمنتج: يُعرض مع الحل الكامل وليس بدلا منه (tactic.returns.partial-refund-keep).
طلب التقييم موحد لكل المشترين بعد 5 إلى 7 أيام (tactic.page.first-five-reviews)، والادعاء الكاذب ممنوع [F:sa.ads.false_claims]. يحتاج موافقة مسبقة [F:sa.pdpl.marketing_consent].
-->
## being_prepared
مرحبا {{customer_name}}، طلبك رقم {{order_number}} قيد التجهيز ويطلع بحد أقصى {{promised_date}}. أول ما يتحرك يوصلك رقم التتبع.
معك {{agent_name}} من {{store_name}}.

## on_the_way
مرحبا {{customer_name}}، طلبك رقم {{order_number}} طلع يوم {{ship_date}} مع {{courier_name}}، والمتوقع يوصلك قبل {{expected_by}}. تقدر تتابعه هنا: {{tracking_url}}
إذا ما وصل إلى هذا اليوم، راسلني وأتابع معهم.
معك {{agent_name}} من {{store_name}}.

## other_address
مرحبا، يسعدني أساعدك. حفاظا على بيانات عملائنا، نتكلم عن الطلب فقط مع نفس الإيميل أو الرقم اللي تم الطلب منه. راسلنا منه مرة ثانية مع رقم الطلب.
معك {{agent_name}} من {{store_name}}.

## address_missing
مرحبا {{customer_name}}، نبي نرسل لك الطلب رقم {{order_number}} لكن العنوان ناقص. أرسل لنا المدينة والحي واسم الشارع ورقم المبنى أو العنوان الوطني ورقم جوال للمندوب، وبعدها الشحنة تطلع مباشرة.
إذا ما وصلنا ردك قبل {{reply_deadline}} نلغي الطلب ونرجع لك المبلغ كامل.
معك {{agent_name}} من {{store_name}}.

## late_before_shipping
مرحبا {{customer_name}}، نعتذر منك: الطلب رقم {{order_number}} ما راح يلحق موعد {{promised_date}}. {{delay_reason}} الموعد الجديد {{new_date}}.
إذا يناسبك نكمل، وإذا لا نلغيه ونرجع {{order_total}} كاملة. وإذا ما وصلنا ردك قبل {{reply_deadline}} نلغي الطلب ونرجع المبلغ تلقائيا.
معك {{agent_name}} من {{store_name}}.

## late_in_transit
مرحبا {{customer_name}}، الطلب رقم {{order_number}} مع {{courier_name}}، وآخر تحديث: {{last_scan}}. رفعنا لهم طلب متابعة، وراح أتواصل معك يوم {{next_update_date}} سواء فيه جديد أو لا.
إذا ما وصل قبل {{lost_date}}، الاختيار لك: طلب بديل أو استرجاع المبلغ كامل.
معك {{agent_name}} من {{store_name}}.

## damaged_item
مرحبا {{customer_name}}، نعتذر منك على وصول الطلب بهذه الحالة. نحتاج صورة للمنتج وصورة للتغليف، ثم الاختيار لك:
1. بديل يخرج خلال {{dispatch_days}} أيام عمل على حسابنا.
2. استرجاع المبلغ كامل: {{order_total}}.
ما عليك أي تكلفة إرجاع.
معك {{agent_name}} من {{store_name}}.

## damaged_keep_option
شكرا على الصور {{customer_name}}. حقك في البديل أو استرجاع المبلغ كامل قائم. وإذا كان المنتج يؤدي الغرض والأنسب لك الاحتفاظ به، نقدر نرجع لك {{partial_refund}} ويبقى عندك. وش الأنسب: بديل، المبلغ كامل، أو الاحتفاظ به مع {{partial_refund}}؟

## wrong_item
مرحبا {{customer_name}}، الخطأ من عندنا وأرسلنا منتج غير اللي طلبته. المنتج الصحيح ({{items}}) يخرج خلال {{dispatch_days}} أيام عمل، ونستلم الخطأ منك بدون أي تكلفة. وإذا استرجاع المبلغ أنسب لك، نرجع {{order_total}} كاملة.
معك {{agent_name}} من {{store_name}}.

## refund_done
مرحبا {{customer_name}}، تم إرجاع {{refund_amount}} إلى {{refund_method}} بتاريخ {{refund_date}}، ورقم العملية {{refund_reference}}. إذا ما ظهر المبلغ قبل {{refund_expected_by}}، تكفي رسالة هنا وأرسل لك إثبات التحويل.
معك {{agent_name}} من {{store_name}}.

## return_change_of_mind
مرحبا {{customer_name}}، ولا يهمك. يرسل المنتج إلى {{return_address}} قبل {{return_deadline}} مع رقم الطلب، بشرط أن يكون غير مستخدم. تكلفة الإرجاع عليك عند تغيير الرأي، ونرجع المبلغ خلال {{refund_days}} أيام من وصول المنتج.
معك {{agent_name}} من {{store_name}}.

## outside_policy
مرحبا {{customer_name}}، راجعت طلبك. انتهت مدة الاسترجاع بتاريخ {{return_deadline}}، فما نقدر نسترجعه بسبب تغيير الرأي. لكن إذا كان في المنتج نفسه عيب فالوضع مختلف: نحتاج وصف المشكلة مع صورة، وحقك محفوظ.
معك {{agent_name}} من {{store_name}}.

## review_request
مرحبا {{customer_name}}، مرت أيام على وصول {{product_name}}. رأيك يفيد غيرك، سواء إيجابي أو سلبي، والصورة تساعد أكثر: {{review_url}}
{{review_incentive_line}}
ننشر كل التقييمات الحقيقية حتى الناقدة منها. وإذا فيه مشكلة، نحن هنا ونحلها في كل الأحوال.
معك {{agent_name}} من {{store_name}}. لإيقاف الرسائل: كلمة "إيقاف".

## review_reply_negative
شكرا على صراحتك {{customer_name}}. {{what_went_wrong}} وقد {{action_taken}}. أرسلنا لك رسالة خاصة بخصوص البديل أو استرجاع المبلغ، وتقييمك يبقى منشورا كما هو.
