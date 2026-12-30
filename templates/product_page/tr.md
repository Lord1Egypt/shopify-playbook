<!--
Her {{placeholder}} ürün kaydından ya da elinizdeki numuneden doldurulur; bilgisi olmayan bölüm tamamen çıkarılır.
return_window_days en az [F:tr.return.days]; teslim süresi en fazla [F:tr.delivery.max_days].
İade kargo firması adıyla yazılmazsa alıcıdan iade ücreti istenemez [F:tr.return.shipping.no_carrier].
Hijyen ürünü ambalajı açılınca iade dışı kalabilir, bunu sayfada yazın [F:tr.return.hygiene]. Fiyat KDV dahil [F:tr.kdv.standard] [F:tr.kdv.textile].
-->
## title
{{product_name}}: {{main_use}}

## lead
{{lead_fact}}

## buy_box
**{{price}}** (KDV dahil)
Kargo: {{shipping_cost}}
Kapıda ödeme bedeli: {{cod_fee}}
Tahmini teslim: {{delivery_from_date}} ile {{delivery_to_date}} arası, gönderim yeri {{ship_from_country}}
İade: teslimden itibaren {{return_window_days}} gün

## what_it_does
- {{feature_1}}
- {{feature_2}}
- {{feature_3}}

## specs
| | |
|---|---|
| Ölçüler | {{dimensions}} |
| Ağırlık | {{weight}} |
| Malzeme | {{materials}} |
| Uyumluluk | {{compatibility}} |
| Üretim yeri | {{country_of_origin}} |
| Bakım | {{care_instructions}} |

Bu ölçüleri {{sample_measured_date}} tarihinde elimizdeki numunede kendimiz aldık.

## in_the_box
Kutunun içinde: {{box_contents}}

## not_for
Şu durumda bu ürün size uygun değil: {{not_suitable_for}}.

## delivery
Siparişinizi {{dispatch_days}} iş günü içinde {{courier_name}} firmasına teslim ediyoruz. Takip bağlantısı size {{notify_channel}} üzerinden gelir.

## returns
Fikriniz değişirse teslimden itibaren {{return_window_days}} gün içinde gerekçe göstermeden iade edebilirsiniz. İadeyi {{return_courier}} ile, size vereceğimiz iade koduyla ücretsiz gönderirsiniz. Ürün hasarlı, kusurlu veya yanlış geldiyse {{support_email}} adresine fotoğraf göndermeniz yeterli.

## faq
**Bende olanla uyumlu mu?** {{compatibility_answer}}
**Toplam ne ödeyeceğim?** {{price}} + {{shipping_cost}} kargo; kapıda ödemede ayrıca {{cod_fee}}. Bunun dışında bir ödeme yok.
**Gecikirse ne olur?** Tarihten önce size yazıp yeni tarihi bildiririz. İsterseniz iptal edersiniz, ödediğiniz tutarın tamamı iade edilir.
**Siz kimsiniz?** {{legal_name}}, {{legal_address}}. İletişim: {{support_email}}.

## reviews_empty
Henüz yorum yok. Yalnızca bu ürünü bizden satın alanların yorumlarını yayınlıyoruz, olumlu da olsa olumsuz da.

## meta_description
{{product_name}}, {{main_use}}. {{price}} KDV dahil, {{return_window_days}} gün iade hakkı.
