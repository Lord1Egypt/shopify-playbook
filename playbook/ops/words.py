"""The daily message in the owner's language: Arabic, German, Turkish, English. The loop reasons in English; `say` turns those reasons into the owner's
language, line by line, and `for_owner` holds the texts that commands write for the approval page.

Arabic reasons are written so that they read well next to the Egyptian and to the standard frame. A reason no rule knows stays English: add the rule here
in all three languages, tests/test_practice.py looks for every one the loop can print. [one|many] in a frame follows the number in {n}.
"""

from __future__ import annotations

import re

WORDS = {
    "en": {"moved": "That is {by} since the last message, mostly {cause}: {usd}.", "cause_orders": "orders", "cause_refunds": "money that went back to buyers", "cause_ads": "ad spend", "cause_costs": "other costs", "change_price": "Set the price of", "off": "Off sale:", "refund": "Give back the money of order", "a_day": " a day", "paid_back": "Money that went back: {what}.", "by_hand": "Do this by hand, I have no access to these ads:", "pause_ad": "Pause ad", "lower_budget": "Lower the budget of", "raise_budget": "Raise the budget of", "unpublish_product": "Take off sale", "publish_product": "Put on sale:", "activate_ad": "Start the ad for",
           "pause_ad_done": "Paused ad", "lower_budget_done": "Lowered the budget of", "raise_budget_done": "Raised the budget of", "unpublish_product_done": "Took off sale",
           "trouble": "Something is wrong:", "asks": "{n} [decision needs|decisions need] you:", "ask": "{i}. {verb} {target}: up to {cost} more a day. Why: {why}. Undo: {undo}. Request {id}",
           "done": "Done without asking:", "approved": "Done with your approval:", "would": "Dry run, this is what would be done:", "stopped": "The agent is stopped until you lift the stop. The reason was: {why}.", "lift": "Once the cause is repaired you get a code to lift it.", "ahead": "Coming up:", "in_all": "{x} in all", "last_day": "last day {d}",
           "running": "Careful: {n} [ad still runs|ads still run] and may spend up to {usd} on one day. Pause [it|them] in the ad account if you want no spending.", "blocked": "Increases held back by your limits:",
           "restock": "{ad} has been off since {since} because the goods ran out. In stock now: {n}. When new goods are in, tell me to start it again.", "waiting": "Still waiting for your signature:", "fine": "Nothing needs you today.", "idle": "No ad is running, so no new orders are to be expected from ads.", "quiet": "Out of stock or nearly: {what}. Restock or replace.",
           "status": "Ads today {today}. Result since the start {net}. Used of your loss limit: {used} of {limit}. Ads running: {n}.", "disputed": "Not in the result: {usd} in open bank disputes."},
    "ar-EG": {"moved": "الفرق من آخر رسالة {by}، وأكبر سبب {cause}: {usd}.", "cause_orders": "الأوردرات", "cause_refunds": "فلوس رجعت لعملاء", "cause_ads": "صرف الإعلانات", "cause_costs": "مصاريف تانية", "change_price": "تعديل سعر", "off": "متشال من البيع:", "refund": "رجوع فلوس أوردر", "a_day": " في اليوم", "paid_back": "فلوس رجعت لعملاء: {what}.", "by_hand": "دي اعملها بإيدك، مليش وصول للإعلانات دي:", "pause_ad": "وقّف إعلان", "lower_budget": "قلل ميزانية", "raise_budget": "زوّد ميزانية", "unpublish_product": "شيل من البيع", "publish_product": "عرض للبيع:", "activate_ad": "تشغيل إعلان",
              "pause_ad_done": "وقفت إعلان", "lower_budget_done": "قللت ميزانية", "raise_budget_done": "زوّدت ميزانية", "unpublish_product_done": "شلت من البيع",
              "trouble": "فيه مشكلة:", "asks": "[قرار واحد مستني|قرارين مستنيين|{n} قرارات مستنية|{n} قرار مستني] موافقتك:", "ask": "{i}. {verb} {target}: لحد {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الموافقة {id}",
              "done": "اللي اتعمل من غير ما أسألك:", "approved": "اللي اتعمل بموافقتك:", "would": "تجربة من غير تنفيذ، ده اللي كان هيتعمل:", "stopped": "أنا واقف لحد ما ترفع الإيقاف. السبب كان: {why}.", "lift": "أول ما السبب يتحل هبعتلك كود رفع الإيقاف.", "ahead": "اللي جاي قريب:", "in_all": "{x} في المجموع", "last_day": "آخر يوم {d}",
              "running": "خد بالك: [إعلان واحد لسه شغال وممكن يصرف|إعلانين لسه شغالين وممكن يصرفوا|{n} إعلانات لسه شغالة وممكن تصرف|{n} إعلان لسه شغالين وممكن يصرفوا] لحد {usd} في يوم واحد. وقفهم من حساب الإعلانات لو مش عايز أي صرف.", "blocked": "زيادات اتوقفت عند الحدود اللي حطيتها:",
              "restock": "{ad} متوقف من {since} عشان البضاعة خلصت أو قربت. في المخزن دلوقتي {n}. لما توصل بضاعة قولي أشغله تاني.", "waiting": "لسه مستني توقيعك:", "fine": "مفيش حاجة محتاجة منك النهارده.", "idle": "مفيش ولا إعلان شغال، فماتستناش أوردرات جديدة من الإعلانات.", "quiet": "مخزونه خلص أو قرب يخلص: {what}. محتاج بضاعة أو بديل.",
              "status": "إعلانات النهارده {today}. النتيجة من البداية {net}. راح من حد الخسارة {used} من {limit}. إعلانات شغالة: {n}.", "disputed": "مش محسوب في النتيجة: {usd} في نزاعات مفتوحة عند البنوك."},
    "ar": {"moved": "الفرق منذ آخر رسالة {by}، وأكبر سبب {cause}: {usd}.", "cause_orders": "الطلبات", "cause_refunds": "مبالغ أعيدت إلى عملاء", "cause_ads": "صرف الإعلانات", "cause_costs": "مصاريف أخرى", "change_price": "تعديل سعر", "off": "خارج البيع:", "refund": "إعادة مبلغ الطلب", "a_day": " في اليوم", "paid_back": "مبالغ أعيدت إلى عملاء: {what}.", "publish_product": "عرض للبيع:", "activate_ad": "تشغيل إعلان", "by_hand": "نفّذ هذا بنفسك، لا أملك وصولًا إلى هذه الإعلانات:", "pause_ad": "إيقاف إعلان", "lower_budget": "خفض ميزانية", "raise_budget": "رفع ميزانية", "unpublish_product": "إزالة من البيع",
           "pause_ad_done": "أوقفت إعلان", "lower_budget_done": "خفضت ميزانية", "raise_budget_done": "رفعت ميزانية", "unpublish_product_done": "أزلت من البيع",
           "trouble": "توجد مشكلة:", "asks": "[قرار واحد ينتظر|قراران ينتظران|{n} قرارات تنتظر|{n} قرارًا ينتظر] موافقتك:", "ask": "{i}. {verb} {target}: حتى {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الموافقة {id}",
           "done": "تم دون سؤالك:", "approved": "تم بموافقتك:", "would": "تجربة دون تنفيذ، وهذا ما كان سيتم:", "stopped": "أنا متوقف إلى أن ترفع الإيقاف. السبب كان: {why}.", "lift": "بعد إصلاح السبب أرسل لك رمز رفع الإيقاف.", "ahead": "قريبًا:", "in_all": "{x} في المجموع", "last_day": "آخر يوم {d}",
           "running": "انتبه: [إعلان واحد ما زال يعمل وقد يصرف|إعلانان ما زالا يعملان وقد يصرفان|{n} إعلانات ما زالت تعمل وقد تصرف|{n} إعلانًا ما زال يعمل وقد يصرف] حتى {usd} في يوم واحد. أوقفها من حساب الإعلانات إن أردت وقف الصرف.", "blocked": "زيادات أوقفتها الحدود التي وضعتها:",
           "restock": "{ad} متوقف منذ {since} لأن البضاعة نفدت أو كادت. المتوفر الآن {n}. عندما تصل بضاعة جديدة أخبرني لأشغله من جديد.", "waiting": "ما زال ينتظر توقيعك:", "fine": "لا شيء يحتاجك اليوم.", "idle": "لا يوجد أي إعلان يعمل، فلا تنتظر طلبات جديدة من الإعلانات.", "quiet": "نفد مخزونه أو يكاد: {what}. يحتاج بضاعة أو بديلًا.",
           "status": "إعلانات اليوم {today}. النتيجة منذ البداية {net}. المستهلك من حد الخسارة {used} من {limit}. إعلانات تعمل: {n}.", "disputed": "غير محسوب في النتيجة: {usd} في نزاعات مفتوحة لدى البنوك."},
    "de": {"moved": "Das sind {by} seit der letzten Nachricht, vor allem {cause}: {usd}.", "cause_orders": "Bestellungen", "cause_refunds": "Erstattungen an Käufer", "cause_ads": "Werbekosten", "cause_costs": "andere Kosten", "change_price": "Preis ändern:", "off": "Nicht im Verkauf:", "refund": "Geld zurück für Bestellung", "a_day": " am Tag", "paid_back": "Erstattet: {what}.", "publish_product": "In den Verkauf stellen:", "activate_ad": "Anzeige starten für", "by_hand": "Bitte selbst erledigen, auf diese Anzeigen habe ich keinen Zugriff:", "pause_ad": "Anzeige pausieren:", "lower_budget": "Budget senken:", "raise_budget": "Budget erhöhen:", "unpublish_product": "Aus dem Verkauf nehmen:",
           "pause_ad_done": "Anzeige pausiert:", "lower_budget_done": "Budget gesenkt:", "raise_budget_done": "Budget erhöht:", "unpublish_product_done": "Aus dem Verkauf genommen:",
           "trouble": "Es gibt ein Problem:", "asks": "{n} [Entscheidung|Entscheidungen] für Sie:", "ask": "{i}. {verb} {target}: bis zu {cost} mehr am Tag. Grund: {why}. Zurück: {undo}. Anfrage {id}",
           "done": "Ohne Rückfrage erledigt:", "approved": "Mit Ihrer Freigabe erledigt:", "would": "Probelauf, das wäre passiert:", "stopped": "Der Agent steht still, bis Sie den Stopp aufheben. Grund war: {why}.", "lift": "Sobald die Ursache behoben ist, schicke ich Ihnen den Code zum Aufheben.", "ahead": "Demnächst:", "in_all": "insgesamt {x}", "last_day": "letzter Tag {d}",
           "running": "Achtung: {n} [Anzeige läuft noch und kann|Anzeigen laufen noch und können] an einem Tag bis zu {usd} ausgeben. Bitte im Werbekonto pausieren, wenn nichts mehr ausgegeben werden soll.", "blocked": "Erhöhungen, die Ihre Limits aufgehalten haben:",
           "restock": "{ad} ist seit {since} aus, weil die Ware ausging. Bestand jetzt: {n}. Sobald Nachschub da ist, sagen Sie mir Bescheid.", "waiting": "Wartet noch auf Ihre Unterschrift:", "fine": "Heute ist nichts zu tun.", "idle": "Es läuft keine Anzeige, neue Bestellungen aus Werbung sind also nicht zu erwarten.", "quiet": "Ohne Bestand oder fast leer: {what}. Nachbestellen oder ersetzen.",
           "status": "Werbung heute {today}. Ergebnis seit Beginn {net}. Vom Verlustlimit verbraucht: {used} von {limit}. Laufende Anzeigen: {n}.", "disputed": "Nicht im Ergebnis: {usd} in offenen Rückbuchungen."},
    "tr": {"moved": "Son mesajdan bu yana {by}, en büyük neden {cause}: {usd}.", "cause_orders": "siparişler", "cause_refunds": "alıcılara yapılan iadeler", "cause_ads": "reklam harcaması", "cause_costs": "diğer giderler", "change_price": "Fiyat değişikliği:", "off": "Satış dışı:", "refund": "Sipariş iadesi:", "a_day": " (günlük)", "paid_back": "İade edilen: {what}.", "publish_product": "Satışa açılacak:", "activate_ad": "Reklam başlatılacak:", "by_hand": "Bunları siz yapın, bu reklamlara erişimim yok:", "pause_ad": "Reklamı durdurun:", "lower_budget": "Bütçeyi düşürün:", "raise_budget": "Bütçeyi artırın:", "unpublish_product": "Satıştan kaldırın:",
           "pause_ad_done": "Reklam durduruldu:", "lower_budget_done": "Bütçe düşürüldü:", "raise_budget_done": "Bütçe artırıldı:", "unpublish_product_done": "Satıştan kaldırıldı:",
           "trouble": "Bir sorun var:", "asks": "Onayınızı bekleyen {n} karar:", "ask": "{i}. {verb} {target}: günde en fazla {cost} ek harcama. Neden: {why}. Geri alma: {undo}. Talep {id}",
           "done": "Sormadan yapılanlar:", "approved": "Onayınızla yapılanlar:", "would": "Deneme, yapılacak olanlar:", "stopped": "Siz durdurmayı kaldırana kadar işlem yapmıyorum. Nedeni şuydu: {why}.", "lift": "Neden giderilince kaldırma kodunu size göndereceğim.", "ahead": "Yaklaşanlar:", "in_all": "toplam {x}", "last_day": "son gün {d}",
           "running": "Dikkat: {n} reklam hâlâ açık ve bir günde {usd} tutarına kadar harcayabilir. Harcama istemiyorsanız reklam hesabından durdurun.", "blocked": "Koyduğunuz sınırlara takılan artışlar:",
           "restock": "{ad}, stok bittiği için {since} tarihinden beri kapalı. Şu anki stok: {n}. Yeni mal gelince haber verin.", "waiting": "Hâlâ imzanızı bekliyor:", "fine": "Bugün sizden bir şey gerekmiyor.", "idle": "Açık reklam yok, reklamdan yeni sipariş beklemeyin.", "quiet": "Stoğu bitmiş veya bitmek üzere: {what}. Stok ya da yeni ürün gerekli.",
           "status": "Bugünkü reklam {today}. Baştan beri sonuç {net}. Zarar sınırından kullanılan: {used} / {limit}. Açık reklam: {n}.", "disputed": "Sonuca dahil değil: açık banka itirazlarında {usd}."},
}

def many(n, one: str, two: str, few: str, lots: str, count: bool = True) -> str:
    """Arabic counts: 1, 2, 3 to 10, and the rest. count=False: a word that follows the number, without it."""
    n = int(n)
    if not count:
        return one if n == 1 else two if n == 2 else few if n <= 10 else lots
    return one if n == 1 else two if n == 2 else f"{n} {few}" if n <= 10 else f"{n} {lots}"


def orders(n, word: str = "طلب") -> str:
    return many(n, f"{word} واحد", f"{word}ين", f"{word}ات", word)


def sales(n) -> str:
    """For texts that are written in Egyptian from the start."""
    return orders(n, "أوردر")


def one(n, single: str, more: str) -> str:
    """"1 Bestellung", "2 Bestellungen"."""
    return f"{n} {single if str(n) == '1' else more}"


def best(n) -> str:
    return one(n, "Bestellung", "Bestellungen")


# (pattern of the English reason, Arabic, German, Turkish). Groups are kept as they are. None = this line is not needed in that language.
REASONS = [(re.compile(a), {"ar": b, "de": c, "tr": d}) for a, b, c, d in (
    (r"(\d+) orders for ([\d.]+) USD; chance of a winner (\S+)", lambda m: (f"جاب {orders(m[1])}" if m[1] != "0" else "ماجابش ولا طلب") + f" بصرف {m[2]} دولار، واحتمال إنه يكسب {m[3]}",
     lambda m: f"{best(m[1])} bei {m[2]} USD Werbung, Aussicht auf Gewinn {m[3]}",
     r"\2 USD reklamla \1 sipariş, kazandırma olasılığı \3"),
    (r"still undecided after (\d+) break-evens \((\d+) orders for ([\d.]+) USD\)", lambda m: f"أخد فرصته كاملة ولسه مش باين إنه بيكسب ({orders(m[2]) if m[2] != '0' else 'ولا طلب'} بصرف {m[3]} دولار)",
     lambda m: f"nach dem ganzen Testgeld ist immer noch nicht klar, ob sie sich lohnt ({best(m[2])} bei {m[3]} USD)",
     r"test bütçesinin tamamı harcandı, kazandırdığı hâlâ belli değil (\3 USD ile \2 sipariş)"),
    (r"last 7 days cost ([\d.]+|inf) an order, break-even is ([\d.]+)", r"الطلب كلّف \1 دولار آخر 7 أيام، والتعادل عند \2",
     lambda m: f"in den letzten 7 Tagen {m[1]} USD je Bestellung, tragbar sind {m[2]}" if m[1] != "inf" else f"in den letzten 7 Tagen keine Bestellung, tragbar sind {m[2]} USD je Bestellung",
     lambda m: f"son 7 günde sipariş başına {m[1]} USD, başa baş noktası {m[2]}" if m[1] != "inf" else f"son 7 günde sipariş yok, başa baş noktası sipariş başına {m[2]} USD"),
    (r"(\d+) orders in 7 days at ([\d.]+), break-even ([\d.]+)", lambda m: f"{orders(m[1])} في 7 أيام بتكلفة {m[2]} دولار للطلب، والتعادل عند {m[3]} دولار",
     lambda m: f"{best(m[1])} in 7 Tagen zu je {m[2]} USD, tragbar sind {m[3]}",
     r"7 günde \1 sipariş, tanesi \2 USD, başa baş noktası \3"),
    (r"order cost ([\d.]+|inf) is over 80% of break-even ([\d.]+)", r"تكلفة الطلب \1 دولار قربت من التعادل \2",
     lambda m: f"eine Bestellung kostet {m[1]} USD, das ist nah an der Grenze von {m[2]}" if m[1] != "inf" else f"keine Bestellung in den letzten Tagen, tragbar sind {m[2]} USD je Bestellung",
     lambda m: f"sipariş maliyeti {m[1]} USD, sınır olan {m[2]} değerine yakın" if m[1] != "inf" else f"son günlerde sipariş yok, sınır sipariş başına {m[2]} USD"),
    (r"30% less than now \(([\d.]+) spent a day\)\.", r"أقل من دلوقتي بـ 30% (الصرف \1 في اليوم).",
     r"30% weniger als jetzt (zuletzt \1 am Tag).",
     r"şimdikinden %30 az (günde \1 harcanıyor)."),
    (r"from ([\d.]+) to ([\d.]+) USD a day, approved\. Not done yet", r"من \1 إلى \2 دولار في اليوم، انت وافقت عليها ولسه ماتعملتش",
     r"von \1 auf \2 USD am Tag, von Ihnen freigegeben und noch nicht erledigt",
     r"günde \1 USD yerine \2 USD, onayladınız ama henüz yapılmadı"),
    (r"from ([\d.]+) to ([\d.]+) USD a day\.", r"من \1 إلى \2 دولار في اليوم.",
     r"von \1 auf \2 USD am Tag.",
     r"günde \1 USD yerine \2 USD."),
    (r"from ([\d.]+) to ([\d.]+) USD a day, approved\.", r"من \1 إلى \2 دولار في اليوم، بموافقتك.",
     r"von \1 auf \2 USD am Tag, von Ihnen freigegeben.",
     r"günde \1 USD yerine \2 USD, onayınızla."),
    (r"refund rate (\d+%)", r"\1 من المشترين رجعت لهم فلوسهم",
     r"\1 der Käufer haben ihr Geld zurückbekommen",
     r"alıcıların \1 kadarına para iade edildi"),
    (r"stock covers ([\d.]+) days", r"المخزون يكفي \1 يوم بس",
     r"der Bestand reicht noch \1 Tage",
     r"stok \1 gün yeter"),
    (r"\band\b(?= المخزون)", "و", None, None),
    (r"\band\b(?= der Bestand)", None, "und", None),
    (r"\band\b(?= stok)", None, None, "ve"),
    (r"product:(\S+): (\d+) of (\d+) buyers of 30 days got their money back\. Maybe a bad batch: `rb\.bad-batch` before one more is shipped",
     r"المنتج \1: \2 من \3 مشترين آخر 30 يوم رجعت لهم فلوسهم. ممكن تكون دفعة بضاعة فيها عيب: مفيش قطعة تتشحن قبل ما نفحص",
     r"product:\1: \2 von \3 Käufern der letzten 30 Tage haben ihr Geld zurückbekommen. Vielleicht eine fehlerhafte Lieferung: Es geht nichts mehr raus, bevor sie geprüft ist",
     r"product:\1: son 30 günde \3 alıcının \2 kadarına para iade edildi. Parti kusurlu olabilir: kontrol edilmeden hiçbir ürün gönderilmez"),
    (r"product:(\S+): (\d+) of (\d+) buyers of 30 days got their money back(?: \(([^)]*)\))?\. No budget increase for it until the reason is known",
     lambda m: f"المنتج product:{m[1]}: {m[2]} من {m[3]} مشترين آخر 30 يوم رجعت لهم فلوسهم" + (f" ({m[4]})" if m[4] else "") + ". مفيش زيادة ميزانية ليه لحد ما نعرف السبب",
     lambda m: f"product:{m[1]}: {m[2]} von {m[3]} Käufern der letzten 30 Tage haben ihr Geld zurückbekommen" + (f" ({m[4]})" if m[4] else "") + ". Keine Budgeterhöhung dafür, bis der Grund klar ist",
     lambda m: f"product:{m[1]}: son 30 günde {m[3]} alıcının {m[2]} kadarına para iade edildi" + (f" ({m[4]})" if m[4] else "") + ". Nedeni anlaşılana kadar bütçesi artırılmıyor"),
    (r"product (\d+) has variants without an approved price: (.*?)\. Add them to approved_prices in state/products\.toml", r"المنتج \1 فيه اختيارات من غير سعر متفق عليه: \2. محتاج تأكيد السعر",
     r"\1 hat Varianten ohne freigegebenen Preis: \2. Bitte den Preis bestätigen",
     r"\1 için onaylı fiyatı olmayan seçenekler var: \2. Fiyatı onaylayın"),
    (r"disputes and payouts cannot be read \(.*?\): `ops connect check`", "مش قادر أشوف نزاعات البنوك ولا التحويلات من Shopify: التطبيق ناقصه صلاحية. هبعتلك تدوس فين",
     "Bankstreitfälle und Auszahlungen von Shopify sind gerade nicht lesbar: der App fehlt ein Recht. Sie bekommen die genauen Klicks",
     "Shopify itirazları ve ödemeleri şu an okunamıyor: uygulamanın bir izni eksik. Nereye tıklayacağınızı yazacağım"),
    (r"this machine does not know the time zone (\S+) of the ad account, so days are cut in UTC: `python3 -m pip install tzdata`", r"الجهاز ده مايعرفش توقيت \1 بتاع حساب الإعلانات، فأرقام اليوم ممكن تبقى غلط. أنا هصلحها",
     r"Dieser Rechner kennt die Zeitzone \1 des Werbekontos nicht, Tageszahlen können falsch sein. Ich behebe das",
     r"Bu bilgisayar reklam hesabının \1 saat dilimini tanımıyor, günlük rakamlar yanlış olabilir. Bunu düzelteceğim"),
    (r"its product is not on sale", "المنتج مش معروض للبيع",
     "ihr Produkt ist nicht im Verkauf",
     "ürünü satışta değil"),
    (r"the product loses money before advertising", "المنتج بيخسر من قبل الإعلان",
     "das Produkt macht schon ohne Werbung Verlust",
     "ürün reklamsız bile zarar ediyor"),
    (r"stop everything", "إيقاف كل الصرف",
     "alle Ausgaben anhalten",
     "bütün harcamalar durduruluyor"),
    (r"selling at a price nobody approved", "بيتباع بسعر محدش وافق عليه",
     "es wurde zu einem Preis verkauft, den niemand freigegeben hat",
     "kimsenin onaylamadığı bir fiyattan satılıyordu"),
    (r"price of (\S+)( \([^()]*\))? is ([\d.]+) but the approved price is ([\d.]+)", lambda m: f"سعر المنتج {m[1]}{m[2] or ''} في المتجر {m[3]}، والسعر المتفق عليه {m[4]}",
     lambda m: f"der Preis von {m[1]}{m[2] or ''} stand auf {m[3]}, freigegeben sind {m[4]}",
     lambda m: f"{m[1]}{m[2] or ''} fiyatı {m[3]} görünüyordu, onaylanan fiyat {m[4]}"),
    (r"ad spend this month ([\d.]+) USD reached the cap of ([\d.]+)", r"صرف الإعلانات الشهر ده وصل \1 دولار، والسقف \2",
     r"die Werbung dieses Monats hat mit \1 USD das Limit von \2 erreicht",
     r"bu ayki reklam harcaması \1 USD ile \2 sınırına ulaştı"),
    (r"ad spend ([\d.]+) USD in a day against a cap of ([\d.]+)", r"الإعلانات صرفت \1 دولار في يوم، والسقف \2",
     r"\1 USD Werbung an einem Tag, das Limit ist \2",
     r"bir günde \1 USD reklam harcandı, sınır \2"),
    (r"; most of it (\S+), ([\d.]+), budget now ([\d.]+): set it back before it runs again", r"، أغلبهم من \1 (\2)، وميزانيته دلوقتي \3: لازم ترجع زي ما كانت قبل ما يشتغل تاني",
     r"; das meiste davon \1 (\2), Budget jetzt \3: Es muss zurückgesetzt werden, bevor sie wieder läuft",
     r"; çoğu \1 (\2), bütçesi şimdi \3: yeniden açılmadan önce eski hâline getirilmeli"),
    (r"; most of it (\S+), ([\d.]+), set it back before it runs again", r"، أغلبهم من \1 (\2): ميزانيته لازم ترجع زي ما كانت قبل ما يشتغل تاني",
     r"; das meiste davon \1 (\2): Das Budget muss zurückgesetzt werden, bevor sie wieder läuft",
     r"; çoğu \1 (\2): bütçesi yeniden açılmadan önce eski hâline getirilmeli"),
    (r"(\d+) orders went to the supplier and have no parcel number after more than (\d+) working days \(oldest (\S+): (.*?)\): ask the supplier today, then write to the buyers",
     lambda m: f"{orders(m[1])} عند المورد من أكتر من {m[2]} أيام شغل ولسه من غير رقم تتبع (أقدمهم من {m[3]}: {m[4]}): نسأل المورد النهارده ونكتب للعملاء",
     lambda m: f"{best(m[1])} beim Lieferanten seit mehr als {m[2]} Arbeitstagen ohne Sendungsnummer (die älteste vom {m[3]}: {m[4]}): heute beim Lieferanten nachfragen, dann den Käufern schreiben",
     r"\1 sipariş \2 iş gününden uzun süredir tedarikçide ve takip numarası yok (en eskisi \3: \4): bugün tedarikçiye soruyoruz, sonra alıcılara yazıyoruz"),
    (r"total loss (-?[\d.]+) USD reached the limit", r"الخسارة من البداية وصلت الحد (\1 دولار)",
     r"der Verlust seit Beginn hat das Limit erreicht (\1 USD)",
     r"baştan beri zarar sınıra ulaştı (\1 USD)"),
    (r"this month's loss (-?[\d.]+) USD reached the limit", r"خسارة الشهر وصلت الحد (\1 دولار)",
     r"der Verlust dieses Monats hat das Limit erreicht (\1 USD)",
     r"bu ayki zarar sınıra ulaştı (\1 USD)"),
    (r"dispute rate ([\d.]+%): (\d+) disputes on (\d+) card orders in 30 days(?:, (\d+) USD in them)?", r"\2 نزاع عند البنوك على \3 طلب بالكارت في 30 يوم (\1)",
     lambda m: f"{one(m[2], 'Rückbuchung', 'Rückbuchungen')} bei {one(m[3], 'Kartenzahlung', 'Kartenzahlungen')} in 30 Tagen ({m[1]})",
     r"30 günde \3 kartlı siparişte \2 banka itirazı (\1)"),
    (r"dispute rate ([\d.]+%) \((\d+) in 30 days\): `rb\.dispute` today, no budget increases; from 0\.9% pause the products that cause them", r"نسبة النزاعات \1 (\2 في 30 يوم): نرد عليها النهارده، ومفيش زيادة ميزانية",
     r"Quote der Rückbuchungen \1 (\2 in 30 Tagen): Wir antworten heute darauf, bis dahin keine Erhöhungen",
     r"banka itirazı oranı \1 (30 günde \2): bugün yanıtlıyoruz, bütçe artırılmıyor"),
    (r"(\d+) disputes on (\d+) card orders in 30 days(?:, (\d+) USD in them)?: `rb\.dispute` today, no budget increases", r"\1 نزاع على \2 طلب بالكارت في 30 يوم: نرد عليهم النهارده، ومفيش زيادة ميزانية",
     lambda m: f"{one(m[1], 'Rückbuchung', 'Rückbuchungen')} bei {one(m[2], 'Kartenzahlung', 'Kartenzahlungen')} in 30 Tagen: Wir antworten heute darauf, bis dahin keine Erhöhungen",
     r"30 günde \2 kartlı siparişte \1 banka itirazı: bugün yanıtlıyoruz, bütçe artırılmıyor"),
    (r"the stop switch says PAUSE ALL", "مفتاح الإيقاف مكتوب فيه: وقّف كل حاجة",
     "der Stoppschalter steht auf: alles pausieren",
     "durdurma anahtarı: her şeyi durdur"),
    (r"(\d+) orders in the store were never processed: backfill before anything else", lambda m: f"{orders(m[1])} في المتجر لسه ماراحش للمورد: ده قبل أي حاجة",
     lambda m: f"{best(m[1])} im Shop {'liegt' if m[1] == '1' else 'liegen'} seit mehr als einem Arbeitstag und {'ist' if m[1] == '1' else 'sind'} noch nicht beim Lieferanten: Das kommt vor allem anderen",
     r"mağazada \1 sipariş bir iş gününden uzun süredir bekliyor ve tedarikçiye gitmedi: her şeyden önce bu"),
    (r"payout (\d+) business days late: no budget increases until it lands", lambda m: f"تحويل الفلوس متأخر {many(m[1], 'يوم شغل', 'يومين شغل', 'أيام شغل', 'يوم شغل')}: مفيش زيادة ميزانية لحد ما يوصل",
     lambda m: f"die Auszahlung ist {one(m[1], 'Bankarbeitstag', 'Bankarbeitstage')} überfällig: keine Erhöhungen, bis das Geld da ist",
     r"ödeme \1 iş günü gecikti: para gelene kadar bütçe artırılmıyor"),
    (r"(\d+) runs in a row could not read the numbers", r"\1 مرات ورا بعض ماعرفتش أقرا الأرقام",
     r"\1 Läufe hintereinander konnten die Zahlen nicht lesen",
     r"art arda \1 çalıştırmada sayılar okunamadı"),
    (r"cannot use (\S+) \(.*\): nothing was judged, look at the ad account by hand now", r"مش قادر أستخدم \1 عشان فيه غلطة، فماحكمتش على أي إعلان. محتاج بصة منك على حساب الإعلانات دلوقتي",
     r"\1 ist hier beschädigt oder falsch geschrieben, deshalb wurde keine Anzeige bewertet. Bitte schauen Sie jetzt selbst ins Werbekonto",
     r"\1 bozuk ya da yanlış yazılmış, bu yüzden hiçbir reklam değerlendirilmedi. Lütfen reklam hesabına şimdi kendiniz bakın"),
    (r"(state/handoff/\S+) cannot be read \(.*\): nobody knows which orders the supplier has\. Put the file back as it was written", r"ملف التسليم \1 مش بيتقرا، فمش معروف أنهي أوردرات عند المورد. لازم الملف يرجع زي ما كان",
     r"die Datei \1 lässt sich nicht lesen, deshalb ist unklar, welche Bestellungen beim Lieferanten sind. Bitte die ursprüngliche Datei zurücklegen",
     r"\1 dosyası okunamıyor, tedarikçide hangi siparişlerin olduğu belli değil. Dosyanın ilk hâli geri konmalı"),
    (r"cannot read the platforms \((?:.*?(Meta|TikTok|Google|Shopify))?.*\): nothing was judged, look at the ad account by hand now",
     lambda m: f"مش قادر أقرا {m[1] or 'المنصات'}، فماحكمتش على أي إعلان. محتاج بصة منك على حساب الإعلانات دلوقتي",
     lambda m: f"ich kann {m[1] or 'die Plattformen'} nicht lesen, deshalb wurde keine Anzeige bewertet. Bitte schauen Sie jetzt selbst ins Werbekonto",
     lambda m: f"{m[1] or 'Platformlar'} okunamıyor, bu yüzden hiçbir reklam değerlendirilmedi. Lütfen reklam hesabına şimdi kendiniz bakın"),
    (r"spend unknown: (\w+): .*", r"صرف \1 مش معروف دلوقتي",
     r"was \1 gerade ausgibt, ist nicht bekannt",
     r"\1 harcaması şu an bilinmiyor"),
    (r"^(\d+) paused, all of them off", r"\1 إعلان، ومفيش حاجة لسه شغالة هناك",
     lambda m: f"{one(m[1], 'Anzeige', 'Anzeigen')} pausiert, dort läuft nichts mehr",
     r"\1 reklam durduruldu, orada açık reklam kalmadı"),
    (r"repair this before the next daily run: if that one cannot read the numbers either, every ad that can be reached is paused", "لازم ده يتصلح قبل تشغيل بكرة: لو ماعرفتش أقرا الأرقام مرة كمان، كل الإعلانات اللي أقدر أوصلها هتقف",
     "Das muss vor dem nächsten täglichen Lauf repariert sein: Lassen sich die Zahlen auch dann nicht lesen, wird jede erreichbare Anzeige pausiert",
     "Bu, bir sonraki günlük çalıştırmadan önce onarılmalı: sayılar yine okunamazsa ulaşılabilen bütün reklamlar durdurulur"),
    (r"data is ([\d.]+) hours old: no decisions today", r"الأرقام قديمة من \1 ساعة: مفيش قرارات النهارده",
     r"die Zahlen sind \1 Stunden alt: heute keine Entscheidungen",
     r"veriler \1 saatlik: bugün karar yok"),
    (r"(\d+) orders were paid far under the approved price \((.*?)\): hold them, do not ship", lambda m: f"{orders(m[1])} مدفوع أقل بكتير من السعر المتفق عليه ({m[2]}): مايتشحنش",
     lambda m: f"{best(m[1])} weit unter dem freigegebenen Preis bezahlt ({m[2]}): zurückhalten, nicht versenden",
     r"\1 sipariş onaylanan fiyatın çok altında ödendi (\2): bekletiliyor, gönderilmiyor"),
    (r"active ad set (\S+) belongs to product (\d+), which has no block in state/products\.toml: it spends and nobody judges it\. Put the block back or pause the ad", r"الإعلان \1 شغال وبيانات منتجه (\2) ناقصة عندي: بيصرف ومحدش بيراجعه. أرجّع البيانات أو نوقفه",
     r"die Anzeige \1 läuft, aber mir fehlen die Daten ihres Produkts (\2): Sie gibt Geld aus und niemand prüft sie. Daten zurückholen oder pausieren",
     r"\1 reklamı açık, ama ürününün (\2) bilgileri bende eksik: harcıyor ve kimse denetlemiyor. Bilgileri geri koyalım ya da durduralım"),
    (r"active ad set (\S+) has no known product tag: it spends and nobody judges it\. Tag it or pause it", r"الإعلان \1 شغال ومش مربوط بمنتج: بيصرف ومحدش بيراجعه. نربطه أو نوقفه",
     r"die Anzeige \1 läuft und gehört zu keinem Produkt: Sie gibt Geld aus, und niemand prüft sie. Zuordnen oder pausieren",
     r"\1 reklamı açık ama hiçbir ürüne bağlı değil: para harcıyor, kimse denetlemiyor. Ürüne bağlanmalı veya durdurulmalı"),
    (r"daily budgets could spend ([\d.]+) USD with platform overspend, cap is ([\d.]+)", r"الميزانيات ممكن تصرف لحد \1 دولار في يوم، والسقف اللي حطيته \2. لو المنتج ده بيكسب، ده وقت رفع السقف",
     r"die Budgets könnten an einem Tag bis zu \1 USD ausgeben, Ihr Limit ist \2. Wenn das Produkt Gewinn bringt, ist jetzt der Moment für ein höheres Limit",
     r"bütçeler bir günde \1 USD harcayabilir, sınırınız \2. Ürün kazandırıyorsa sınırı yükseltmenin zamanı"),
    (r"monthly ad cap reached", "سقف إعلانات الشهر خلص",
     "das Werbelimit des Monats ist aufgebraucht",
     "aylık reklam sınırı doldu"),
    (r"(.+?): (\d+) paused, all of them off", r"\1: وقفت \2 وماسبتش حاجة شغالة",
     lambda m: f"{m[1]}: {one(m[2], 'Anzeige', 'Anzeigen')} pausiert, dort läuft nichts mehr",
     r"\1: \2 reklam durduruldu, orada açık reklam kalmadı"),
    (r"(\S+) could not be paused \((.*?)\): pause it by hand in its own app now", r"\1 ماعرفتش أوقفها (\2): وقفها بإيدك من التطبيق بتاعها دلوقتي",
     r"\1 ließ sich nicht pausieren (\2): Bitte jetzt selbst in der App pausieren",
     r"\1 durdurulamadı (\2): lütfen şimdi kendi uygulamasından siz durdurun"),
    (r"back to ([\d.]+)", r"ترجع لـ \1 دولار في اليوم",
     r"zurück auf \1",
     r"\1 değerine döner"),
    (r"in a row\b", "ورا بعض",
     "hintereinander",
     "art arda"),
    (r"ad:(\S+): its budget is ([\d.]+) a day now and was ([\d.]+) at the last run\. Nobody signed that here", r"ميزانية ad:\1 بقت \2 دولار في اليوم وكانت \3 آخر مرة، ومحدش وقّع على كده هنا",
     r"ad:\1: Das Budget ist jetzt \2 am Tag und war beim letzten Lauf \3. Das hat hier niemand unterschrieben",
     r"ad:\1: bütçesi şimdi günde \2, son çalıştırmada \3 idi. Bunu burada kimse imzalamadı"),
    (r"; it counts from midnight, the next check looks if it does", "، وبتبدأ من نص الليل والمراجعة الجاية بتتأكد", "; gilt ab Mitternacht, die nächste Prüfung sieht nach", "; gece yarısından itibaren geçerli, sonraki kontrol bakacak"),
    (r"ad:(\S+): its budget is still ([\d.]+) a day, it was lowered to ([\d.]+) on ([\d-]+)", r"ميزانية ad:\1 لسه \2 دولار في اليوم، مع إنها نزلت لـ \3 يوم \4",
     r"ad:\1: Das Budget ist immer noch \2 am Tag, obwohl es am \4 auf \3 gesenkt wurde",
     r"ad:\1: bütçesi hâlâ günde \2, oysa \4 tarihinde \3 değerine düşürülmüştü"),
    (r"the platform did not take the lower budget", "المنصة ماخدتش الميزانية الأقل", "die Plattform hat das niedrigere Budget nicht übernommen", "platform düşük bütçeyi uygulamadı"),
    (r"back to the last budget that was known here: with this one a day could cost more than your limit", "رجّعتها لآخر ميزانية معروفة هنا: بالجديدة اليوم كان ممكن يعدي حدك",
     "zurück auf das letzte Budget, das hier bekannt war: Mit dem neuen könnte ein Tag mehr kosten als Ihr Limit",
     "burada bilinen son bütçeye dönüldü: yenisiyle bir gün sınırınızdan fazlasına mal olabilirdi"),
    (r"the log of approvals was damaged \([^()]*\) and a new one was started on ([\d-]+)", r"سجل الموافقات اتلف وبدأت سجل جديد يوم \1، وأي توقيع قبل كده اتلغى",
     r"das Protokoll der Freigaben war beschädigt, am \1 wurde ein neues begonnen, ältere Unterschriften gelten nicht mehr",
     r"onay kaydı bozulmuştu, \1 tarihinde yenisi açıldı, eski imzalar geçersiz"),
    (r"lines of the log were lost today: today's caps count as used up", "جزء من سجل النهارده ضاع، فحدود النهارده محسوبة خلصانة",
     "ein Teil des heutigen Protokolls fehlt, deshalb gelten die Limits von heute als verbraucht",
     "bugünkü kaydın bir kısmı kayıp, bu yüzden bugünün sınırları dolmuş sayılıyor"),
    (r"lines of the log were lost this month: this month's caps count as used up", "جزء من سجل الشهر ده ضاع، فحدود الشهر محسوبة خلصانة",
     "ein Teil des Protokolls dieses Monats fehlt, deshalb gelten die Limits des Monats als verbraucht",
     "bu ayın kaydının bir kısmı kayıp, bu yüzden ayın sınırları dolmuş sayılıyor"),
    (r"somebody started it while everything is stopped", "حد شغّله والإيقاف لسه موجود",
     "jemand hat sie gestartet, obwohl alles gestoppt ist",
     "her şey durdurulmuşken biri açmış"),
    (r"could not read the audit log \(.*\)", "السجل اللي فيه كل حاجة اتعملت مش بيتقري: مفيش زيادة ميزانية ولا إعلان جديد لحد ما يتصلح، ولسه أقدر أوقف الإعلانات",
     "das Protokoll aller Schritte lässt sich nicht lesen: Bis es repariert ist, wird nichts erhöht und nichts gestartet. Anzeigen ausschalten geht weiter",
     "yapılan işlerin kaydı okunamıyor: düzelene kadar bütçe artmaz, yeni reklam açılmaz. Reklam kapatmak hâlâ mümkün"),
    (r"could not (?:write|count|clear|keep|read the requests)[^(]*\(.*\)", "ملف من ملفاتي هنا مش بيتقري أو مش بيتكتب: لازم يتصلح النهارده", "eine meiner Dateien hier lässt sich nicht lesen oder schreiben: Das muss heute repariert werden",
     "buradaki dosyalarımdan biri okunamıyor ya da yazılamıyor: bugün düzeltilmeli"),
    (r"ads switched on by hand could not be compared with their signed end: .*", "ماقدرتش أراجع الإعلانات اللي اتشغلت بإيدك وصلت للنهاية اللي وقّعت عليها ولا لأ: بص عليها من التطبيق بتاعها دلوقتي",
     "ob die von Hand eingeschalteten Anzeigen ihr unterschriebenes Ende erreicht haben, lässt sich gerade nicht prüfen: Bitte jetzt in ihrer App nachsehen",
     "elle açılan reklamların imzaladığınız sona ulaşıp ulaşmadığı şu an denetlenemiyor: lütfen şimdi kendi uygulamasından bakın"),
    (r"ads on other platforms name unknown products \[(.*)\]: use the digits of the Shopify id", r"فيه إعلانات برّه ميتا بتصرف على منتجات بياناتها ناقصة عندي (\1): محدش بيراجعها لحد ما البيانات ترجع",
     r"Anzeigen außerhalb von Meta geben Geld für Produkte aus, deren Daten mir fehlen (\1): Bis die Daten wieder da sind, prüft sie niemand",
     r"Meta dışındaki reklamlar, bilgileri bende eksik olan ürünlere harcıyor (\1): bilgiler geri gelene kadar kimse denetlemiyor"),
    (r"(\d+) orders hold only products that are not in state/products\.toml: they count as zero income\. A retired product keeps its block", lambda m: f"{sales(m[1])} لمنتجات بياناتها ناقصة عندي: محسوبين بصفر في النتيجة لحد ما البيانات ترجع",
     lambda m: f"{best(m[1])} mit Produkten, deren Daten mir fehlen: Im Ergebnis zählen sie null, bis die Daten wieder da sind", r"\1 sipariş, bilgileri bende eksik olan ürünler için: bilgiler geri gelene kadar sonuçta sıfır sayılıyor"),
    (r"product (\S+) is not in the store any more and still has ads", r"المنتج \1 مابقاش موجود في المتجر ولسه عليه إعلانات", r"das Produkt \1 gibt es im Shop nicht mehr, und es laufen noch Anzeigen dafür", r"\1 ürünü artık mağazada yok, ama hâlâ reklamı var"),
    (r"product (\S+) has no approved_price in state/products\.toml: a wrong price in the store would go unnoticed", r"المنتج \1 مالوش عندي سعر متفق عليه: لو السعر في المتجر غلط مش هاخد بالي. السعر الصح كام؟",
     r"für das Produkt \1 habe ich keinen freigegebenen Preis: Ein falscher Preis im Shop fiele nicht auf. Welcher Preis gilt?", r"\1 ürünü için bende onaylı fiyat yok: mağazadaki yanlış bir fiyat fark edilmez. Doğru fiyat nedir?"),
    (r"ad set (\S+) has its budget on the campaign or for its lifetime: the caps cannot see it\. Move it to the ad set", r"ميزانية الإعلان \1 محطوطة على الحملة أو على المدة كلها: حدودك مش شايفاها. لازم تتنقل لميزانية يومية على الإعلان نفسه",
     r"das Budget der Anzeige \1 liegt auf der Kampagne oder gilt für die ganze Laufzeit: Ihre Limits sehen es nicht. Es muss als Tagesbudget auf die Anzeigengruppe",
     r"\1 reklamının bütçesi kampanyada ya da tüm süre için ayarlı: sınırlarınız onu görmüyor. Reklam setine günlük bütçe olarak taşınmalı"),
    (r"(\S+) does not list what is running there \(.*\): single ads there are paused by hand today", r"\1 مش بيقول إيه الشغال عنده: لو إعلان هناك محتاج يقف النهارده، وقفه بإيدك", r"\1 zeigt nicht, was dort läuft: Einzelne Anzeigen dort bitte heute von Hand pausieren", r"\1 orada neyin açık olduğunu göstermiyor: tek tek reklamlar bugün elle durdurulmalı"),
    (r"the other ad platform could not be paused \(.*\): do it by hand now", "منصة الإعلانات التانية ماوقفتش: وقفها بإيدك دلوقتي", "die andere Werbeplattform ließ sich nicht pausieren: Bitte jetzt von Hand ausschalten", "diğer reklam platformu durdurulamadı: lütfen şimdi elle kapatın"),
    (r"the Meta ad account is not in normal state \(account_status (\d+)\): look at Account Quality and billing", r"حساب إعلانات ميتا فيه مشكلة (الحالة \1): بص على جودة الحساب والفواتير", r"das Meta-Werbekonto ist nicht im normalen Zustand (Status \1): Bitte Kontoqualität und Abrechnung ansehen", r"Meta reklam hesabı normal durumda değil (durum \1): hesap kalitesine ve faturalamaya bakın"),
    (r"\w+ (.+?) FAILED \((.*)\): look at the platform before trying again", r"خطوة على \1 ماكملتش (\2): بص على المنصة قبل ما تتعمل تاني", r"ein Schritt an \1 ist nicht durchgelaufen (\2): erst auf der Plattform nachsehen, dann wiederholen",
     r"\1 üzerindeki bir adım tamamlanmadı (\2): tekrarlamadan önce platforma bakın"),
    (r"a day could cost more than your limit and its budget could not be lowered", "اليوم كان ممكن يعدي حدك والميزانية مانزلتش",
     "ein Tag könnte mehr kosten als Ihr Limit, und das Budget ließ sich nicht senken",
     "bir gün sınırınızdan fazlasına mal olabilirdi ve bütçesi düşürülemedi"),
    (r"the running budgets add up to ([\d.]+) a day, your limit is ([\d.]+)", r"مجموع الميزانيات الشغالة \1 دولار في اليوم، وحدك \2",
     r"die laufenden Budgets ergeben zusammen \1 am Tag, Ihr Limit ist \2",
     r"açık bütçelerin toplamı günde \1, sınırınız \2"),
    (r"the running budgets could cost ([\d.]+) USD on a day when the platforms overspend, your limit is ([\d.]+): lower one, or set a new limit", r"الميزانيات الشغالة ممكن تصرف \1 دولار في يوم لو المنصات زوّدت، وحدك \2: ننزّل واحدة، أو تحدد حد جديد",
     r"die laufenden Budgets könnten an einem Tag bis zu \1 USD kosten, wenn die Plattformen überziehen, Ihr Limit ist \2: eins senken oder ein neues Limit setzen",
     r"platformlar bütçeyi aşarsa bir gün \1 USD tutabilir, sınırınız \2: birini düşürün veya yeni sınır belirleyin"),
    (r"\w+ (.+?) was started on (\S+) and nobody knows if it happened: look at the platform, then `ops resolve .*", r"خطوة على \1 بدأت \2 ومش معروف كملت ولا لأ: بص على المنصة وقولي",
     r"ein Schritt an \1 begann am \2, und ob er durchging, ist nicht bekannt: Bitte auf der Plattform nachsehen und mir sagen",
     r"\1 üzerindeki bir adım \2 tarihinde başladı, tamamlanıp tamamlanmadığı bilinmiyor: lütfen platforma bakıp bana söyleyin"),
    (r"(?:pause_ad|lower_budget|unpublish_product) (\S+) FAILED \((.*)\): do it by hand now", r"\1 ماعرفتش أوقفه أو أقلله (\2): اعملها بإيدك دلوقتي",
     r"\1 ließ sich nicht anhalten (\2): Bitte jetzt selbst in der App erledigen",
     r"\1 durdurulamadı (\2): lütfen şimdi kendi uygulamasından siz yapın"),
    (r"(\d+) orders are not paid and not counted as sales\..*", lambda m: f"{orders(m[1])} لسه مش مدفوع ومش محسوب بيع",
     lambda m: f"{best(m[1])} nicht bezahlt und deshalb nicht als Verkauf gezählt",
     r"\1 siparişin ödemesi yok, satış sayılmadı"),
    (r"(\d+) orders were cancelled after they went to the supplier: their goods are booked as lost", lambda m: f"{orders(m[1])} اتلغى بعد ما راح للمورد: بضاعته محسوبة خسارة",
     lambda m: f"{best(m[1])} storniert, nachdem der Lieferant sie hatte: Die Ware ist als Verlust gebucht",
     r"\1 sipariş tedarikçiye gittikten sonra iptal edildi: malları zarar yazıldı"),
    (r"state/other_ads\.csv has no row for yesterday from (.*?): that cost is unknown, so nothing is raised\..*", r"مفيش رقم صرف امبارح من \1: مفيش زيادة ميزانية لحد ما نعرفه",
     r"was \1 gestern ausgegeben hat, fehlt noch: bis dahin keine Erhöhungen",
     r"\1 için dünkü harcama eksik: öğrenilene kadar bütçe artırılmıyor"),
    (r"all stores together lost ([\d.]+) USD, the limit is ([\d.]+)", r"المتاجر كلها خسرت \1 دولار، والحد \2",
     r"alle Shops zusammen haben \1 USD verloren, das Limit ist \2",
     r"bütün mağazaların toplam zararı \1 USD, sınır \2"),
    (r"ad (\S+) could not be paused(?! \()", r"الإعلان \1 ماتوقفش",
     r"die Anzeige \1 ließ sich nicht pausieren",
     r"\1 reklamı durdurulamadı"),
    (r"(\w+) on (\S+) did not read back as written", r"\2: التعديل ماظهرش على المنصة زي ما اتكتب",
     r"\2: Die Änderung steht auf der Plattform nicht so, wie sie geschrieben wurde",
     r"\2: değişiklik platformda yazıldığı gibi görünmüyor"),
)]
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:\+\d\d:\d\d|Z)? ?")


COMMA = {"de", "tr"}
PAUSE = {"ar": "يتوقف في أي وقت من غير موافقة", "en": "pause: allowed at any time", "de": "Jederzeit pausieren, dafür ist keine Freigabe nötig", "tr": "İstendiğinde onaysız durdurulur"}


def comma(text: str, lang: str) -> str:
    """12.50 as the owner writes it. Days (2027-01-30), versions and ids stay."""
    return re.sub(r"(?<![\w.,:/])(?<!\d-)(-?\d+)\.(\d\d?)(?!\d)(?!\.\d)(?![A-Za-z])", r"\1,\2", text) if lang.split("-")[0] in COMMA else text


def count(text: str, n: int) -> str:
    """[one|many] by the number; Arabic has four: [one|two|3 to 10|more]."""
    def pick(m) -> str:
        forms = m[1].split("|")
        return forms[(n != 1) if len(forms) == 2 else 0 if n == 1 else 1 if n == 2 else 2 if n <= 10 else 3]
    return re.sub(r"\[([^\[\]]*\|[^\[\]]*)\]", pick, text)


def for_owner(lang: str, *, ar: str, en: str, de: str, tr: str) -> str:
    """A line on the owner's phone, in the language they read. Every language is required, so that none is forgotten."""
    short = lang.split("-")[0]
    return comma({"ar": ar, "de": de, "tr": tr}.get(short, en), lang)


def say(text: str, lang: str) -> str:
    text, short = STAMP.sub("", text), lang.split("-")[0]
    if short in ("ar", "de", "tr"):
        text = text.replace("; before that: ", {"ar": "، وقبلها: ", "de": "; davor: ", "tr": "; ondan önce: "}[short]).replace("PAUSE ALL: ", "")
        for pattern, by in REASONS:
            if by[short] is not None:
                text = pattern.sub(by[short], text)
        if lang == "ar-EG":     # what buyers place is an "order" there, and a request for a signature has a number of its own
            text = re.sub(r"(?<![\u0600-\u06ff])(ال|لل)?طلب(ات|ين)?(?![\u0600-\u06ff])", lambda m: {"ال": "الأ", "لل": "للأ", None: "أ"}[m[1]] + "وردر" + (m[2] or ""), text)
    return comma(text, lang)
