from django.db import migrations


def add_el_badr(apps, schema_editor):
    Retailer = apps.get_model("catalog", "Retailer")
    Retailer.objects.get_or_create(
        slug="el-badr",
        defaults={"name": "El Badr", "website": "https://elbadrgroupeg.store/"},
    )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0004_listings")]

    operations = [migrations.RunPython(add_el_badr, migrations.RunPython.noop)]
