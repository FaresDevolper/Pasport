# RAV PASSPORT

## التشغيل
1. ثبت Python 3.11 أو أحدث ثم نفذ: `pip install -r requirements.txt`
2. من Discord Developer Portal أنشئ البوت وفعل **Message Content Intent** وانسخ التوكن
3. ادع البوت بصلاحيات: View Channels, Send Messages, Attach Files, Read Message History
4. انسخ `.env.example` إلى `.env` واملأ القيم
5. شغل: `python main.py`

## ربط MongoDB (Atlas المجاني)
1. أنشئ Cluster مجاني في mongodb.com/atlas
2. من Database Access أنشئ مستخدما وكلمة مرور
3. من Network Access أضف IP الاستضافة
4. من Connect ثم Drivers انسخ الرابط إلى `MONGO_URI`

## ملاحظات
- لا ترفع ملف `.env` إلى GitHub
- GitHub يحفظ الكود فقط، والبوت يحتاج استضافة تشغله
- لوضع شعار RAV الخاص: أضف `assets/logo.png` بخلفية شفافة
- خطوط DejaVu مرفقة في `assets/fonts`

## أوامر المالك
- `ختم الاسم اللون @الشخص` مثل: `ختم مركز أول ذهبي @فلان`. الألوان: ذهبي سماوي وردي بنفسجي أحمر أزرق أخضر أبيض فضي برتقالي. يظهر آخر 3
- `تجديد @الشخص` بعد دفعه 30 نقطة، ويجدد 5 أيام
- زر `داعم` لداعمي السيرفر
- ضع `NOTIFY_CHANNEL_ID` في `.env` لروم تنبيهات الانتهاء
- `جواز @الشخص` لإصدار جواز عضو وعرض زر الختم
- `وظيفة @الشخص المسمى` لإضافة الوظيفة أو تغييرها، وبدون مسمى لحذفها
- زر `2026` أو `متواجد 2025-2026` أسفل الجواز

## الخط العربي
ضع خطك باسم `assets/fonts/arabic.ttf` أو `arabic.otf`
