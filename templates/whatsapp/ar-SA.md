<!--
رسائل خدمية (utility) بدون عروض أو أكواد. التكلفة [F:whatsapp.utility.sa.2027] [F:whatsapp.utility.ae.2027].
نص الموافقة يذكر اسم المتجر [F:whatsapp.optin.statement] [F:whatsapp.optin.name]. الرد الحر داخل نافذة [F:whatsapp.service.window] فقط.
التوقيت: cod_confirm فورا، cod_reminder بعد 3 ساعات، cod_call_script بمواعيد rb.cod خطوة 3 (tactic.cod.confirm-before-ship)، وبدون رد حتى آخر مكالمة: cod_no_answer وليس cod_cancelled، failed_attempt خلال ساعتين إلى 4 (tactic.cod.rescue-first-failed-attempt).
تأخير أكثر من [F:sa.delivery.late.days] يعطي العميل حق الإلغاء. تصلح للإمارات أيضا؛ أضف نسخة en لغير الناطقين بالعربية.
تطبيق WhatsApp Business العادي بدون أزرار: مكان سطر Buttons يُكتب "يكفي الرد برقم: 1 تأكيد الطلب، 2 تعديل، 3 إلغاء" بنفس ترتيب الأزرار. رقم وحده = ذلك الاختيار، وأي رد آخر يقرأه شخص. الأزرار تحتاج WhatsApp Business Platform (API).
price_reply لمن سأل عن السعر: السعر في أول سطر.
-->
## price_reply
حياك الله 👋 {{product_name}} بـ {{price}}، والتوصيل {{shipping_cost}}.
{{one_line_summary}}
الوصول بين {{delivery_from_date}} و{{delivery_to_date}}. الدفع: {{payment_methods}}. الإرجاع خلال {{return_window_days}} يوم من الاستلام.
{{fit_question}}
للطلب: الاسم والعنوان الوطني ورقم الجوال.

## cod_confirm
حياك الله {{customer_name}} 👋
معك {{store_name}}. وصلنا طلبك رقم {{order_number}}:
{{items}}
المبلغ عند الاستلام: {{order_total}} شامل التوصيل
العنوان: {{delivery_address}}
التوصيل المتوقع: {{delivery_date}}
نحتاج تأكيدك عشان نجهز الطلب.
Buttons: تأكيد الطلب | تعديل | إلغاء

## cod_reminder
مرحبا {{customer_name}}، طلبك رقم {{order_number}} بانتظار التأكيد. ما راح نشحنه إلا بعد تأكيدك، والإلغاء بدون أي رسوم.
Buttons: تأكيد الطلب | تعديل | إلغاء

## cod_call_script
1. السلام عليكم، معك {{agent_name}} من {{store_name}} بخصوص الطلب رقم {{order_number}}. الوقت مناسب؟
2. الطلب فيه {{items}}، والمبلغ عند الاستلام {{order_total}} شامل كل شيء. صحيح؟
3. العنوان المسجل {{delivery_address}}. فيه عنوان وطني أو موقع على الخريطة نرسله للمندوب؟
4. التوصيل المتوقع {{delivery_date}}. يناسبك اليوم هذا؟
5. عند التردد: الإلغاء الآن بدون أي مشكلة.
النتيجة تُسجل: confirmed / changed / cancelled / no_answer. بعد محاولتين بدون رد: لا يُشحن الطلب.

## cod_confirmed
تم تأكيد طلبك رقم {{order_number}}. المبلغ عند الاستلام {{order_total}}، والتوصيل المتوقع {{delivery_date}}. رقم التتبع يوصلك أول ما يخرج الطلب للشحن.

## cod_cancelled
تم إلغاء الطلب رقم {{order_number}} حسب رغبتك، وما عليك أي مبلغ. إذا كان السبب شيء نقدر نعالجه، يسعدنا نسمع منك هنا.

## cod_no_answer
لم يصلنا تأكيد، فتم إلغاء الطلب رقم {{order_number}} وما عليك أي مبلغ. إذا ما زال مطلوبا، تكفي رسالة هنا ونجهزه.

## cod_deposit_request
مرحبا {{customer_name}}. الطلب رقم {{order_number}} يحتاج دفع رسوم الشحن مقدما ({{deposit_amount}}) قبل الإرسال، وتُخصم من المبلغ الإجمالي. السبب: {{deposit_reason}}.
الدفع عن طريق {{deposit_method}}. إذا ما وصل الطلب بسبب من عندنا، يرجع لك المبلغ كامل. والإلغاء متاح بدون رسوم.
Buttons: تم الدفع | إلغاء الطلب

## order_confirmed
شكرا {{customer_name}}، استلمنا طلبك رقم {{order_number}} وتم الدفع ({{order_total}}).
{{items}}
التوصيل المتوقع: {{delivery_date}}. الفاتورة على بريدك، وأي تعديل قبل الشحن ممكن برسالة هنا.

## shipped
طلبك رقم {{order_number}} خرج مع {{courier_name}}. رقم التتبع {{tracking_number}}، ورابط التتبع: {{tracking_url}}
التوصيل المتوقع {{delivery_date}}. لأي استفسار، تكفي رسالة هنا.

## delivery_day
صباح الخير {{customer_name}} ☀️ طلبك رقم {{order_number}} خارج للتوصيل اليوم مع {{courier_name}}.
المبلغ المطلوب: {{amount_due}}
نرجو أن يكون الجوال متاحا. وإذا اليوم ما يناسبك، نغير الموعد من الأزرار تحت.
Buttons: مناسب | موعد آخر | تغيير العنوان

## failed_attempt
مرحبا {{customer_name}}. سجلت شركة الشحن أن الطلب رقم {{order_number}} ما تم تسليمه اليوم، والسبب المكتوب: {{courier_reason}}.
إذا ما تواصل معك أحد، تكفي رسالة هنا ونراجع معهم. وش الأنسب لك؟
Buttons: موعد آخر | تغيير العنوان | إلغاء

## refused_parcel
مرحبا {{customer_name}}. بلغتنا شركة الشحن أن الطلب رقم {{order_number}} ما تم استلامه وراجع لنا. ما عليك أي مبلغ.
يهمنا نعرف السبب حتى نعالجه: المنتج، السعر، التأخير، أو التوصيل؟ وإذا صار لبس والطلب ما زال مطلوب، نرسله مرة ثانية.
Buttons: ما زلت أحتاجه | لا أحتاجه | صارت مشكلة
