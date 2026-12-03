# Stage213 – استعادة قاعدة Seed المفقودة

## سبب فشل البناء
حزمة Stage212 لم تتضمن المسار `seed/OarSailPro.sqlite` رغم أن:
- `build_windows.bat` يمرر المجلد `seed` إلى PyInstaller.
- اختبارات `tests/test_stage70_clean_seed.py` تتوقع وجود قاعدة Seed في هذا المسار.
- مدقق الإصدار يتحقق من وجود Seed داخل التطبيق المبني.

## الإصلاح
- استعادة ملف `seed/OarSailPro.sqlite` من حزمة Stage202 المرجعية المتاحة في المحادثة.
- لم يتم نسخ مجلد `DATA` أو أي قاعدة تشغيل للمستخدم.
- لم يتم تغيير `src/database.py` أو مسارات بيانات المستخدم.
- الملف المستعاد: 598,016 بايت.
- SHA-256: `e87662b5524cdbe31b55e103c61c7afef50a5496ba69536db1aa5104e49e3430`

## تحقق Seed
- `PRAGMA integrity_check`: `ok`
- `PRAGMA foreign_key_check`: لا توجد مخالفات.
- العملاء: 274، الكباتن: 19، المراكب: 18، الحسابات: 36، خطط الاشتراك: 4.
- الجداول التشغيلية والمالية المحددة في اختبار Stage70 فارغة.

## الاختبارات المنفذة بعد الإصلاح
`tests/test_stage70_clean_seed.py` و`tests/test_stage140_six_captain_payment_ui.py` و`tests/test_stage167_kayak_actionbar.py`: **10 passed**.
`compileall` لملفات `src` و`tests` ومدقق الإصدار: نجح.

## ما لم يتم
لم يتم تشغيل مجموعة الاختبارات الكاملة، ولم يتم بناء PyInstaller أو Inno Setup على Windows، ولم يتم اختبار Setup.exe أو تشغيل البرنامج على Windows 11. هذه الحزمة مصدرية مصححة وليست مثبتًا نهائيًا.
