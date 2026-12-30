<!--
رسايل لأسبوع الفلوس فيه قليلة أو محجوزة. شغّل `python3 -m playbook cash state/cash.toml` الأول، وكل تاريخ ومبلغ هنا بيطلع منه.
ماتوعدش غير باللي تقدر تدفعه لو الفلوس المحجوزة ما جاتش. الرد على بوابة الدفع مرة واحدة وكامل [F:shopify.payments.terms.info_hold].
-->
## supplier_split_payment
السلام عليكم {{contact_name}}، محتاجين {{order_qty}} قطعة من {{product_name}} على دفعتين. هنحول النهارده {{first_payment}} مقابل {{first_lot_qty}} قطعة توصل قبل {{first_arrival_date}}، و{{second_payment}} يوم {{second_payment_date}} للباقي. محتاجين تأكيد مكتوب: سعر القطعة {{quoted_price}}، وميعاد كل دفعة، والفاتورة.

## supplier_ask_terms
السلام عليكم {{contact_name}}، كل طلباتنا من {{first_order_date}} مدفوعة في ميعادها. من الطلبية دي محتاجين مهلة {{credit_days}} يوم على نص المبلغ. لو صعب، إيه الكمية أو المدة اللي تخليكم توافقوا؟

## supplier_late_payment
السلام عليكم {{contact_name}}، دفعتنا {{amount_due}} هتوصل يوم {{new_payment_date}} بدل {{due_date}}، والسبب: {{delay_reason}}. بنبلغكم من دلوقتي عشان ترتبوا نفسكم. {{open_orders_line}}

## gateway_hold_reply
حساب التاجر {{merchant_id}}. التحويلات موقوفة من {{hold_start_date}}. مرفق في ملف واحد: السجل والبطاقة الضريبية، بطاقة المالك، فواتير المورد لآخر {{invoice_period}}، سياسة الاسترجاع، وأرقام تتبع كل الأوردرات المفتوحة. برجاء الرد كتابة على: 1) سبب الإيقاف، 2) المبلغ المحجوز، 3) تاريخ الصرف، 4) أي مستند ناقص.

## gateway_hold_followup
حساب التاجر {{merchant_id}}، رقم الشكوى {{case_number}}. بعتنا كل المستندات يوم {{sent_date}}. دلوقتي {{delivered_share}} من الأوردرات المفتوحة اتسلمت. برجاء تأكيد تاريخ الصرف أو توضيح الخطوة اللي لسه باقية.

## courier_cash_late
السلام عليكم {{contact_name}}، تحصيل {{parcel_count}} شحنة اتسلمت، بإجمالي {{amount_due}}، كان ميعاده {{due_date}}. مرفق كشف بأرقام التتبع. برجاء التحويل قبل {{new_payment_date}} أو تحديد الشحنات اللي عليها ملاحظة. لحد وقتها الشحنات الجديدة هتروح مع شركة تانية.
