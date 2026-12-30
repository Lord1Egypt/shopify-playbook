<!--
Önce çözüm, sonra açıklama; suçu tedarikçiye veya kargoya atmayın.
Cayma [F:tr.return.days], iade kargosu [F:tr.return.shipping.no_carrier], en uzun teslim [F:tr.delivery.max_days].
Ürün müşteride kalsın + kısmi iade: her zaman tam çözümün yanında sunulur (tactic.returns.partial-refund-keep).
Yorum isteği tüm alıcılara aynı metinle, teslimden 5-7 gün sonra (tactic.page.first-five-reviews). Hediye puana bağlanamaz.
NOT IN FACTS: Türkiye yorum yönetmeliği ve ticari ileti onayı (İYS); kullanmadan önce kontrol edin (know-how).
-->
## being_prepared
Merhaba {{customer_name}}, {{order_number}} numaralı siparişiniz hazırlanıyor ve en geç {{promised_date}} tarihinde kargoya veriliyor. Yola çıkınca takip numarasını hemen göndereceğiz.
{{agent_name}}, {{store_name}}

## on_the_way
Merhaba {{customer_name}}, {{order_number}} numaralı siparişiniz {{ship_date}} tarihinde {{courier_name}} ile yola çıktı. En geç {{expected_by}} tarihinde elinizde olmasını bekliyoruz. Takip: {{tracking_url}}
O güne kadar ulaşmazsa yazın, firmayla ben ilgileneyim.
{{agent_name}}, {{store_name}}

## other_address
Merhaba, yardımcı olmak isterim. Müşterilerimizin bilgilerini korumak için bir sipariş hakkında yalnızca siparişin verildiği adresle yazışabiliyoruz. Bize o adresten, sipariş numaranızla birlikte tekrar yazar mısınız?
{{agent_name}}, {{store_name}}

## address_missing
Merhaba {{customer_name}}, {{order_number}} numaralı siparişinizi göndermek istiyoruz ama adres eksik. Mahalle, cadde veya sokak, bina ve daire numarası, ilçe, il ve kargo için telefon numaranızı yazar mısınız? Adres gelince paketiniz hemen yola çıkar.
{{reply_deadline}} tarihine kadar yanıt alamazsak siparişi iptal edip tutarın tamamını iade ederiz.
{{agent_name}}, {{store_name}}

## late_before_shipping
Merhaba {{customer_name}}, özür dileriz: {{order_number}} numaralı siparişi {{promised_date}} tarihine yetiştiremiyoruz. {{delay_reason}} Yeni tarih {{new_date}}.
Uygunsa bu tarihle devam edelim. Uygun değilse siparişi iptal edip {{order_total}} tutarını eksiksiz iade edelim. {{reply_deadline}} tarihine kadar yanıt alamazsak iptal ve iadeyi biz başlatırız.
{{agent_name}}, {{store_name}}

## late_in_transit
Merhaba {{customer_name}}, {{order_number}} numaralı siparişiniz {{courier_name}} firmasında, son hareket: {{last_scan}}. Firmaya araştırma talebi açtık. Yeni bir bilgi olsa da olmasa da {{next_update_date}} günü size tekrar yazacağım.
{{lost_date}} tarihine kadar ulaşmazsa seçim sizin: yeni gönderim ya da tam iade.
{{agent_name}}, {{store_name}}

## damaged_item
Merhaba {{customer_name}}, ürünün bu şekilde ulaşmasına üzüldük, özür dileriz. Ürünün ve kutunun birer fotoğrafını göndermeniz yeterli. Sonra seçim sizin:
1. {{dispatch_days}} iş günü içinde, masrafı bize ait yeni ürün.
2. {{order_total}} tutarında tam iade.
İade için hiçbir ücret ödemezsiniz.
{{agent_name}}, {{store_name}}

## damaged_keep_option
Fotoğraflar için teşekkürler {{customer_name}}. Yeni ürün ya da tam iade hakkınız aynen geçerli. Ürün işinizi görüyorsa ve sizde kalmasını isterseniz {{partial_refund}} iade edebiliriz. Hangisini tercih edersiniz: yeni ürün, tam iade, yoksa ürün sizde kalsın ve {{partial_refund}} iade mi?

## wrong_item
Merhaba {{customer_name}}, hata bizde: size yanlış ürün göndermişiz. Doğru ürün ({{items}}) {{dispatch_days}} iş günü içinde yola çıkıyor. Yanlış ürünü ücretsiz iade koduyla geri alacağız. Dilerseniz bunun yerine {{order_total}} tutarını iade edelim.
{{agent_name}}, {{store_name}}

## refund_done
Merhaba {{customer_name}}, {{refund_amount}} tutarındaki iadeyi {{refund_date}} tarihinde {{refund_method}} yöntemiyle yaptık. İşlem numarası {{refund_reference}}. {{refund_expected_by}} tarihine kadar hesabınızda görünmezse yazın, dekontu göndereyim.
{{agent_name}}, {{store_name}}

## return_change_of_mind
Merhaba {{customer_name}}, elbette iade edebilirsiniz. Ürünü {{return_deadline}} tarihine kadar {{return_courier}} şubesine {{return_code}} koduyla verin, kargo ücretsiz. İadeniz {{refund_days}} gün içinde yapılır.
{{agent_name}}, {{store_name}}

## outside_policy
Merhaba {{customer_name}}, talebinizi inceledim. Cayma süresi {{return_deadline}} tarihinde dolduğu için fikir değişikliğiyle iade alamıyoruz. Ürünün kendisinde bir kusur varsa durum farklı: sorunu bir fotoğrafla anlatın, yasal haklarınız geçerlidir.
{{agent_name}}, {{store_name}}

## review_request
Merhaba {{customer_name}}, {{product_name}} birkaç gündür sizde. Olumlu ya da olumsuz, görüşünüz diğer alıcılara yardımcı olur. Fotoğraf eklerseniz daha da iyi: {{review_url}}
{{review_incentive_line}}
Eleştirel olanlar dahil bütün gerçek yorumları yayınlıyoruz. Bir sorun varsa buradan yazın, her durumda çözeriz.
{{agent_name}}, {{store_name}}. Mesaj almak istemiyorsanız RET yazın.

## review_reply_negative
Açık sözlülüğünüz için teşekkürler {{customer_name}}. {{what_went_wrong}} Bunun üzerine {{action_taken}}. Değişim veya iade için size özelden yazdık. Yorumunuz yayında kalacak.
