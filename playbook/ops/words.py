"""The daily message in the owner's language. The loop reasons in English; `say` turns those reasons into plain Arabic, line by line.

Arabic reasons are written so that they read well next to the Egyptian and to the standard frame. German and Turkish have the frame only:
translate the reasons before sending. A reason no rule knows stays English: add the rule here, tests/test_practice.py looks for every one the loop can print.
"""

from __future__ import annotations

import re

WORDS = {
    "en": {"change_price": "Set the price of", "off": "Off sale:", "refund": "Give back the money of order", "a_day": " a day", "paid_back": "Money that went back: {what}.", "by_hand": "Do this by hand, I have no access to these ads:", "pause_ad": "Pause ad", "lower_budget": "Lower the budget of", "raise_budget": "Raise the budget of", "unpublish_product": "Take off sale", "publish_product": "Put on sale:", "activate_ad": "Start the ad for",
           "pause_ad_done": "Paused ad", "lower_budget_done": "Lowered the budget of", "raise_budget_done": "Raised the budget of", "unpublish_product_done": "Took off sale",
           "trouble": "Something is wrong:", "asks": "{n} decision(s) need you:", "ask": "{i}. {verb} {target}: up to {cost} more a day. Why: {why}. Undo: {undo}. Request {id}",
           "done": "Done without asking:", "approved": "Done with your approval:", "would": "Dry run, this is what would be done:", "stopped": "The agent is stopped until you lift the stop: {why}",
           "running": "Careful: {n} ad(s) still run and may spend {usd} a day. Pause them in the ad account if you want no spending.", "blocked": "Increases held back by your limits:",
           "restock": "{ad} has been off since {since} because the goods ran out. In stock now: {n}. When new goods are in, tell me to start it again.", "waiting": "Still waiting for your signature:", "fine": "Nothing needs you today.", "idle": "No ad is running, so no new orders are to be expected from ads.", "quiet": "Out of stock or nearly: {what}. Restock or replace.",
           "status": "Ads today {today}. Result since the start {net}. Used of your loss limit: {used} of {limit}. Ads running: {n}.", "disputed": "Not in the result: {usd} in open bank disputes."},
    "ar-EG": {"change_price": "تعديل سعر", "off": "متشال من البيع:", "refund": "رجوع فلوس أوردر", "a_day": " في اليوم", "paid_back": "فلوس رجعت لعملاء: {what}.", "by_hand": "دي اعملها بإيدك، مليش وصول للإعلانات دي:", "pause_ad": "وقّف إعلان", "lower_budget": "قلل ميزانية", "raise_budget": "زوّد ميزانية", "unpublish_product": "شيل من البيع", "publish_product": "عرض للبيع:", "activate_ad": "تشغيل إعلان",
              "pause_ad_done": "وقفت إعلان", "lower_budget_done": "قللت ميزانية", "raise_budget_done": "زوّدت ميزانية", "unpublish_product_done": "شلت من البيع",
              "trouble": "فيه مشكلة:", "asks": "{n} قرار مستني موافقتك:", "ask": "{i}. {verb} {target}: لحد {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الطلب {id}",
              "done": "اللي اتعمل من غير ما أسألك:", "approved": "اللي اتعمل بموافقتك:", "would": "تجربة من غير تنفيذ، ده اللي كان هيتعمل:", "stopped": "أنا واقف لحد ما ترفع الإيقاف: {why}",
              "running": "خد بالك: {n} إعلان لسه شغالين وممكن يصرفوا {usd} في اليوم. وقفهم من حساب الإعلانات لو مش عايز أي صرف.", "blocked": "زيادات اتوقفت عند الحدود اللي حطيتها:",
              "restock": "{ad} متوقف من {since} عشان البضاعة خلصت أو قربت. في المخزن دلوقتي {n}. لما توصل بضاعة قولي أشغله تاني.", "waiting": "لسه مستني توقيعك:", "fine": "مفيش حاجة محتاجة منك النهارده.", "idle": "مفيش ولا إعلان شغال، فماتستناش أوردرات جديدة من الإعلانات.", "quiet": "مخزونه خلص أو قرب يخلص: {what}. محتاج بضاعة أو بديل.",
              "status": "إعلانات النهارده {today}. النتيجة من البداية {net}. راح من حد الخسارة {used} من {limit}. إعلانات شغالة: {n}.", "disputed": "مش محسوب في النتيجة: {usd} في نزاعات مفتوحة عند البنوك."},
    "ar": {"change_price": "تعديل سعر", "off": "خارج البيع:", "refund": "إعادة مبلغ الطلب", "a_day": " في اليوم", "paid_back": "مبالغ أعيدت إلى عملاء: {what}.", "publish_product": "عرض للبيع:", "activate_ad": "تشغيل إعلان", "by_hand": "نفّذ هذا بنفسك، لا أملك وصولًا إلى هذه الإعلانات:", "pause_ad": "إيقاف إعلان", "lower_budget": "خفض ميزانية", "raise_budget": "رفع ميزانية", "unpublish_product": "إزالة من البيع",
           "pause_ad_done": "أوقفت إعلان", "lower_budget_done": "خفضت ميزانية", "raise_budget_done": "رفعت ميزانية", "unpublish_product_done": "أزلت من البيع",
           "trouble": "توجد مشكلة:", "asks": "{n} قرار ينتظر موافقتك:", "ask": "{i}. {verb} {target}: حتى {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الطلب {id}",
           "done": "تم دون سؤالك:", "approved": "تم بموافقتك:", "would": "تجربة دون تنفيذ، وهذا ما كان سيتم:", "stopped": "أنا متوقف إلى أن ترفع الإيقاف: {why}",
           "running": "انتبه: {n} إعلان ما زال يعمل وقد يصرف {usd} في اليوم. أوقفها من حساب الإعلانات إن أردت وقف الصرف.", "blocked": "زيادات أوقفتها الحدود التي وضعتها:",
           "restock": "{ad} متوقف منذ {since} لأن البضاعة نفدت أو كادت. المتوفر الآن {n}. عندما تصل بضاعة جديدة أخبرني لأشغله من جديد.", "waiting": "ما زال ينتظر توقيعك:", "fine": "لا شيء يحتاجك اليوم.", "idle": "لا يوجد أي إعلان يعمل، فلا تنتظر طلبات جديدة من الإعلانات.", "quiet": "نفد مخزونه أو يكاد: {what}. يحتاج بضاعة أو بديلًا.",
           "status": "إعلانات اليوم {today}. النتيجة منذ البداية {net}. المستهلك من حد الخسارة {used} من {limit}. إعلانات تعمل: {n}.", "disputed": "غير محسوب في النتيجة: {usd} في نزاعات مفتوحة لدى البنوك."},
    "de": {"change_price": "Preis ändern:", "off": "Nicht im Verkauf:", "refund": "Geld zurück für Bestellung", "a_day": " am Tag", "paid_back": "Erstattet: {what}.", "publish_product": "In den Verkauf stellen:", "activate_ad": "Anzeige starten für", "by_hand": "Bitte selbst erledigen, auf diese Anzeigen habe ich keinen Zugriff:", "pause_ad": "Anzeige pausieren:", "lower_budget": "Budget senken:", "raise_budget": "Budget erhöhen:", "unpublish_product": "Aus dem Verkauf nehmen:",
           "pause_ad_done": "Anzeige pausiert:", "lower_budget_done": "Budget gesenkt:", "raise_budget_done": "Budget erhöht:", "unpublish_product_done": "Aus dem Verkauf genommen:",
           "trouble": "Es gibt ein Problem:", "asks": "{n} Entscheidung(en) für Sie:", "ask": "{i}. {verb} {target}: bis zu {cost} mehr am Tag. Grund: {why}. Zurück: {undo}. Anfrage {id}",
           "done": "Ohne Rückfrage erledigt:", "approved": "Mit Ihrer Freigabe erledigt:", "would": "Probelauf, das wäre passiert:", "stopped": "Der Agent steht still, bis Sie den Stopp aufheben: {why}",
           "running": "Achtung: {n} Anzeige(n) laufen noch und können {usd} am Tag ausgeben. Im Werbekonto pausieren, wenn nichts mehr ausgegeben werden soll.", "blocked": "Erhöhungen, die Ihre Limits aufgehalten haben:",
           "restock": "{ad} ist seit {since} aus, weil die Ware ausging. Bestand jetzt: {n}. Sobald Nachschub da ist, sagen Sie mir Bescheid.", "waiting": "Wartet noch auf Ihre Unterschrift:", "fine": "Heute ist nichts zu tun.", "idle": "Es läuft keine Anzeige, neue Bestellungen aus Werbung sind also nicht zu erwarten.", "quiet": "Ohne Bestand oder fast leer: {what}. Nachbestellen oder ersetzen.",
           "status": "Werbung heute {today}. Ergebnis seit Beginn {net}. Vom Verlustlimit verbraucht: {used} von {limit}. Laufende Anzeigen: {n}.", "disputed": "Nicht im Ergebnis: {usd} in offenen Rückbuchungen."},
    "tr": {"change_price": "Fiyat değişikliği:", "off": "Satış dışı:", "refund": "Sipariş iadesi:", "a_day": " (günlük)", "paid_back": "İade edilen: {what}.", "publish_product": "Satışa açılacak:", "activate_ad": "Reklam başlatılacak:", "by_hand": "Bunları siz yapın, bu reklamlara erişimim yok:", "pause_ad": "Reklamı durdurun:", "lower_budget": "Bütçeyi düşürün:", "raise_budget": "Bütçeyi artırın:", "unpublish_product": "Satıştan kaldırın:",
           "pause_ad_done": "Reklam durduruldu:", "lower_budget_done": "Bütçe düşürüldü:", "raise_budget_done": "Bütçe artırıldı:", "unpublish_product_done": "Satıştan kaldırıldı:",
           "trouble": "Bir sorun var:", "asks": "Onayınızı bekleyen {n} karar:", "ask": "{i}. {verb} {target}: günde en fazla {cost} ek harcama. Neden: {why}. Geri alma: {undo}. Talep {id}",
           "done": "Sormadan yapılanlar:", "approved": "Onayınızla yapılanlar:", "would": "Deneme, yapılacak olanlar:", "stopped": "Siz durdurmayı kaldırana kadar işlem yapmıyorum: {why}",
           "running": "Dikkat: {n} reklam hâlâ açık ve günde {usd} harcayabilir. Harcama istemiyorsanız reklam hesabından durdurun.", "blocked": "Koyduğunuz sınırlara takılan artışlar:",
           "restock": "{ad}, stok bittiği için {since} tarihinden beri kapalı. Şu anki stok: {n}. Yeni mal gelince haber verin.", "waiting": "Hâlâ imzanızı bekliyor:", "fine": "Bugün sizden bir şey gerekmiyor.", "idle": "Açık reklam yok, reklamdan yeni sipariş beklemeyin.", "quiet": "Stoğu bitmiş veya bitmek üzere: {what}. Stok ya da yeni ürün gerekli.",
           "status": "Bugünkü reklam {today}. Baştan beri sonuç {net}. Zarar sınırından kullanılan: {used} / {limit}. Açık reklam: {n}.", "disputed": "Sonuca dahil değil: açık banka itirazlarında {usd}."},
}

def many(n, one: str, two: str, few: str, lots: str) -> str:
    """Arabic counts: 1, 2, 3 to 10, and the rest."""
    n = int(n)
    return one if n == 1 else two if n == 2 else f"{n} {few}" if n <= 10 else f"{n} {lots}"


def orders(n) -> str:
    return many(n, "طلب واحد", "طلبين", "طلبات", "طلب")


# (pattern of the English reason, Arabic). Groups are kept as they are.
AR = [(re.compile(a), b) for a, b in (
    (r"(\d+) orders for ([\d.]+) USD; chance of a winner (\S+)", r"جاب \1 طلب بصرف \2 دولار، واحتمال إنه يكسب \3"),
    (r"still undecided after (\d+) break-evens \((\d+) orders for ([\d.]+) USD\)", r"أخد فرصته كاملة ولسه مش باين إنه بيكسب (\2 طلب بصرف \3 دولار)"),
    (r"last 7 days cost ([\d.]+|inf) an order, break-even is ([\d.]+)", r"الطلب كلّف \1 دولار آخر 7 أيام، والتعادل عند \2"),
    (r"(\d+) orders in 7 days at ([\d.]+), break-even ([\d.]+)", r"\1 طلب في 7 أيام بتكلفة \2 دولار للطلب، والتعادل عند \3"),
    (r"order cost ([\d.]+|inf) is over 80% of break-even ([\d.]+)", r"تكلفة الطلب \1 دولار قربت من التعادل \2"),
    (r"30% less than now \(([\d.]+) spent a day\)\.", r"أقل من دلوقتي بـ 30% (الصرف \1 في اليوم)."),
    (r"from ([\d.]+) to ([\d.]+) USD a day\.", r"من \1 إلى \2 دولار في اليوم."),
    (r"from ([\d.]+) to ([\d.]+) USD a day, approved\.", r"من \1 إلى \2 دولار في اليوم، بموافقتك."),
    (r"refund rate (\d+%)", r"\1 من المشترين رجعت لهم فلوسهم"),
    (r"stock covers ([\d.]+) days", r"المخزون يكفي \1 يوم بس"),
    (r"\band\b(?= المخزون)", "و"),
    (r"product:(\S+): (\d+) of (\d+) buyers of 30 days got their money back\. Maybe a bad batch: `rb\.bad-batch` before one more is shipped",
     r"المنتج \1: \2 من \3 مشترين آخر 30 يوم رجعت لهم فلوسهم. ممكن تكون دفعة بضاعة فيها عيب: مفيش قطعة تتشحن قبل ما نفحص"),
    (r"its product is not on sale", "المنتج مش معروض للبيع"),
    (r"the product loses money before advertising", "المنتج بيخسر من قبل الإعلان"),
    (r"stop everything", "إيقاف كل الصرف"),
    (r"selling at a price nobody approved", "بيتباع بسعر محدش وافق عليه"),
    (r"price of (\S+) is ([\d.]+) but the approved price is ([\d.]+)", r"سعر المنتج \1 في المتجر \2، والسعر المتفق عليه \3"),
    (r"ad spend this month ([\d.]+) USD reached the cap of ([\d.]+)", r"صرف الإعلانات الشهر ده وصل \1 دولار، والسقف \2"),
    (r"ad spend ([\d.]+) USD in a day against a cap of ([\d.]+)", r"الإعلانات صرفت \1 دولار في يوم، والسقف \2"),
    (r"; most of it (\S+), ([\d.]+), budget now ([\d.]+): set it back before it runs again", r"، أغلبهم من \1 (\2)، وميزانيته دلوقتي \3: لازم ترجع زي ما كانت قبل ما يشتغل تاني"),
    (r"; most of it (\S+), ([\d.]+), set it back before it runs again", r"، أغلبهم من \1 (\2): ميزانيته لازم ترجع زي ما كانت قبل ما يشتغل تاني"),
    (r"(\d+) orders went to the supplier and have no parcel number after more than (\d+) working days \(oldest (\S+): (.*?)\): ask the supplier today, then write to the buyers",
     lambda m: f"{orders(m[1])} عند المورد من أكتر من {m[2]} أيام شغل ولسه من غير رقم تتبع (أقدمهم من {m[3]}: {m[4]}): نسأل المورد النهارده ونكتب للعملاء"),
    (r"from ([\d.]+) to ([\d.]+) USD a day, approved\. Not done yet", r"من \1 إلى \2 دولار في اليوم، انت وافقت عليها ولسه ماتعملتش"),
    (r"total loss (-?[\d.]+) USD reached the limit", r"الخسارة من البداية وصلت الحد (\1 دولار)"),
    (r"this month's loss (-?[\d.]+) USD reached the limit", r"خسارة الشهر وصلت الحد (\1 دولار)"),
    (r"dispute rate ([\d.]+%): (\d+) disputes on (\d+) card orders in 30 days(?:, (\d+) USD in them)?", r"\2 نزاع عند البنوك على \3 طلب بالكارت في 30 يوم (\1)"),
    (r"dispute rate ([\d.]+%) \((\d+) in 30 days\): `rb\.dispute` today, no budget increases; from 0\.9% pause the products that cause them", r"نسبة النزاعات \1 (\2 في 30 يوم): نرد عليها النهارده، ومفيش زيادة ميزانية"),
    (r"(\d+) disputes on (\d+) card orders in 30 days(?:, (\d+) USD in them)?: `rb\.dispute` today, no budget increases", r"\1 نزاع على \2 طلب بالكارت في 30 يوم: نرد عليهم النهارده، ومفيش زيادة ميزانية"),
    (r"the stop switch says PAUSE ALL", "مفتاح الإيقاف مكتوب فيه: وقّف كل حاجة"),
    (r"(\d+) orders in the store were never processed: backfill before anything else", lambda m: f"{orders(m[1])} في المتجر لسه ماراحش للمورد: ده قبل أي حاجة"),
    (r"payout (\d+) business days late: no budget increases until it lands", lambda m: f"تحويل الفلوس متأخر {many(m[1], 'يوم شغل', 'يومين شغل', 'أيام شغل', 'يوم شغل')}: مفيش زيادة ميزانية لحد ما يوصل"),
    (r"(\d+) runs in a row could not read the numbers", r"\1 مرات ورا بعض ماعرفتش أقرا الأرقام"),
    (r"cannot read the platforms \((?:.*?(Meta|TikTok|Google|Shopify)(?:Ads)?Error)?.*\): nothing was judged, look at the ad account by hand now",
     lambda m: f"مش قادر أقرا {m[1] or 'المنصات'}، فماحكمتش على أي إعلان. محتاج بصة منك على حساب الإعلانات دلوقتي"),
    (r"spend unknown: (\w+): .*", r"صرف \1 مش معروف دلوقتي"),
    (r"^(\d+) paused, all of them off", r"\1 إعلان، ومفيش حاجة لسه شغالة هناك"),
    (r"repair the access before the next daily run: if that one cannot read the numbers either, every ad that can be reached is paused", "لازم نصلح الدخول قبل تشغيل بكرة: لو ماعرفتش أقرا الأرقام مرة كمان، كل الإعلانات اللي أقدر أوصلها هتقف"),
    (r"data is ([\d.]+) hours old: no decisions today", r"الأرقام قديمة من \1 ساعة: مفيش قرارات النهارده"),
    (r"(\d+) orders were paid far under the approved price \((.*?)\): hold them, do not ship", lambda m: f"{orders(m[1])} مدفوع أقل بكتير من السعر المتفق عليه ({m[2]}): مايتشحنش"),
    (r"active ad set (\S+) has no known product tag: it spends and nobody judges it\. Tag it or pause it", r"الإعلان \1 شغال ومش مربوط بمنتج: بيصرف ومحدش بيراجعه. نربطه أو نوقفه"),
    (r"daily budgets could spend ([\d.]+) USD with platform overspend, cap is ([\d.]+)", r"الميزانيات ممكن تصرف لحد \1 دولار في يوم، والسقف اللي حطيته \2. لو المنتج ده بيكسب، ده وقت رفع السقف"),
    (r"monthly ad cap reached", "سقف إعلانات الشهر خلص"),
    (r"(.+?): (\d+) paused, all of them off", r"\1: وقفت \2 وماسبتش حاجة شغالة"),
    (r"(\S+) could not be paused \((.*?)\): pause it by hand in its own app now", r"\1 ماعرفتش أوقفها (\2): وقفها بإيدك من التطبيق بتاعها دلوقتي"),
    (r"back to ([\d.]+)", r"ترجع \1"),
    (r"in a row\b", "ورا بعض"),
    (r"ad:(\S+): its budget is ([\d.]+) a day now and was ([\d.]+) at the last run\. Nobody signed that here", r"ميزانية ad:\1 بقت \2 دولار في اليوم وكانت \3 آخر مرة، ومحدش وقّع على كده هنا"),
    (r"back to the last budget that was known here: with this one a day could cost more than your limit", "رجّعتها لآخر ميزانية معروفة هنا: بالجديدة اليوم كان ممكن يعدي حدك"),
    (r"a day could cost more than your limit and its budget could not be lowered", "اليوم كان ممكن يعدي حدك والميزانية مانزلتش"),
    (r"the running budgets add up to ([\d.]+) a day, your limit is ([\d.]+)", r"مجموع الميزانيات الشغالة \1 دولار في اليوم، وحدك \2"),
    (r"the running budgets could cost ([\d.]+) USD on a day when the platforms overspend, your limit is ([\d.]+): lower one, or set a new limit", r"الميزانيات الشغالة ممكن تصرف \1 دولار في يوم لو المنصات زوّدت، وحدك \2: ننزّل واحدة، أو تحدد حد جديد"),
)]
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:\+\d\d:\d\d|Z)? ?")


def for_owner(lang: str, ar: str, en: str) -> str:
    """The reason on the owner's phone, in a language they read."""
    return ar if lang.split("-")[0] == "ar" else en


def say(text: str, lang: str) -> str:
    text = STAMP.sub("", text)
    if lang.split("-")[0] == "ar":
        text = text.replace("; before that: ", "، وقبلها: ").replace("PAUSE ALL: ", "")
        for pattern, ar in AR:
            text = pattern.sub(ar, text)
    return text
