<!--
رسائل لأسبوع السيولة فيه ضيقة أو محجوزة. شغّل `python3 -m playbook cash state/cash.toml` أول، وكل تاريخ ومبلغ هنا يطلع منه.
لا توعد إلا بالشيء اللي تقدر تدفعه لو الفلوس المحجوزة ما وصلت. الرد على البوابة مرة وحدة وكامل [F:shopify.payments.terms.info_hold].
-->
## supplier_split_payment
السلام عليكم {{contact_name}}، نبي {{order_qty}} حبة من {{product_name}} على دفعتين. نحول اليوم {{first_payment}} مقابل {{first_lot_qty}} حبة توصل قبل {{first_arrival_date}}، ونحول {{second_payment}} يوم {{second_payment_date}} للباقي. نحتاج تأكيد مكتوب: سعر الحبة {{quoted_price}}، وموعد كل دفعة، والفاتورة.

## supplier_ask_terms
السلام عليكم {{contact_name}}، كل طلباتنا من {{first_order_date}} مدفوعة في وقتها. من هالطلب نبي مهلة {{credit_days}} يوم على نصف المبلغ. إذا صعب، كم الكمية أو المدة اللي تحتاجونها عشان توافقون؟

## supplier_late_payment
السلام عليكم {{contact_name}}، دفعتنا {{amount_due}} بتوصلكم يوم {{new_payment_date}} بدل {{due_date}}، والسبب: {{delay_reason}}. نبلغكم من اليوم عشان ترتبون أموركم. {{open_orders_line}}

## gateway_hold_reply
حساب التاجر {{merchant_id}}. التحويلات موقوفة من {{hold_start_date}}. مرفق في ملف واحد: السجل التجاري أو وثيقة العمل الحر، هوية المالك، فواتير المورد لآخر {{invoice_period}}، سياسة الاسترجاع، وأرقام تتبع كل الطلبات المفتوحة. نرجو الرد كتابيا على: 1) سبب الإيقاف، 2) المبلغ المحجوز، 3) تاريخ الصرف، 4) أي مستند ناقص.

## gateway_hold_followup
حساب التاجر {{merchant_id}}، رقم الطلب {{case_number}}. أرسلنا كل المستندات يوم {{sent_date}}. الحين {{delivered_share}} من الطلبات المفتوحة تم توصيلها. نرجو تأكيد تاريخ الصرف أو توضيح الخطوة الباقية.

## courier_cash_late
السلام عليكم {{contact_name}}، مبالغ {{parcel_count}} شحنة تم تسليمها، بمجموع {{amount_due}}، كان موعدها {{due_date}}. مرفق كشف بأرقام التتبع. نرجو التحويل قبل {{new_payment_date}} أو تحديد الشحنات اللي عليها ملاحظة. إلى ذاك الوقت الشحنات الجديدة بتروح مع شركة ثانية.
