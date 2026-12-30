<!--
Elinde mal olan ve bunu toptan (tek parti) ya da dükkanlara küçük partiler halinde satmak isteyenler için. Önce `python3 -m playbook stock` ile karar verin; docs/capital.md, "The owner already holds goods".
Sıra: üç alıcıya daha request_bid -> en iyisine hold_offer -> low_bid_reply veya refuse -> handover_receipt. small_lot_offer ve sample_note dükkanlar içindir.
1. Malın kaynağını gösteren belge veya markayı satma hakkı yoksa hiçbir mesaj göndermeyin. Bilinen her kusur ve son kullanma tarihi ilk mesajda yazılır.
2. Yazılı olarak var olmayan bir teklif, alıcı veya son tarih uydurmayın.
3. Aynı ürün grubunda çalışan işletmelere tek tek, elle yazın; bir kez hatırlatın. Hazır liste ve toplu gönderim yok (avoid.whatsapp-cold-blast). Tacir ve esnafa ticari ileti için ön onay aranmaz [F:tr.iys.b2b-exempt], ama gönderen İYS'ye kayıtlı olmalıdır [F:tr.iys.registration]. "Hayır" diyene bir daha yazmayın.
4. Mal, para mal sahibinin kendi hesabında göründükten veya nakit sayıldıktan sonra çıkar. Dekont görüntüsü ödeme değildir. Fazla ödeme yapıp "üstünü iade edin" diyen teklifi kabul etmeyin.
5. Teklifi kabul etmek, fiyat ve teslim mal sahibinin kararıdır: önce onay isteyin. İmzayı mal sahibi atar.
trade_tax_note: KDV dahil mi hariç mi açıkça yazılır; genel oran [F:tr.kdv.standard], ürüne göre değişebilir.
NOT IN FACTS (know-how, mali müşavir veya avukat teyit eder): fatura, sevk irsaliyesi, KDV mükellefi olmayanın stok satışı, ayıplı mal ve "görüldüğü gibi satılır" ifadesi.
-->
## request_bid
Merhaba {{buyer_name}}, ben {{seller_name}} adına {{agent_name}}. Elimizdeki malı tek parti olarak satıyoruz:
Ürün: {{lot_description}}
Adet: {{lot_qty}} ({{count_date}} sayımı)
Durumu: {{goods_condition}}
Belgeler: {{origin_papers}}
Yeri: {{lot_location}}
Fotoğraflar: {{lot_photos_url}}

İlgilenirseniz şu soruları buradan yazılı yanıtlamanızı rica ederiz:
1. Malın tamamı için fiyatınız nedir? Bir kısmını alacaksanız hangi kısım, kaça?
2. Teklifiniz hangi tarihe kadar geçerli?
3. Ödemeyi nasıl ve ne zaman yaparsınız? Malı ödemeden sonra teslim ediyoruz.
4. Yükleme ve nakliye kime ait?

Ödemeden önce malı görüp sayabilirsiniz. Aynı soruları birkaç alıcıya soruyoruz, {{decision_date}} tarihinde herkese dönüş yapacağız.

## hold_offer
Merhaba {{buyer_name}}, malı incelediğiniz için teşekkürler. Teklifinizi şöyle not ettik: {{product_name}}, {{lot_qty}} adet, {{bid_price}}.
Karar vermeden önce aşağıdakileri buradan yazılı olarak teyit eder misiniz?
1. Fiyat, malın gördüğünüz hali için geçerli; sayı doğruysa teslimde indirim istenmeyecek.
2. Teklif {{hold_until}} tarihine kadar geçerli.
3. Ödeme mal çıkmadan önce: {{trade_payment_method}}.
4. Yükleme ve nakliye: {{transport_side}}.
Bu tarihe kadar başka teklifler de alıyoruz. Olumlu ya da olumsuz, yanıtımızı en geç {{hold_until}} tarihinde iletiriz. Biz yazılı onay vermeden satış gerçekleşmiş sayılmaz.

## small_lot_offer
Merhaba {{buyer_name}}, ben {{seller_name}} adına {{agent_name}}. {{contact_reason}}
{{product_name}} {{lot_location}} stoğumuzda hazır, dükkanlara doğrudan satıyoruz. Birim fiyatlar:
{{price_list}}
{{trade_tax_note}}
En az sipariş: {{min_qty}} adet
Durumu: {{goods_condition}}
Ödeme: teslim veya kargodan önce, {{trade_payment_method}}. Mal, ödemeden sonra {{dispatch_days}} iş günü içinde çıkar.
Teslimat: {{trade_delivery_terms}}
Fiyatlar stok olduğu sürece {{price_valid_until}} tarihine kadar geçerli.
Önce numune ister misiniz, yoksa fotoğraf ve ölçüler yeterli mi? İlgilenmiyorsanız "hayır" yazmanız yeterli, bir daha yazmayız.

## low_bid_reply
Merhaba {{buyer_name}}, {{bid_price}} teklifiniz için teşekkürler. Bu fiyata satamıyoruz. {{counter_reason}}
{{lot_qty}} adet için fiyatımız {{counter_price}}, ödeme mal çıkmadan önce.
Bütçeniz sabitse daha küçük bir parti konuşabiliriz: kaç adet işinizi görür? Bu fiyat {{price_valid_until}} tarihine kadar geçerli.

## refuse
Merhaba {{buyer_name}}, zaman ayırdığınız ve {{bid_price}} teklifini verdiğiniz için teşekkürler. Bu sefer devam etmeyeceğiz, nedeni: {{decline_reason}}. Bizim tarafta bir şey değişirse size tekrar yazmamızı ister misiniz? İstemezseniz sorun değil.

## handover_receipt
**Mal teslim tutanağı no: {{receipt_number}}**
Tarih ve yer: {{handover_date}}, {{handover_place}}
Satıcı: {{seller_name}}
Alıcı: {{buyer_name}}
| | |
|---|---|
| Mal | {{lot_description}} |
| Teslim edilen adet | {{handed_qty}} |
| Koli sayısı | {{carton_count}} |
| Durumu | {{goods_condition}} |
| Anlaşılan fiyat | {{agreed_price}} |
| Ödenen | {{paid_amount}}, {{trade_payment_method}}, referans {{payment_reference}} |
| Kalan | {{balance_due}} |
| Fatura | {{invoice_number}} |

Alıcı, imzadan önce malı incelemiş ve saymıştır. Teslimde tespit edilen farklar: {{handover_differences}}
Teslimden sonraki bildirimler için anlaşılan koşul: {{after_handover_terms}}
Bu tutanak iki nüsha düzenlenmiştir, her tarafta bir nüsha kalır.
Satıcı, ad soyad ve imza: ____________________
Alıcı, ad soyad ve imza: ____________________

## sample_note
**Numune: {{product_name}}**
Alıcı: {{buyer_name}}. Gönderen: {{seller_name}}, {{sample_date}}
Bu {{sample_qty}} adet, size gelecek malın içinden alındı; özel hazırlanmış bir parça değildir.
Durumu: {{goods_condition}}
Kendi ölçümümüz: {{dimensions}}, {{weight}}
{{min_qty}} adetten itibaren birim fiyat: {{unit_price}}, {{price_valid_until}} tarihine kadar geçerli. {{trade_tax_note}}
Numune bedeli: {{sample_terms}}
Deneyin, müşterilerinize gösterin, size uymayan bir yanı varsa bize yazın. Sipariş veya numune iadesi için: {{agent_name}}, {{support_whatsapp}}.
