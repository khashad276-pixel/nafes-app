# منصة نافس الذكية المدرسية

منصة تدريب واختبارات وتحليل أداء وخطط علاجية وقياس أثر، متعددة المدارس (Multi-Tenant)، عربية RTL، تعمل بنمط Local-First مع مزامنة. مشروع مستقل تمامًا عن «منصة المعلم أحمد مكتلي الذكية».

## المتطلبات
Python 3.11+، Flask 3.1، cryptography، openpyxl، pypdf. للأفضل: `pdftotext` و`pdftoppm` و`tesseract` (لغة ara) لاستخراج نصوص PDF العربية، وGoogle Chrome/Chromium لإنتاج PDF وPNG.

## التثبيت والتشغيل
```bash
pip install -r requirements.txt
python3 scripts/create_admin.py --username admin        # حساب مسؤول نافس والتدريب (تُطلب كلمة المرور)
python3 scripts/run_server.py --port 8080               # التشغيل (مركزي)
```
افتح `http://127.0.0.1:8080`، سجّل الدخول، ثم من «المدارس والتراخيص» أنشئ مدرسة (يمكن إنشاء حساب المدير مع المدرسة). بيانات التشغيل في `data/` (يمكن تغييره بـ `NAFES_DATA`).

## الاختبارات
`python3 -m pytest tests -q` (22 اختبارًا تغطي: العزل، الصلاحيات، الاستيراد والفهرسة، الأسئلة، الاختبارات، التصحيح، الاعتماد، الخطط العلاجية، قياس الأثر، المزامنة، النسخ الاحتياطي، التقارير).

## هيكل المشروع
- `nafes/db.py` المخطط و`Repo` (عزل المدارس) — `nafes/auth.py` الصلاحيات — `nafes/security.py` التشفير وكلمات المرور
- `nafes/routes/*` واجهات API — `nafes/services/*` منطق الأعمال (استيراد، توليد أسئلة، تحليل، علاج، مزامنة، نسخ، تقارير)
- `nafes/static` واجهة SPA عربية (PWA) — `nafes/templates` قوالب التقارير وصفحة الطالب
- `scripts/` أدوات التشغيل — `docs/` التوثيق — `tests/` الاختبارات

المراجع: [مخطط قاعدة البيانات](database-schema.md) · [النسخ الاحتياطي](backup-restore.md) · [النشر على خادم آمن](deployment.md) · [النسخة المحلية والمزامنة](offline-sync.md) · [أدلة الاستخدام](user-guides.md) · [تقرير الوظائف المنفذة وغير المكتملة](status-report.md)
