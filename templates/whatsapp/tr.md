<!--
Hizmet (utility) mesajları: kampanya veya kod eklemeyin. Ücret [F:whatsapp.utility.tr.2027].
Onay metninde mağaza adı geçmeli [F:whatsapp.optin.statement] [F:whatsapp.optin.name]. Serbest yanıt yalnızca [F:whatsapp.service.window] penceresinde.
cod_confirm hemen, cod_reminder 3 saat sonra, cod_call_script rb.cod 3. adımdaki saatlerde, son aramaya da yanıt yoksa cod_cancelled değil cod_no_answer (tactic.cod.confirm-before-ship; Türkiye'de ölçülmedi), failed_attempt 2-4 saat içinde (tactic.cod.rescue-first-failed-attempt).
Toplam teslim süresi [F:tr.delivery.max_days] günü geçemez.
Ücretsiz WhatsApp Business uygulamasında düğme yok: Buttons satırı yerine, düğmelerle aynı sırada "Tek rakamla yanıt yeterli: 1 onay, 2 değişiklik, 3 iptal" yazılır. Yalnız rakam = o seçim; başka her yanıtı bir kişi okur. Düğmeler WhatsApp Business Platform (API) ister.
price_reply fiyat sorana yanıttır: fiyat ilk satırda.
-->
## price_reply
Merhaba 👋 {{product_name}} {{price}}, kargo {{shipping_cost}}.
{{one_line_summary}}
Teslimat {{delivery_from_date}} ile {{delivery_to_date}} arasında. Ödeme: {{payment_methods}}. İade teslimden sonra {{return_window_days}} gün içinde.
{{fit_question}}
Sipariş için ad soyad, açık adres ve telefon numarası yeterli.

## cod_confirm
Merhaba {{customer_name}} 👋
{{store_name}} olarak {{order_number}} numaralı siparişinizi aldık:
{{items}}
Kapıda ödenecek tutar: {{order_total}} (KDV ve kargo dahil)
Adres: {{delivery_address}}
Tahmini teslim: {{delivery_date}}
Hazırlamaya başlamak için onayınızı bekliyoruz.
Buttons: Onaylıyorum | Değiştir | İptal et

## cod_reminder
Merhaba {{customer_name}}, {{order_number}} numaralı siparişiniz onayınızı bekliyor. Onaylamadan kargoya vermiyoruz. Vazgeçtiyseniz iptal ücretsizdir.
Buttons: Onaylıyorum | Değiştir | İptal et

## cod_call_script
1. İyi günler, ben {{store_name}} mağazasından {{agent_name}}. {{order_number}} numaralı siparişiniz için arıyorum, müsait misiniz?
2. Siparişinizde {{items}} var, kapıda ödeyeceğiniz tutar kargo dahil {{order_total}}. Doğru mu?
3. Adresiniz {{delivery_address}} olarak kayıtlı. Kurye için bir tarif eklemek ister misiniz?
4. Tahmini teslim {{delivery_date}}. Sizin için uygun mu?
5. Kararsızsa: Şimdi iptal edebiliriz, hiç sorun değil.
Sonuç kaydı: confirmed / changed / cancelled / no_answer. İki denemede yanıt yoksa kargoya verilmez.

## cod_confirmed
Teşekkürler {{customer_name}}, {{order_number}} numaralı siparişiniz onaylandı. Kapıda ödenecek tutar {{order_total}}, tahmini teslim {{delivery_date}}. Kargoya verildiğinde takip numarasını göndereceğiz.

## cod_cancelled
İsteğiniz üzerine {{order_number}} numaralı siparişi iptal ettik, herhangi bir ödeme yapmanız gerekmiyor. Düzeltebileceğimiz bir sorun varsa buradan yazabilirsiniz.

## cod_no_answer
Onayınız bize ulaşmadığı için {{order_number}} numaralı sipariş iptal edildi, herhangi bir ödeme yapmanız gerekmiyor. Hâlâ istiyorsanız buraya yazmanız yeterli, hazırlarız.

## cod_deposit_request
Merhaba {{customer_name}}. {{order_number}} numaralı siparişi göndermeden önce kargo ücretini ({{deposit_amount}}) peşin almamız gerekiyor. Bu tutar toplamdan düşülür. Nedeni: {{deposit_reason}}.
Ödeme yöntemi: {{deposit_method}}. Sipariş bizden kaynaklanan bir nedenle ulaşmazsa tutarı eksiksiz iade ederiz. İptal ücretsizdir.
Buttons: Ödedim | Siparişi iptal et

## order_confirmed
Teşekkürler {{customer_name}}, {{order_number}} numaralı siparişinizi ve ödemenizi ({{order_total}}) aldık.
{{items}}
Tahmini teslim: {{delivery_date}}. Faturanız e-posta adresinize gönderildi. Kargoya vermeden önce değişiklik için buradan yazabilirsiniz.

## shipped
Siparişiniz ({{order_number}}) {{courier_name}} ile yola çıktı. Takip numarası {{tracking_number}}, takip bağlantısı: {{tracking_url}}
Tahmini teslim {{delivery_date}}. Sorunuz olursa buradan yazabilirsiniz.

## delivery_day
Günaydın {{customer_name}} ☀️ {{order_number}} numaralı siparişiniz bugün {{courier_name}} ile dağıtımda.
Ödenecek tutar: {{amount_due}}
Kurye arayabilir, telefonunuzun açık olmasını rica ederiz. Bugün uygun değilseniz şimdi yazın, günü değiştirelim.
Buttons: Uygun | Başka gün | Adres değişikliği

## failed_attempt
Merhaba {{customer_name}}. Kargo firması {{order_number}} numaralı siparişin bugün teslim edilemediğini bildirdi. Yazılan neden: {{courier_reason}}.
Sizi kimse aramadıysa veya gelmediyse lütfen bize söyleyin, firmayla görüşelim. Nasıl ilerleyelim?
Buttons: Başka gün | Adres değişikliği | İptal et

## refused_parcel
Merhaba {{customer_name}}. {{order_number}} numaralı siparişin teslim alınmadığını ve bize döndüğünü öğrendik. Ödemeniz gereken bir tutar yok.
Nedenini bilmek isteriz: ürün, fiyat, gecikme ya da kurye? Bir karışıklık olduysa ve ürünü hâlâ istiyorsanız yeniden gönderebiliriz.
Buttons: Hâlâ istiyorum | İstemiyorum | Sorun yaşadım
