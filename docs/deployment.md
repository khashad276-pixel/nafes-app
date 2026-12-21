# النشر على خادم آمن

1. خادم Linux حديث، مستخدم غير جذري، Python 3.11+، وأدوات PDF/OCR وChromium إن لزمت التقارير والاستيراد.
2. `pip install -r requirements.txt`، ثم أنشئ المسؤول: `python3 scripts/create_admin.py --username admin`.
3. التشغيل بخادم إنتاج خلف وكيل عكسي HTTPS (nginx/Caddy) مع شهادة TLS:
   ```bash
   export NAFES_DATA=/var/lib/nafes NAFES_SECURE_COOKIE=1
   gunicorn -w 2 --threads 4 -b 127.0.0.1:8080 "nafes.wsgi:app"
   ```
   استخدم عاملًا (worker) واحدًا أو عاملين مع SQLite (وضع WAL مفعّل). للأحمال الكبيرة يُنقل إلى PostgreSQL مستقبلًا (غير منفذ).
4. أذونات `data/` للمستخدم الخدمي فقط (700) والمفاتيح (600) — يفعلها النظام تلقائيًا للمفاتيح.
5. رؤوس الأمان وCSP مفعّلة؛ لا يعتمد النظام على CDN خارجي.
6. فعّل جدول النسخ الاحتياطي (انظر backup-restore.md) وخزّن النسخ خارج الخادم.
7. روابط اختبارات الطلاب (`/exam/<token>`) محمية برمز عشوائي + رمز الطالب الشخصي مع تحديد معدل المحاولات. لا تفتح إلا على الخادم المركزي.
8. لا تُرسل بيانات الطلاب لأي خدمة خارجية؛ النظام لا يستدعي أي خدمة ذكاء اصطناعي سحابية.

## ملفات جاهزة
- `Dockerfile` (يثبّت أدوات PDF/OCR العربي وChromium): `docker build -t nafes . && docker run -d -p 8080:8080 -v nafes-data:/data nafes` ثم أنشئ المسؤول: `docker exec -it <container> python3 scripts/create_admin.py --username admin`.
- `deploy/nafes.service` (systemd) و`deploy/nginx.conf` (HTTPS وحد رفع 200 م.ب).
- نسخ احتياطي تلقائي كل 24 ساعة (`NAFES_BACKUP_HOURS`، وإيقافه `NAFES_AUTO_BACKUP=0`)، بدون مفاتيح التشفير؛ احفظ `secret.key` و`field.key` منفصلين.
- رمز QR لبوابة المدير يُولَّد محليًا (reportlab) ولا يمنح دخولًا دون تسجيل دخول.
