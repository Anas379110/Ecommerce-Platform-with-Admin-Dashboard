from django.db import migrations


def seed(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    for sku, stock, price in [
        ("KEYBOARD-MK87", 25, 18900),
        ("MOUSE-WL01", 40, 9900),
        ("CABLE-USBC-2M", 60, 1900),
    ]:
        Product.objects.get_or_create(sku=sku, defaults={"stock": stock, "unit_price_minor": price})


def unseed(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    Product.objects.filter(sku__in=["KEYBOARD-MK87", "MOUSE-WL01", "CABLE-USBC-2M"]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0004_order_status_paid"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
