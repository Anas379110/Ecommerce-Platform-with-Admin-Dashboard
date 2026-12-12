# Ecommerce Platform with Admin Dashboard

[English](#english) | [العربية](#العربية)

## English

A Django 5 storefront foundation with a bilingual (Arabic/English) storefront, session authentication, and an order pipeline built for correctness under concurrency.

### Features

- Bilingual storefront (Arabic RTL / English LTR): catalog, register, login, order placement, order tracking
- Stock reservation that cannot oversell: concurrent orders on the last unit are serialized, verified by multithreaded tests on PostgreSQL 14
- Unpaid reservations expire exactly once through a sweep; paid orders can never be released, and released orders can never be paid
- Owner-only order access; anonymous and cross-customer reads are rejected
- JSON API alongside the HTML pages: `GET /api/products`, `POST /api/orders`, `GET /api/orders/<id>`, `POST /api/auth/register|login|logout`
- CSRF enforced on every write; prices always come from the server, never from the client
- Docker image with CI that builds the image and runs the full test suite inside the container on every push

### Tests

39 tests run against an isolated PostgreSQL 14, including concurrency races (oversell, double release, sweep vs manual release). GitHub Actions runs the same suite inside the built image.

### Run locally

```bash
pip install -r backend/requirements.txt
DJANGO_SECRET_KEY=dev python -m django test backend.shop --settings=backend.settings
```

### Status

Active development on the `build/commerce-foundation` branch. Deployment is pending.

## العربية

أساس متجر إلكتروني بجانب Django 5 مع واجهة ثنائية اللغة (عربي/إنجليزي)، ومصادقة بالجلسات، وخط طلبات مصمم لصحة السلوك تحت التزامن.

### المزايا

- واجهة ثنائية اللغة (عربي باتجاه RTL / إنجليزي LTR): كتالوج، تسجيل، دخول، إرسال طلب، تتبع الطلب
- حجز مخزون لا يسمح بالبيع فوق المتاح: الطلبات المتزامنة على آخر وحدة تُسلسل، ومتحقق منها باختبارات متعددة الخيوط على PostgreSQL 14
- الحجوزات غير المدفوعة تنتهي مرة واحدة بالضبط عبر كنّاسة؛ الطلبات المدفوعة لا تُحرَّر أبداً، والطلبات المحرَّرة لا تُدفع أبداً
- الوصول إلى الطلبات للمالك فقط؛ يُرفض المجهول وأي عميل آخر
- JSON API بجانب الصفحات: `GET /api/products` و`POST /api/orders` و`GET /api/orders/<id>` و`POST /api/auth/register|login|logout`
- حماية CSRF على كل عملية كتابة؛ الأسعار تأتي من الخادم دائماً ولا تُقبل من العميل
- صورة Docker مع CI يبني الصورة ويشغّل مجموعة الاختبارات كاملة داخل الحاوية عند كل دفع

### الاختبارات

39 اختباراً على PostgreSQL 14 معزول، منها سباقات تزامن (البيع فوق المتاح، التحرير المزدوج، الكنّاسة مقابل التحرير اليدوي). GitHub Actions يشغّل المجموعة نفسها داخل الصورة المبنية.

### التشغيل محلياً

```bash
pip install -r backend/requirements.txt
DJANGO_SECRET_KEY=dev python -m django test backend.shop --settings=backend.settings
```

### الحالة

تطوير نشط على فرع `build/commerce-foundation`. النشر لم يتم بعد.
