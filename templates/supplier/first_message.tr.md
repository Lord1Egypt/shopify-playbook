<!--
Türkiye'deki üretici, toptancı ve XML tedarikçileri için. Tedarikçi gecikirse ceza pazaryerinde size yazılabilir [F:trendyol.dropshipping.supplier-delay.tr].
Faturasız ürün almayın: pazaryerleri özgünlük için fatura ve marka yetkisi ister (exp.trendyol-48-points-closure).
-->
## first_message
Merhaba, ben {{legal_name}} adına {{agent_name}}. Online satış yapıyoruz ve {{product_name}} için uzun vadeli bir tedarikçi arıyoruz. Aşağıdaki maddeleri numarasıyla yanıtlayabilir misiniz?

1. Üretici misiniz, toptancı mı? Hangi şehirdesiniz?
2. {{first_order_qty}}, {{second_qty}} ve {{third_qty}} adet için birim fiyat (KDV hariç mi, dahil mi)?
3. Minimum sipariş model başına mı, renk ve beden başına mı?
4. Malzeme, ölçü, ağırlık ve paketli desi.
5. Bugün stokta kaç adet var? Stok biterse yeni parti kaç günde gelir?
6. Fatura kesiyor musunuz? Markalı ürünse satış yetki belgesi verebilir misiniz?
7. Bizim adımıza tek tek müşteriye gönderim yapıyor musunuz? Sipariş saatinden kargoya verilişe kadar süre nedir?
8. Stok ve fiyat bilgisini XML veya API ile paylaşıyor musunuz? Kaç dakikada bir güncelleniyor?
9. Kusurlu ürün ve müşteri iadesinde süreç nasıl işliyor?
10. Ödeme koşulları.
11. {{sample_qty}} adet numune fiyatı.
12. Fotoğraflarınızı mağazamızda kullanabilir miyiz? Yazılı onay rica ederiz.

Kararımızı {{decision_date}} tarihinde vereceğiz. Teşekkürler.

## follow_up
Merhaba, {{product_name}} talebimizle ilgili yazıyorum. {{missing_points}} numaralı maddeler için yanıtınızı {{decision_date}} tarihine kadar bekliyoruz. Teşekkürler.

## negotiate
Merhaba, teklifiniz için teşekkürler. {{first_order_qty}} adet için fiyatınız {{quoted_price}}. {{trade_condition}} halinde {{target_price}} ile hemen sipariş verebiliriz. Mümkün değilse bu fiyata yaklaşmak için bizden ne beklersiniz?

## decline
Merhaba, zaman ayırdığınız için teşekkürler. Bu sipariş için {{decline_reason}} nedeniyle başka bir tedarikçiyle ilerliyoruz. Bilgilerinizi sonraki siparişler için saklıyoruz.
