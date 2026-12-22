"""Every sentence on the dashboard, in English and Arabic, side by side.

TEXT[key] = (English, Arabic). tests/test_i18n.py fails if a key used anywhere is missing or
if one language is empty. Digits stay 0-9 in both languages, as is usual in Lebanon.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import current_app, g, request, session

LANGS = ("en", "ar")

TEXT = {
    "app.name": ("Orchard Scanner", "ماسح البستان"),
    "aid.short": ("A screening aid, never a diagnosis.", "أداة للفحص الأولي، وليست تشخيصاً."),
    "aid.long": ("Screening aid, not a diagnosis. An expert must confirm every result.",
                 "أداة للفحص الأولي وليست تشخيصاً. يجب أن يؤكد خبير كل نتيجة."),
    "sim.short": ("Simulated", "محاكاة"),
    "sim.long": ("Made by a test program, not recorded in an orchard.", "بيانات من برنامج اختبار، ولم تُسجَّل في بستان."),

    # navigation
    "nav.main": ("Main", "القائمة الرئيسية"), "nav.skip": ("Skip to content", "الانتقال إلى المحتوى"),
    "nav.map": ("Map", "الخريطة"), "nav.review": ("Review", "المراجعة"), "nav.photos": ("Photos", "الصور"),
    "nav.history": ("History", "السجل"), "nav.advice": ("Advice", "الإرشادات"), "nav.settings": ("Settings", "الإعدادات"),
    "nav.upload": ("Upload", "رفع جولة"), "nav.logout": ("Log out", "تسجيل الخروج"),
    "pick.orchard": ("Orchard", "البستان"), "pick.scan": ("Scan", "الجولة"), "pick.show": ("Show", "عرض"),
    "pick.all_scans": ("All scans", "كل الجولات"),
    "page.prev": ("Previous", "السابق"), "page.next": ("Next", "التالي"), "page.of": ("Page {a} of {b}", "صفحة {a} من {b}"),
    "form.save": ("Save", "حفظ"), "form.cancel": ("Cancel", "إلغاء"), "form.edit": ("Edit", "تعديل"),
    "form.saved": ("Saved.", "تم الحفظ."),

    # login and passwords
    "login.title": ("Log in", "تسجيل الدخول"), "login.go": ("Log in", "دخول"),
    "login.username": ("User name", "اسم المستخدم"), "login.password": ("Password", "كلمة المرور"),
    "login.promise": ("Know which trees to check before you walk the rows.", "اعرف أي الأشجار تفحص قبل أن تمشي بين الصفوف."),
    "login.help": ("No account, or forgot your password? Ask the person who runs this dashboard.",
                   "ليس لديك حساب أو نسيت كلمة المرور؟ اسأل المسؤول عن هذه اللوحة."),
    "login.wrong": ("The user name or password is wrong.", "اسم المستخدم أو كلمة المرور غير صحيحة."),
    "login.wait": ("Too many wrong attempts. Try again in 15 minutes.", "محاولات خاطئة كثيرة. حاول مجدداً بعد 15 دقيقة."),
    "pw.title": ("Change password", "تغيير كلمة المرور"), "pw.go": ("Change password", "تغيير كلمة المرور"),
    "pw.must": ("Choose your own password to continue. The one you were given is temporary.",
                "اختر كلمة مرور خاصة بك للمتابعة. الكلمة التي أُعطيت لك مؤقتة."),
    "pw.current": ("Current password", "كلمة المرور الحالية"), "pw.new": ("New password", "كلمة المرور الجديدة"),
    "pw.again": ("New password again", "كلمة المرور الجديدة مرة أخرى"),
    "pw.rule": ("At least 10 characters. A few random words work well.", "10 أحرف على الأقل. بضع كلمات عشوائية خيار جيد."),
    "pw.short": ("The new password needs at least 10 characters.", "يجب أن تتكون كلمة المرور الجديدة من 10 أحرف على الأقل."),
    "pw.long": ("The new password is too long.", "كلمة المرور الجديدة طويلة جداً."),
    "pw.weak": ("That password is too easy to guess.", "كلمة المرور هذه سهلة التخمين."),
    "pw.same": ("Choose a password different from the current one.", "اختر كلمة مرور مختلفة عن الحالية."),
    "pw.differ": ("The two new passwords are not the same.", "كلمتا المرور الجديدتان غير متطابقتين."),
    "pw.current_wrong": ("The current password is wrong.", "كلمة المرور الحالية غير صحيحة."),
    "pw.changed": ("Password changed. Other devices were logged out.", "تم تغيير كلمة المرور، وسُجّل الخروج من الأجهزة الأخرى."),

    # words for results
    "pin.red": ("Scab", "جرب"), "pin.orange": ("Needs review", "بحاجة إلى مراجعة"),
    "class.scab": ("Apple scab", "جرب التفاح"), "class.other_disease": ("Other problem", "مشكلة أخرى"),
    "class.healthy": ("Healthy", "سليم"),
    "feedback.confirmed": ("answered: problem", "الإجابة: مشكلة"), "feedback.rejected": ("answered: healthy", "الإجابة: سليمة"),
    "camera.chest_left": ("Left chest camera", "كاميرا الصدر اليسرى"),
    "camera.chest_right": ("Right chest camera", "كاميرا الصدر اليمنى"), "camera.head": ("Head camera", "كاميرا الرأس"),
    "lane.chest_left": ("Left", "يسار"), "lane.chest_right": ("Right", "يمين"), "lane.head": ("Head", "الرأس"),

    # map
    "empty.title": ("No scans yet", "لا توجد جولات بعد"),
    "empty.upload": ("When the wearable uploads a scan, the places to check appear here. You can also upload one yourself.",
                     "عندما يرفع الجهاز جولة، تظهر هنا الأماكن التي يجب فحصها. ويمكنك أيضاً رفع جولة بنفسك."),
    "empty.ask": ("When a scan of one of your orchards arrives, the places to check appear here. If you expected one, ask the person who runs this dashboard to give you access.",
                  "عندما تصل جولة لأحد بساتينك، تظهر هنا الأماكن التي يجب فحصها. إذا كنت تتوقع جولة، فاطلب من المسؤول عن اللوحة منحك الصلاحية."),
    "map.loading": ("Finding places to check…", "جارٍ تحديد أماكن الفحص…"),
    "map.filter": ("Filter", "تصفية"), "map.nearest": ("Nearest first", "الأقرب أولاً"), "map.back": ("All places", "كل الأماكن"),
    "map.aria": ("Map of the places to check. The same places are in the list.", "خريطة أماكن الفحص. الأماكن نفسها موجودة في القائمة."),
    "map.locate": ("Where am I?", "أين أنا؟"),
    "map.sub": ("{photos} · {when}", "{photos} · {when}"),
    "map.satellite": ("Satellite", "قمر صناعي"), "map.satellite2": ("Satellite (MapTiler)", "قمر صناعي (MapTiler)"),
    "map.street": ("Streets", "شوارع"), "map.plan": ("Walked path only (no internet)", "مسار الجولة فقط (بلا إنترنت)"),
    "map.no_tiles": ("Map photos cannot load. Showing the walked path instead.", "تعذّر تحميل صور الخريطة. يظهر مسار الجولة بدلاً منها."),
    "map.no_position": ("Your position is not available. Allow location for this page and try again outdoors.",
                        "موقعك غير متاح. اسمح بالوصول إلى الموقع لهذه الصفحة وحاول مجدداً في الهواء الطلق."),
    "map.accuracy": ("Your position, within about {m} m", "موقعك، بدقة {m} م تقريباً"),
    "map.away": ("{m} m away", "يبعد {m} م"), "map.away_km": ("{km} km away", "يبعد {km} كم"),
    "map.failed": ("The places could not be loaded.", "تعذّر تحميل الأماكن."), "map.retry": ("Try again", "حاول مجدداً"),
    "map.all_clear": ("The model flagged nothing in this scan. That does not prove the orchard is healthy.",
                      "لم يُشِر النموذج إلى أي شيء في هذه الجولة. هذا لا يثبت أن البستان سليم."),
    "map.filtered": ("Both kinds are hidden. Switch one on to see places.", "النوعان مخفيان. فعّل أحدهما لرؤية الأماكن."),
    "map.more": ("Show {n} more ({left} left)", "عرض {n} أخرى (بقي {left})"),
    "map.nogps_link": ("See them", "عرضها"),
    "place.n": ("Place {n}", "المكان {n}"),
    "place.why": ("{flagged} of {photos} photos taken here were flagged", "أُشير إلى {flagged} من أصل {photos} صور التُقطت هنا"),
    "place.reviewed": ("{n} answered", "أُجيب عن {n}"),
    "place.photo_of": ("Photo {a} of {b}", "صورة {a} من {b}"),
    "strip.title": ("Your walk, from start to end", "جولتك من البداية إلى النهاية"),
    "strip.help": ("One row per camera. Tap a mark to open the photo.", "صف لكل كاميرا. المس علامة لفتح الصورة."),

    # one photo
    "photo.failed": ("This photo could not be loaded.", "تعذّر تحميل هذه الصورة."),
    "photo.title": ("Photo", "الصورة"), "photo.alt": ("Leaf photo taken by the wearable", "صورة ورقة التقطها الجهاز"),
    "photo.none": ("The wearable sent no photo for this result.", "لم يرسل الجهاز صورة لهذه النتيجة."),
    "photo.deleted": ("This photo was deleted.", "حُذفت هذه الصورة."), "photo.blurred": ("Blurred photo", "صورة غير واضحة"),
    "photo.prev": ("Previous photo", "الصورة السابقة"), "photo.next": ("Next photo", "الصورة التالية"),
    "photo.on_map": ("Show this scan on the map", "عرض هذه الجولة على الخريطة"),
    "photo.delete": ("Delete photo", "حذف الصورة"),
    "photo.delete_ask": ("Delete this photo for good, for example because it shows a person? The result stays, without its photo.",
                         "هل تريد حذف هذه الصورة نهائياً، مثلاً لأنها تُظهر شخصاً؟ تبقى النتيجة بدون صورتها."),
    "photo.delete_yes": ("Delete for good", "حذف نهائي"), "photo.gone": ("Photo deleted.", "حُذفت الصورة."),
    "photos.none": ("No photos match.", "لا توجد صور مطابقة."),
    "result.red": ("Looks like apple scab", "يبدو أنه جرب التفاح"), "result.orange": ("Needs review", "بحاجة إلى مراجعة"),
    "result.none": ("Nothing flagged", "لم يُشَر إلى أي مشكلة"), "result.rejected": ("Rejected: no longer on the map", "مرفوضة: لم تعد على الخريطة"),
    "result.model": ("The model says: {cls}.", "يقول النموذج: {cls}."),
    "result.meter": ("Confidence {c}, limit {t}", "الثقة {c}، الحد {t}"),
    "why.red": ("The model is above the {t} limit for scab. It can still be wrong.", "تجاوز النموذج حد {t} لنتيجة الجرب، ومع ذلك قد يخطئ."),
    "why.other": ("The model saw damage that does not look like scab. It cannot name the cause.", "رأى النموذج ضرراً لا يشبه الجرب، ولا يستطيع تحديد السبب."),
    "why.low": ("The model is below the {t} limit, so a person should look.", "النموذج دون حد {t}، لذلك يجب أن ينظر شخص إلى الصورة."),
    "why.healthy": ("The model is above the {t} limit for healthy. It can still miss a problem.", "تجاوز النموذج حد {t} لنتيجة سليم، ومع ذلك قد تفوته مشكلة."),
    "why.rejected": ("Someone looked at this photo and saw a healthy leaf.", "نظر شخص إلى هذه الصورة ورأى ورقة سليمة."),
    "result.missed": ("A person saw a problem here", "رأى شخص مشكلة هنا"),
    "why.missed": ("The model called this leaf healthy. The answer is kept for retraining, but pins show model results only, so this is not on the map.",
                   "اعتبر النموذج هذه الورقة سليمة. تُحفظ الإجابة لإعادة التدريب، لكن العلامات تعرض نتائج النموذج فقط، لذا لا تظهر على الخريطة."),
    "answer.ask": ("What do you see on this leaf?", "ماذا ترى على هذه الورقة؟"),
    "answer.scab": ("Scab", "جرب"), "answer.other_disease": ("Another problem", "مشكلة أخرى"), "answer.healthy": ("Healthy leaf", "ورقة سليمة"),
    "answer.confirm": ("Confirms the pin", "يؤكد العلامة"), "answer.reject": ("Rejects the pin", "يرفض العلامة"),
    "answer.by": ("Answered by {who} ({role}), {when}", "أجاب {who} ({role})، {when}"),
    "answer.undo": ("Undo", "تراجع"), "answer.saved": ("Answer saved.", "تم حفظ الإجابة."),
    "answer.removed": ("Answer removed.", "أُزيلت الإجابة."),
    "answer.lost": ("Not saved: no connection. Try again.", "لم يُحفظ: لا يوجد اتصال. حاول مجدداً."),
    "fact.time": ("Time", "الوقت"), "fact.camera": ("Camera", "الكاميرا"), "fact.place": ("Position", "الموقع"),
    "fact.orchard": ("Orchard", "البستان"), "fact.model": ("Model", "النموذج"), "fact.no_gps": ("No GPS position", "لا يوجد موقع GPS"),
    "fact.place_note.chest_left": ("Where the wearer stood. The tree is a few metres to their left.", "مكان وقوف حامل الجهاز. الشجرة على بُعد أمتار قليلة إلى يساره."),
    "fact.place_note.chest_right": ("Where the wearer stood. The tree is a few metres to their right.", "مكان وقوف حامل الجهاز. الشجرة على بُعد أمتار قليلة إلى يمينه."),
    "fact.place_note.head": ("Where the wearer stood. The tree is a few metres away.", "مكان وقوف حامل الجهاز. الشجرة على بُعد أمتار قليلة."),

    # review queue and photo filters
    "review.keys": ("Keys: 1 scab, 2 another problem, 3 healthy, S skip", "المفاتيح: 1 جرب، 2 مشكلة أخرى، 3 سليمة، S تخطٍّ"),
    "review.skip": ("Skip", "تخطٍّ"), "review.done": ("Nothing left to review", "لا شيء بحاجة إلى مراجعة"),
    "review.done_long": ("Every uncertain photo you can see has an answer.", "كل صورة غير مؤكدة يمكنك رؤيتها أُجيب عنها."),
    "review.see": ("See photos with a problem", "عرض الصور التي فيها مشكلة"),
    "show.flagged": ("All flagged", "كل ما أُشير إليه"), "show.scab": ("Scab", "جرب"), "show.review": ("Needs review", "بحاجة إلى مراجعة"),
    "show.todo": ("Not answered yet", "لم يُجَب عنها بعد"), "show.confirmed": ("Answered: problem", "الإجابة: مشكلة"), "show.rejected": ("Answered: healthy", "الإجابة: سليمة"),
    "show.healthy": ("Healthy", "سليمة"), "show.nogps": ("No GPS", "بلا GPS"), "show.blurred": ("Blurred", "غير واضحة"), "show.all": ("Everything", "الكل"),

    # history, comparison, export
    "history.share": ("Flagged photos in each scan", "الصور المشار إليها في كل جولة"),
    "history.share_help": ("As a share of all photos, so a long scan and a short one can be compared.", "كنسبة من كل الصور، لتسهل مقارنة جولة طويلة بأخرى قصيرة."),
    "scan.delete": ("Delete scan", "حذف الجولة"),
    "scan.delete_ask": ("Delete this scan, its photos and all answers for good? The wearable cannot send it again.",
                        "هل تريد حذف هذه الجولة وصورها وكل الإجابات نهائياً؟ لن يستطيع الجهاز إرسالها مجدداً."),
    "scan.delete_yes": ("Delete for good", "حذف نهائي"), "scan.gone": ("Scan deleted.", "حُذفت الجولة."),
    "compare.title": ("What changed between two scans", "ما الذي تغيّر بين جولتين"),
    "compare.need_two": ("This needs two scans of the same orchard.", "يتطلب هذا جولتين في البستان نفسه."),
    "compare.old": ("Earlier scan", "الجولة الأقدم"), "compare.new_scan": ("Later scan", "الجولة الأحدث"),
    "compare.new": ("New places", "أماكن جديدة"), "compare.new_help": ("Flagged now. Photographed before without being flagged.", "أُشير إليها الآن، وصُوّرت سابقاً دون إشارة."),
    "compare.both": ("Still there", "ما زالت موجودة"), "compare.both_help": ("Flagged in both scans, within 8 m of each other.", "أُشير إليها في الجولتين، ضمن 8 أمتار."),
    "compare.gone": ("Not flagged this time", "لم يُشَر إليها هذه المرة"), "compare.gone_help": ("Photographed again and not flagged. This does not prove the problem is gone.", "صُوّرت مجدداً ولم يُشَر إليها. هذا لا يثبت زوال المشكلة."),
    "compare.not_scanned_before": ("Not scanned before", "لم تُصوَّر من قبل"), "compare.not_scanned_before_help": ("Flagged now, but the earlier scan took no photos here.", "أُشير إليها الآن، لكن الجولة السابقة لم تصوّر هنا."),
    "compare.not_rescanned": ("Not scanned again", "لم تُصوَّر مجدداً"), "compare.not_rescanned_help": ("Flagged before, but the later scan took no photos here.", "أُشير إليها سابقاً، لكن الجولة اللاحقة لم تصوّر هنا."),
    "compare.caution": ("Places are matched by GPS, which can be a few metres off. Check on foot before you decide.",
                        "تُطابَق الأماكن بواسطة GPS الذي قد يخطئ ببضعة أمتار. تحقق سيراً على الأقدام قبل أن تقرر."),
    "export.title": ("Answers for retraining", "الإجابات لإعادة التدريب"),
    "export.help": ("Every photo that a person has answered, with the label they gave. The ZIP has one folder per label, ready for training.",
                    "كل صورة أجاب عنها شخص مع التصنيف الذي اختاره. يحتوي ملف ZIP على مجلد لكل تصنيف، جاهز للتدريب."),
    "export.csv": ("Table (CSV)", "جدول (CSV)"), "export.zip": ("Photos by label (ZIP)", "الصور حسب التصنيف (ZIP)"),

    # advice
    "advice.about": ("About: {what}", "حول: {what}"), "advice.looks": ("What it is", "ما هو"), "advice.do": ("What to do", "ماذا تفعل"),
    "advice.more": ("Open the advice page", "فتح صفحة الإرشادات"),
    "advice.placeholder": ("Placeholder: an agronomist has not written this advice yet. Ask your agronomist before you treat anything.",
                           "نص مؤقت: لم يكتب مهندس زراعي هذه الإرشادات بعد. اسأل مهندسك الزراعي قبل أي معالجة."),
    "advice.by": ("Written by {who} ({role}), {when}", "كتبها {who} ({role})، {when}"),
    "advice.source": ("Source", "المصدر"), "advice.source_ask": ("Source (book, institute or your own expertise)", "المصدر (كتاب أو معهد أو خبرتك)"),
    "advice.edit": ("Edit advice", "تعديل الإرشادات"),
    "advice.rules": ("Write general advice only. Do not name a pesticide or a dose. Leave a language empty to show the placeholder.",
                     "اكتب إرشادات عامة فقط. لا تذكر اسم مبيد أو جرعة. اترك لغة فارغة لإظهار النص المؤقت."),
    "advice.need_source": ("Give a source for the advice.", "اذكر مصدر الإرشادات."),
    "advice.versions": ("Earlier versions", "النسخ السابقة"),

    # upload
    "upload.title": ("Upload a scan", "رفع جولة"),
    "upload.help": ("Normally the wearable uploads by itself. Use this page for a scan package you have as a ZIP file, up to {mb} MB.",
                    "عادةً يرفع الجهاز الجولة تلقائياً. استخدم هذه الصفحة إذا كانت لديك جولة على شكل ملف ZIP، حتى {mb} ميغابايت."),
    "upload.choose": ("Choose a scan file, or drop it here", "اختر ملف الجولة أو أفلته هنا"), "upload.send": ("Upload", "رفع"),
    "upload.sending": ("Uploading…", "جارٍ الرفع…"), "upload.checking": ("Checking every photo…", "جارٍ فحص كل صورة…"),
    "upload.refused": ("The scan was refused. Nothing was stored.", "رُفضت الجولة ولم يُحفظ أي شيء."),
    "upload.lost": ("The connection was lost. You can safely upload the same file again.", "انقطع الاتصال. يمكنك رفع الملف نفسه مجدداً بأمان."),
    "upload.big": ("This file is larger than {mb} MB.", "حجم هذا الملف أكبر من {mb} ميغابايت."),
    "upload.stored": ("Scan stored. Opening the map…", "حُفظت الجولة. جارٍ فتح الخريطة…"),
    "upload.again": ("This scan was already here. Opening the map…", "هذه الجولة موجودة مسبقاً. جارٍ فتح الخريطة…"),

    # settings
    "set.account": ("My account", "حسابي"), "set.detection": ("Detection and upload", "الكشف والرفع"), "set.users": ("Users", "المستخدمون"),
    "set.devices": ("Devices", "الأجهزة"), "set.orchards": ("Orchards", "البساتين"), "set.activity": ("Activity", "النشاط"),
    "thr.title": ("Confidence limit", "حد الثقة"),
    "thr.help": ("Results below this limit are shown as “needs review”, whatever the model says. Old scans change too.",
                 "النتائج دون هذا الحد تظهر «بحاجة إلى مراجعة» مهما قال النموذج. يشمل ذلك الجولات القديمة."),
    "thr.low": ("Fewer to review, more missed", "مراجعة أقل، وأخطاء أكثر"), "thr.high": ("More to review, fewer missed", "مراجعة أكثر، وأخطاء أقل"),
    "thr.all_scans": ("in all scans you can see", "في كل الجولات التي يمكنك رؤيتها"),
    "thr.measured": ("Measured in Part 1: a disease the model never saw was missed 11.8% of the time at 90%, and 22.8% at 70%. At 90%, 5.8% of healthy leaves were flagged by mistake.",
                     "قيس في الجزء الأول: عند حد 90% فات النموذج 11.8% من حالات مرض لم يره من قبل، و22.8% عند 70%. وعند 90% أُشير خطأً إلى 5.8% من الأوراق السليمة."),
    "thr.admin_only": ("Only an administrator can change these settings.", "المدير وحده يمكنه تغيير هذه الإعدادات."),
    "thr.bad": ("The limit must be from 50% to 99%, and the upload size from 10 to 8000 MB.", "يجب أن يكون الحد بين 50% و99%، وحجم الرفع بين 10 و8000 ميغابايت."),
    "up.title": ("Uploads", "الرفع"), "up.max": ("Largest scan file, in MB", "أكبر حجم لملف الجولة (ميغابايت)"),
    "up.zone": ("Times without a time zone are read as {zone} time.", "الأوقات بلا منطقة زمنية تُقرأ بتوقيت {zone}."),
    "role.grower": ("Grower", "مزارع"), "role.agronomist": ("Agronomist", "مهندس زراعي"), "role.admin": ("Administrator", "مدير"),
    "role_does.grower": ("sees their orchards, answers, uploads, deletes", "يرى بساتينه ويجيب ويرفع ويحذف"),
    "role_does.agronomist": ("sees given orchards, answers, writes advice", "يرى البساتين المحددة ويجيب ويكتب الإرشادات"),
    "role_does.admin": ("sees and manages everything", "يرى كل شيء ويديره"),
    "users.add": ("Add a user", "إضافة مستخدم"), "users.name": ("Name", "الاسم"), "users.role": ("Role", "الدور"),
    "users.name_rule": ("3 to 32 letters, digits, dots or dashes, in English.", "من 3 إلى 32 حرفاً إنجليزياً أو رقماً أو نقطة أو شرطة."),
    "users.orchards": ("Orchards they can see", "البساتين التي يمكنه رؤيتها"), "users.create": ("Create user", "إنشاء مستخدم"),
    "users.temp": ("Temporary password for {who}:", "كلمة مرور مؤقتة لـ {who}:"),
    "users.temp_note": ("Shown only once. They must choose their own at the first login.", "تظهر مرة واحدة فقط. عليه اختيار كلمة خاصة به عند أول دخول."),
    "users.off": ("switched off", "موقوف"), "users.active": ("Can log in", "يمكنه تسجيل الدخول"),
    "users.sees_all": ("All orchards", "كل البساتين"), "users.sees_none": ("No orchards yet", "لا بساتين بعد"),
    "users.reset": ("Reset password", "إعادة تعيين كلمة المرور"),
    "users.self": ("You cannot switch off yourself or change your own role.", "لا يمكنك إيقاف حسابك أو تغيير دورك."),
    "users.bad": ("Check the name, user name and role.", "تحقق من الاسم واسم المستخدم والدور."),
    "users.taken": ("That user name is already used.", "اسم المستخدم هذا مستخدم بالفعل."),
    "dev.help": ("Each wearable proves who it is with a secret token. It can only add scans to its owner's orchards.",
                 "يثبت كل جهاز هويته برمز سري، ولا يمكنه إضافة جولات إلا إلى بساتين مالكه."),
    "dev.add": ("Add a device", "إضافة جهاز"), "dev.id": ("Device ID", "معرّف الجهاز"),
    "dev.id_rule": ("Must match device_id in the scans it sends.", "يجب أن يطابق device_id في الجولات التي يرسلها."),
    "dev.owner": ("Owner", "المالك"), "dev.create": ("Create token", "إنشاء رمز"), "dev.none": ("No devices yet", "لا أجهزة بعد"),
    "dev.token": ("Token for {who}:", "الرمز الخاص بـ {who}:"),
    "dev.token_note": ("Shown only once. Copy it to the device now.", "يظهر مرة واحدة فقط. انسخه إلى الجهاز الآن."),
    "dev.renew": ("New token", "رمز جديد"), "dev.revoke": ("Revoke", "إلغاء الرمز"), "dev.revoked": ("revoked", "ملغى"),
    "dev.seen": ("Last upload {when}", "آخر رفع {when}"), "dev.never": ("Has not uploaded yet", "لم يرفع شيئاً بعد"),
    "dev.bad": ("Check the device ID and the owner.", "تحقق من معرّف الجهاز والمالك."), "dev.taken": ("That device ID already exists.", "معرّف الجهاز هذا موجود بالفعل."),
    "orchards.help": ("A new orchard is added by its first scan. You can change its name here.", "يُضاف البستان الجديد مع أول جولة له. يمكنك تغيير اسمه هنا."),
    "orchards.name": ("Name", "الاسم"), "orchards.none": ("No orchards yet", "لا بساتين بعد"),
    "activity.help": ("The latest 300 events.", "آخر 300 حدث."), "activity.who": ("Who", "من"), "activity.what": ("What", "ماذا"), "activity.detail": ("Detail", "تفاصيل"),
    "act.login": ("Logged in", "تسجيل دخول"), "act.login_failed": ("Failed login", "محاولة دخول فاشلة"), "act.password_changed": ("Changed password", "تغيير كلمة المرور"),
    "act.scan_stored": ("Scan stored", "حفظ جولة"), "act.scan_refused": ("Scan refused", "رفض جولة"), "act.scan_deleted": ("Scan deleted", "حذف جولة"),
    "act.photo_deleted": ("Photo deleted", "حذف صورة"), "act.settings_changed": ("Settings changed", "تغيير الإعدادات"), "act.advice_changed": ("Advice changed", "تعديل الإرشادات"),
    "act.user_created": ("User created", "إنشاء مستخدم"), "act.user_changed": ("User changed", "تعديل مستخدم"), "act.password_reset": ("Password reset", "إعادة تعيين كلمة مرور"),
    "act.device_added": ("Device added", "إضافة جهاز"), "act.device_renewed": ("New device token", "رمز جديد لجهاز"), "act.device_revoked": ("Device revoked", "إلغاء جهاز"),
    "act.orchard_renamed": ("Orchard renamed", "تغيير اسم بستان"), "act.exported": ("Data exported", "تصدير بيانات"),

    # states and errors
    "state.offline": ("You are offline. What is on the screen stays, but nothing new can be loaded or saved.",
                      "أنت غير متصل. يبقى ما على الشاشة، لكن لا يمكن تحميل أو حفظ أي جديد."),
    "state.noscript": ("This page needs JavaScript.", "تحتاج هذه الصفحة إلى JavaScript."),
    "err.home": ("Go to the map", "الذهاب إلى الخريطة"), "err.login": ("Log in again.", "سجّل الدخول مجدداً."),
    "err.400": ("This request was not accepted", "لم يُقبل هذا الطلب"),
    "err.400_long": ("The page may have been open for too long. Go back, reload it and try again.", "ربما بقيت الصفحة مفتوحة لوقت طويل. عُد وأعد تحميلها ثم حاول مجدداً."),
    "err.403": ("You may not do this", "لا يمكنك القيام بهذا"), "err.403_long": ("Your account does not have permission for this action.", "ليس لحسابك صلاحية لهذا الإجراء."),
    "err.404": ("Not found", "غير موجود"), "err.404_long": ("It does not exist, or you do not have access to it.", "غير موجود، أو ليست لديك صلاحية للوصول إليه."),
    "err.413": ("Too large", "حجم كبير جداً"), "err.413_long": ("The server does not accept this much data at once.", "لا يقبل الخادم هذا الحجم من البيانات دفعة واحدة."),
    "err.500": ("Something went wrong", "حدث خطأ"), "err.500_long": ("The error was logged on the server. Try again.", "سُجّل الخطأ على الخادم. حاول مجدداً."),
}

# Arabic has six plural forms. Order: zero, one, two, few (3-10), many (11-99), other (100...).
PLURAL = {
    "n.places": (("No places to check", "1 place to check", "{n} places to check"),
                 ("لا أماكن للفحص", "مكان واحد للفحص", "مكانان للفحص", "{n} أماكن للفحص", "{n} مكاناً للفحص", "{n} مكان للفحص")),
    "n.photos": (("no photos", "1 photo", "{n} photos"),
                 ("لا صور", "صورة واحدة", "صورتان", "{n} صور", "{n} صورة", "{n} صورة")),
    "n.scans": (("no scans", "1 scan", "{n} scans"),
                ("لا جولات", "جولة واحدة", "جولتان", "{n} جولات", "{n} جولة", "{n} جولة")),
    "n.todo": (("Nothing to review", "1 photo to review", "{n} photos to review"),
               ("لا شيء للمراجعة", "صورة واحدة للمراجعة", "صورتان للمراجعة", "{n} صور للمراجعة", "{n} صورة للمراجعة", "{n} صورة للمراجعة")),
    "n.nogps": (("", "1 flagged photo has no GPS position, so it is not on the map.", "{n} flagged photos have no GPS position, so they are not on the map."),
                ("", "صورة واحدة مشار إليها بلا موقع GPS، لذا لا تظهر على الخريطة.", "صورتان مشار إليهما بلا موقع GPS، لذا لا تظهران على الخريطة.",
                 "{n} صور مشار إليها بلا موقع GPS، لذا لا تظهر على الخريطة.", "{n} صورة مشار إليها بلا موقع GPS، لذا لا تظهر على الخريطة.", "{n} صورة مشار إليها بلا موقع GPS، لذا لا تظهر على الخريطة.")),
}

MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    # Month names used in Lebanon, not the Gulf or Egyptian ones.
    "ar": ("كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول"),
}


def current_lang():
    if g.get("user"):
        return g.user["lang"]
    if session.get("lang") in LANGS:
        return session["lang"]
    return request.accept_languages.best_match(LANGS) or "en"


def t(key, **values):
    text = TEXT[key][LANGS.index(current_lang())]
    return text.format(**values) if values else text


def plural_form(lang, n):
    """Index into the forms of one language in PLURAL."""
    if lang == "en":
        return 0 if n == 0 else 1 if n == 1 else 2
    if n <= 2:
        return n
    return 3 if 3 <= n % 100 <= 10 else 4 if n % 100 >= 11 else 5


def tn(key, n):
    lang = current_lang()
    return PLURAL[key][LANGS.index(lang)][plural_form(lang, n)].format(n=n)


def pct(value):
    """One decimal, rounded down and never 100%: a model result is never certain (NFR-17)."""
    return f"{min(int(value * 1000 + 1e-6) / 10, 99.9):.1f}%"


def limit(value):
    """The threshold is an exact setting, not a model result, so it is shown without decimals."""
    return f"{round(value * 100)}%"


def local(utc_text):
    t_utc = datetime.strptime(utc_text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return t_utc.astimezone(ZoneInfo(current_app.config["TIMEZONE"]))


def day(utc_text):
    d = local(utc_text)
    return f"{d.day} {MONTHS[current_lang()][d.month - 1]} {d.year}"


def clock(utc_text, seconds=False):
    return local(utc_text).strftime("%H:%M:%S" if seconds else "%H:%M")


def when(utc_text, seconds=False):
    comma = "، " if current_lang() == "ar" else ", "
    return f"{day(utc_text)}{comma}{clock(utc_text, seconds)}"


def picker(utc_text):
    """Date for a narrow drop-down. Lebanese month names are long, so Arabic uses numbers."""
    if current_lang() == "ar":
        return local(utc_text).strftime("%d/%m/%Y · %H:%M")
    return f"{day(utc_text)} · {clock(utc_text)}"
