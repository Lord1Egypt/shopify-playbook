<!--
تُملأ كل {{placeholder}} من سجل المنتج أو من عينة فعلية؛ القسم الذي لا معلومة له يُحذف كاملا.
كل ما يكتب هنا أو في الإعلان ملزم وجزء من العقد [F:sa.ads.binding]، والادعاء الكاذب ممنوع [F:sa.ads.false_claims].
return_window_days في السعودية لا يقل عن [F:sa.return.days]. في الإمارات المدة سياسة متجر [F:ae.return.window].
نسبة الضريبة [F:sa.vat.rate] [F:ae.vat.rate]. لو الشحن من خارج السعودية: الضريبة على كل شحنة [F:sa.import.vat_any_value].
التجميل لا يباع في السعودية قبل إدراجه [F:sa.cosmetics.listing].
أسطر اختيارية، والفارغ منها يُحذف مع سطره:
- {{tax_line}} = "السعر شامل ضريبة القيمة المضافة". فقط إذا البائع مسجل في الضريبة وله رقم ضريبي؛ حد التسجيل [F:sa.vat.threshold] [F:ae.vat.threshold]. غير مسجل: يُحذف السطر ولا تُذكر الضريبة في الصفحة.
- {{tracking_line}} = "رابط التتبع يوصلك في نفس الرسالة." فقط إذا شركة الشحن تعطي رابطا يفتح عند العميل، وتمت تجربته في الطلب التجريبي.
- {{seller_document_line}} = "سجل تجاري رقم ..." إذا عند البائع سجل باسمه، أو "وثيقة عمل حر رقم ..." إذا كانت هي مستنده. توثيق المتجر يقبل الاثنين [F:sa.store.auth.requirement]، والوثيقة للمواطنين السعوديين فقط [F:sa.freelance.nationality]، ونص النظام يطلب قيد المتجر في السجل التجاري [F:sa.store.commercial_register]: يُسأل المختص إذا كانت الوثيقة تكفي هذا النشاط. في الإمارات: "رخصة تجارية رقم ..." [F:ae.ecom.licence.required]. لا يُكتب رقم شخص آخر. لا سجل ولا وثيقة ولا رخصة: لا يُنشر المتجر، ولا يكفي حذف السطر.
-->
## title
{{product_name}}: {{main_use}}

## lead
{{lead_fact}}

## buy_box
**{{price}}**
{{tax_line}}
التوصيل: {{shipping_cost}}
رسوم الدفع عند الاستلام: {{cod_fee}}
يوصلك بين {{delivery_from_date}} و{{delivery_to_date}}، والشحن من {{ship_from_country}}
الاسترجاع: خلال {{return_window_days}} أيام من الاستلام

## what_it_does
- {{feature_1}}
- {{feature_2}}
- {{feature_3}}

## specs
| | |
|---|---|
| المقاس | {{dimensions}} |
| الوزن | {{weight}} |
| الخامة | {{materials}} |
| متوافق مع | {{compatibility}} |
| بلد الصنع | {{country_of_origin}} |
| العناية | {{care_instructions}} |

هذي القياسات أخذناها بأنفسنا من عينة عندنا بتاريخ {{sample_measured_date}}.

## in_the_box
محتويات العلبة: {{box_contents}}

## not_for
هذا المنتج ما يناسبك إذا {{not_suitable_for}}.

## delivery
نسلّم طلبك إلى {{courier_name}} خلال {{dispatch_days}} أيام عمل، ونبلغك على {{notify_channel}} أول ما يخرج. {{customs_statement}}
{{tracking_line}}

## returns
غيّرت رأيك؟ بلّغنا خلال {{return_window_days}} أيام من الاستلام، بشرط ما يكون المنتج مستخدم. وصلك تالف أو فيه عيب أو غير اللي طلبته؟ نحتاج صورة على واتساب {{support_whatsapp}}، والاستبدال أو استرجاع المبلغ على حسابنا.

## faq
**هل يناسب اللي عندي؟** {{compatibility_answer}}
**كم المبلغ النهائي؟** {{price}} + توصيل {{shipping_cost}} + {{cod_fee}} عند اختيار الدفع عند الاستلام. ما فيه أي رسوم ثانية.
**وش طرق الدفع؟** {{payment_methods}}
**وإذا تأخر الطلب؟** نتواصل معك قبل الموعد بموعد جديد، ومن حقك الإلغاء واسترجاع المبلغ كامل.
**من أنتم؟** {{legal_name}}. واتساب {{support_whatsapp}}.
{{seller_document_line}}

## reviews_empty
ما فيه تقييمات حتى الآن. ننشر فقط تقييمات من اشترى منا فعلا، الإيجابي منها والسلبي.

## meta_description
{{product_name}}: {{main_use}}. السعر {{price}}، والاسترجاع خلال {{return_window_days}} أيام.
