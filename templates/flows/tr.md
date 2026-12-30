<!--
Zamanlama, onay ve durdurma kuralları flows.toml dosyasında. Konu satırı yalnızca e-posta içindir.
Mesaj ücreti [F:whatsapp.marketing.tr.2027]; Click-to-WhatsApp reklamı sonrası ücretsiz pencere [F:whatsapp.fep.window].
NOT IN FACTS (know-how): Türkiye'de ticari ileti için önceden onay ve İYS kaydı gerekir, göndermeden önce doğrulayın.
Gerçek olmayan stok sayısı, geri sayım veya "son fırsat" yazılmaz.
-->
## welcome
Konu: {{store_name}} mağazasına hoş geldiniz
Merhaba {{customer_name}} 👋
Kaydolduğunuz için teşekkürler. {{store_focus}} satıyoruz. Ürünler {{ship_from_country}} çıkışlı, genellikle {{delivery_days_min}} ile {{delivery_days_max}} iş günü içinde elinizde. İade süresi {{return_window_days}} gün.
{{offer_line}}
Almadan önce sormak istediğiniz bir şey varsa bu mesaja yazın, ekibimizden biri yanıtlar.

## cart
Konu: {{product_name}} sepetinizde duruyor
Merhaba {{customer_name}}, {{product_name}} sepetinizde kaldı. Kargo dahil toplam {{order_total}}, tahmini teslim {{delivery_date}}, iade süresi {{return_window_days}} gün.
Sepetiniz: {{cart_url}}
Aklınıza takılan bir şey varsa buradan sorabilirsiniz. Vazgeçtiyseniz sorun değil, başka hatırlatma göndermeyeceğiz.

## delivered_check
Konu: {{order_number}} numaralı siparişiniz sorunsuz ulaştı mı?
Merhaba {{customer_name}}, kargo firması {{order_number}} numaralı siparişi teslim ettiğini bildirdi. Her şey yolunda mı? Eksik, hasarlı veya yanlış bir şey varsa fotoğrafını buraya gönderin, değiştirelim ya da ücretini iade edelim.

## referral
Konu: {{product_name}} tanıdığınız birinin işine yarar mı?
Merhaba {{customer_name}}, {{referred_line}}
Bağlantınızla sipariş veren her arkadaşınız için {{referral_reward}}. Ödülü, arkadaşınızın siparişi teslim edildikten sonra gönderiyoruz.
Bağlantınız: {{referral_url}}
Lütfen arkadaşınıza sizin de ödül kazandığınızı söyleyin.

## winback
Konu: {{store_name}} mağazasında yenilikler
Merhaba {{customer_name}}, son siparişinizin ({{product_name}}) üzerinden epey zaman geçti. {{whats_new_line}}
{{offer_line}}
Mağaza: {{store_url}}
Geçen sefer hoşunuza gitmeyen bir şey olduysa buradan yazın, hepsini okuyoruz.

## email_footer
{{legal_name}}, {{legal_address}}
Bu e-postayı {{consent_date}} tarihinde {{store_url}} üzerinden kaydolduğunuz için alıyorsunuz. Listeden çıkmak için: {{unsubscribe_url}}

## whatsapp_optout
Kampanya mesajı almak istemiyorsanız RET yazın.
