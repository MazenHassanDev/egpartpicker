from django.db import migrations


def add_sockets(apps, schema_editor):
    Socket = apps.get_model("catalog", "Socket")
    for name in ("AM4", "AM5"):
        Socket.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_products")]

    operations = [migrations.RunPython(add_sockets, migrations.RunPython.noop)]
