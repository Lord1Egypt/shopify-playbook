<!--
رسائل utility مش marketing: مفيهاش عروض ولا أكواد خصم. تكلفة الرسالة [F:whatsapp.utility.eg.2027].
نص الموافقة على الاستلام يذكر اسم المتجر [F:whatsapp.optin.statement] [F:whatsapp.optin.name]. الرد الحر جوه نافذة [F:whatsapp.service.window] بس.
cod_confirm فورا بعد الأوردر، cod_reminder بعد 3 ساعات، cod_call_script بمواعيد rb.cod خطوة 3 (tactic.cod.confirm-before-ship). من غير رد لحد آخر مكالمة: cod_no_answer، مش cod_cancelled. failed_attempt خلال ساعتين لـ 4 (tactic.cod.rescue-first-failed-attempt).
البضاعة المرفوضة شحنها على التاجر [F:bosta.refused.shipping.liability.eg]: ما تطلبش الشحن من العميل إلا لو السياسة كاتبة كده قبل الشراء.
الصياغة محايدة، ما تخمنش العميل راجل ولا ست من الاسم.
تطبيق WhatsApp Business العادي مالوش أزرار: بدل سطر Buttons يتكتب "الرد برقم يكفي: 1 تأكيد الأوردر، 2 تعديل، 3 إلغاء"، بنفس ترتيب الأزرار. رقم من غير كلام = الاختيار ده، وأي رد تاني يقراه بني آدم. الأزرار نفسها محتاجة WhatsApp Business Platform (API).
price_reply رد على اللي سأل "بكام؟": السعر في أول سطر، ومن غير "تعالى خاص".
-->
## price_reply
أهلا 👋 {{product_name}} بـ {{price}}، والشحن {{shipping_cost}}.
{{one_line_summary}}
التوصيل من {{delivery_from_date}} لـ {{delivery_to_date}}. الدفع: {{payment_methods}}. الاسترجاع خلال {{return_window_days}} يوم من الاستلام.
{{fit_question}}
الأوردر محتاج: الاسم، والعنوان بالتفصيل، ورقم موبايل.

## cod_confirm
أهلا {{customer_name}} 👋
معاك {{store_name}}. وصلنا أوردر رقم {{order_number}}:
{{items}}
المطلوب عند الاستلام: {{order_total}} شامل الشحن
العنوان: {{delivery_address}}
التوصيل المتوقع: {{delivery_date}}
محتاجين تأكيد من حضرتك عشان نجهزه.
Buttons: تأكيد الأوردر | تعديل | إلغاء

## cod_reminder
أهلا {{customer_name}}، أوردر {{order_number}} لسه مستني التأكيد. مش هنشحنه غير لما تأكيدك يوصل، والإلغاء مفيش فيه أي مشكلة.
Buttons: تأكيد الأوردر | تعديل | إلغاء

## cod_call_script
1. السلام عليكم، مع حضرتك {{agent_name}} من {{store_name}}. بكلم حضرتك بخصوص أوردر {{order_number}}، الوقت مناسب؟
2. الأوردر فيه {{items}}، والمبلغ عند الاستلام {{order_total}} شامل الشحن. كده تمام؟
3. العنوان عندي {{delivery_address}}. فيه علامة مميزة أو رقم تاني للمندوب؟
4. التوصيل المتوقع {{delivery_date}}. اليوم ده مناسب؟
5. لو في أي تردد: الإلغاء دلوقتي عادي جدا، ونقدر نلغيه حالا.
النتيجة تتسجل: confirmed / changed / cancelled / no_answer. بعد محاولتين من غير رد: ما يتشحنش.

## cod_confirmed
تمام يا {{customer_name}}، أوردر {{order_number}} اتأكد. المطلوب عند الاستلام {{order_total}}، والتوصيل المتوقع {{delivery_date}}. هنبعت رقم المتابعة أول ما يخرج للشحن.

## cod_cancelled
اتلغى أوردر {{order_number}} زي ما طلبت، ومفيش أي مبلغ عليك. لو السبب حاجة نقدر نصلحها، رسالة هنا كفاية وهنرد عليها.

## cod_no_answer
ما وصلناش تأكيد، فأوردر {{order_number}} اتلغى ومفيش أي مبلغ عليك. لو لسه مطلوب، رسالة هنا كفاية ونجهزه.

## cod_deposit_request
أهلا {{customer_name}}. أوردر {{order_number}} محتاج دفع الشحن مقدما ({{deposit_amount}}) قبل ما نبعته، والمبلغ ده بيتخصم من الإجمالي. السبب: {{deposit_reason}}.
الدفع على {{deposit_method}}. لو الأوردر ما وصلش بسبب عندنا، المبلغ بيرجع كامل. الإلغاء متاح من غير أي مصاريف.
Buttons: تم الدفع | إلغاء الأوردر

## order_confirmed
شكرا {{customer_name}}، وصلنا أوردر {{order_number}} والدفع تم ({{order_total}}).
{{items}}
التوصيل المتوقع: {{delivery_date}}. الفاتورة على إيميلك، وأي تعديل قبل الشحن ممكن برسالة هنا.

## shipped
أوردر {{order_number}} خرج مع {{courier_name}}. رقم المتابعة {{tracking_number}}، ورابط المتابعة: {{tracking_url}}
التوصيل المتوقع {{delivery_date}}. لأي سؤال، رسالة هنا كفاية.

## delivery_day
صباح الخير {{customer_name}} ☀️ أوردر {{order_number}} خارج للتوصيل النهارده مع {{courier_name}}.
المطلوب: {{amount_due}}
يا ريت الموبايل يبقى متاح. لو النهارده مش مناسب، نغير المعاد من الأزرار تحت.
Buttons: مناسب | معاد تاني | تغيير العنوان

## failed_attempt
أهلا {{customer_name}}. شركة الشحن سجلت إن أوردر {{order_number}} ما اتسلمش النهارده، والسبب المكتوب: {{courier_reason}}.
لو محدش كلمك أو جالك، رسالة هنا كفاية وهنراجع معاهم. إيه الأنسب ليك؟
Buttons: معاد تاني | تغيير العنوان | إلغاء

## refused_parcel
أهلا {{customer_name}}. شركة الشحن بلّغتنا إن أوردر {{order_number}} ما اتاخدش وراجع لنا. مفيش أي مبلغ عليك.
يهمنا نعرف السبب عشان نصلحه: المنتج، السعر، التأخير، ولا المندوب؟ ولو حصل لبس والأوردر لسه مطلوب، ممكن نبعته تاني.
Buttons: ابعتوه تاني | إلغاء نهائي | حصلت مشكلة
