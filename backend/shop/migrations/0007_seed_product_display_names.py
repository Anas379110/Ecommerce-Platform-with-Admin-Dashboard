from django.db import migrations


DISPLAY = {
    "KEYBOARD-MK87": {
        "name_en": "Mechanical Keyboard MK87",
        "name_ar": "لوحة مفاتيح ميكانيكية MK87",
        "spec_en": "87 keys, hot-swap switches, USB-C",
        "spec_ar": "87 مفتاحًا، سويتشات قابلة للتبديل، منفذ USB-C",
    },
    "MOUSE-WL01": {
        "name_en": "Wireless Mouse WL01",
        "name_ar": "فأرة لاسلكية WL01",
        "spec_en": "2.4 GHz, 1600 DPI, silent clicks",
        "spec_ar": "تردد 2.4 غيغاهرتز، دقة 1600 DPI، نقرات صامتة",
    },
    "CABLE-USBC-2M": {
        "name_en": "USB-C Cable 2 m",
        "name_ar": "كابل USB-C بطول مترين",
        "spec_en": "USB-C to USB-C, 60 W charging",
        "spec_ar": "من USB-C إلى USB-C، شحن بقدرة 60 واط",
    },
}


def fill(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    for sku, fields in DISPLAY.items():
        Product.objects.filter(sku=sku, name_en="").update(**fields)


def unfill(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    Product.objects.filter(sku__in=DISPLAY).update(name_en="", name_ar="", spec_en="", spec_ar="")


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0006_product_currency_product_name_ar_product_name_en_and_more"),
    ]

    operations = [
        migrations.RunPython(fill, unfill),
    ]
