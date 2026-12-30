<!--
TASLAK / DRAFT, HAVE A LOCAL PROFESSIONAL REVIEW. Remove this block only after the review.
Cayma [F:tr.return.days]; bildirilmezse süre uzar [F:tr.return.no_notice_years]; teslim [F:tr.delivery.max_days]; iade kargosu [F:tr.return.shipping] [F:tr.return.shipping.no_carrier]; hijyen [F:tr.return.hygiene]; kurallar [F:tr.return.rules.effective].
KDV [F:tr.kdv.standard] [F:tr.kdv.textile]. ETBİS kaydı ilk satıştan önce [F:tr.etbis.notify_days] [F:tr.etbis.fine.min.2027].
Facts come from a legal publisher, not the Resmi Gazete: the two articles on return shipping seem to conflict, so the text below takes the safe side (free with the named carrier).
NOT IN FACTS (know-how, reviewer confirms): Ön Bilgilendirme Formu and Mesafeli Satış Sözleşmesi must also be shown at checkout; refund deadline; KVKK aydınlatma metni; İYS registration for marketing messages.
-->
## shipping
### Teslimat ve kargo
**Gönderim yeri:** {{ship_from_country}}.
**Süre:** Siparişinizi {{dispatch_days}} iş günü içinde {{courier_name}} firmasına teslim ederiz. Teslimat genellikle sonraki {{delivery_days_min}} ile {{delivery_days_max}} iş günü içinde tamamlanır. Toplam süre hiçbir durumda 30 günü geçmez.
**Ücret:** Kargo {{shipping_cost}}, kapıda ödeme bedeli {{cod_fee}}. İkisi de siparişi onaylamadan önce gösterilir. Fiyatlara KDV dahildir, kapıda ek ücret istenmez.
**Gecikme:** Teslim tarihinden önce size yazıp yeni tarihi bildiririz. Kabul etmezseniz siparişi iptal eder, ödediğiniz tutarın tamamını iade ederiz.

## returns
### Cayma hakkı ve iade
**14 gün:** Ürünü teslim aldığınız günden itibaren 14 gün içinde, gerekçe göstermeden ve cezai şart ödemeden sözleşmeden cayabilirsiniz.
**Nasıl:** {{support_email}} adresine veya {{support_whatsapp}} numarasına sipariş numaranızla birlikte yazmanız yeterli. Size bir iade kodu göndeririz.
**İade kargosu:** Ürünü bu kodla {{return_courier}} şubesine teslim ederseniz ücret ödemezsiniz. Bulunduğunuz yerde şubesi yoksa ürünü adresinizden ek ücret almadan aldırırız.
**Para iadesi:** Ödeme yaptığınız yöntemle, {{refund_days}} gün içinde. Kapıda ödemelerde tutar, sizin bildireceğiniz IBAN'a gönderilir.
**Cayma hakkı dışında kalanlar:** Sizin isteğinize göre hazırlanan ürünler, ambalajı açılmış hijyen ürünleri ve {{return_exclusions}}.
**Kusurlu, hasarlı veya yanlış ürün:** Fotoğraf göndermeniz yeterli. Değişim ya da tam iade, tüm masraflar bize ait.

## privacy
### Kişisel verileriniz, kısaca
**Veri sorumlusu:** {{legal_name}}, {{privacy_email}}.
**Neleri, neden işliyoruz:** Ad, adres, telefon, e-posta ve sipariş bilgilerinizi siparişi teslim etmek, fatura düzenlemek, size yanıt vermek ve dolandırıcılığı önlemek için. Kart bilgilerinizi ödeme kuruluşu işler, biz görmeyiz.
**Kimlerle paylaşıyoruz:** {{store_platform}}, {{payment_providers}}, depo veya tedarikçimiz ile kargo firması (ad, adres, telefon) ve pazarlama çerezlerine onay verirseniz {{ad_platforms}}. Yurt dışı: {{transfer_countries}}.
**Kampanya mesajları:** Yalnızca önceden onay verirseniz. İstediğiniz an "RET" yazarak ücretsiz durdurabilirsiniz.
**Saklama süresi:** Sipariş kayıtları {{order_retention}}, pazarlama verileri onayınızı geri alana kadar.
**Haklarınız:** Bilgi alma, düzeltme ve silme talepleriniz için {{privacy_email}}.
Son güncelleme: {{last_updated}}

## contact
### İletişim
{{legal_name}}
{{legal_address}}
MERSİS / Sicil no: {{registration_number}}
Vergi no: {{vat_id}}
Telefon: {{support_phone}}
WhatsApp: {{support_whatsapp}}
E-posta: {{support_email}}
Çalışma saatleri: {{support_hours}}. İş günlerinde {{reply_hours}} saat içinde yanıt veriyoruz.
