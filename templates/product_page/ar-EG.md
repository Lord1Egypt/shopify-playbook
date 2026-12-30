<!--
املا كل {{placeholder}} من سجل المنتج أو من عينة في إيدك؛ القسم اللي مفيش له معلومة يتشال كله.
السعر والتوصيل هنا لازم يساووا الـ checkout والإعلان. الإعلان المضلل عليه غرامة [F:eg.penalty.misleading_ads.max].
مدة التوصيل لازم تتكتب قبل الدفع [F:eg.delivery.late.days]. return_window_days مينفعش تقل عن [F:eg.return.distance.days].
مصاريف التحصيل تبان هنا مش في آخر خطوة (tactic.checkout.total-cost-early).
سطور اختيارية، والفاضي منها يتشال بسطره:
- {{tax_line}} = "السعر شامل ضريبة القيمة المضافة". بس لو البائع مسجل في القيمة المضافة وبيطلّع فاتورة ضريبية؛ حد التسجيل [F:eg.vat.threshold]. مش مسجل: السطر يتشال ومفيش كلمة ضريبة في الصفحة ولا في الفاتورة.
- {{tracking_line}} = "رابط المتابعة هيوصلك في نفس الرسالة." بس لو شركة الشحن بتدّي رابط والأوردر التجريبي فتحه من موبايل عميل. مفيش رابط: السطر يتشال، ومتابعة الأوردر بالرسايل.
-->
## title
{{product_name}}: {{main_use}}

## lead
{{lead_fact}}

## buy_box
**{{price}}**
{{tax_line}}
الشحن: {{shipping_cost}}
الدفع عند الاستلام: {{cod_fee}}
التوصيل من {{delivery_from_date}} لـ {{delivery_to_date}}، والشحن طالع من {{ship_from_country}}
الإرجاع: خلال {{return_window_days}} يوم من الاستلام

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
| بيشتغل مع | {{compatibility}} |
| بلد الصنع | {{country_of_origin}} |
| العناية | {{care_instructions}} |

المقاسات دي إحنا قسناها بنفسنا على عينة عندنا يوم {{sample_measured_date}}.

## in_the_box
جوه العلبة: {{box_contents}}

## not_for
المنتج ده مش هيناسبك لو {{not_suitable_for}}.

## delivery
بنسلّم الأوردر لـ {{courier_name}} خلال {{dispatch_days}} يوم عمل، وبنبلغك على {{notify_channel}} أول ما يخرج.
{{tracking_line}}

## returns
غيّرت رأيك؟ بلّغنا خلال {{return_window_days}} يوم من الاستلام والمنتج بحالته. وصل مكسور أو فيه عيب أو مش هو؟ محتاجين صورة على واتساب {{support_whatsapp}}، والحل على حسابنا: بديل أو فلوسك ترجع، الاختيار ليك.

## faq
**هيناسب اللي عندي؟** {{compatibility_answer}}
**هدفع كام في الآخر؟** {{price}} + شحن {{shipping_cost}} + تحصيل {{cod_fee}} لو الدفع عند الاستلام. مفيش أي حاجة زيادة على كده.
**ينفع أفتح الأوردر قبل ما أدفع؟** {{open_before_pay_answer}}
**لو اتأخر؟** بنكلمك قبل المعاد بمعاد جديد، ومن حقك تلغي وفلوسك ترجع كاملة.
**إنتو مين؟** {{legal_name}}، {{legal_address}}. واتساب {{support_whatsapp}}.

## reviews_empty
لسه مفيش تقييمات. بننشر بس تقييمات ناس اشترت من عندنا فعلا، الحلو منها والوحش.

## meta_description
{{product_name}}: {{main_use}}. السعر {{price}} والشحن {{shipping_cost}}، والإرجاع خلال {{return_window_days}} يوم.
