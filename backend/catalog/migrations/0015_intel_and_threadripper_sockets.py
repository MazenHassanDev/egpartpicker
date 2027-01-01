from django.db import migrations


def add_sockets(apps, schema_editor):
    Socket = apps.get_model("catalog", "Socket")
    for name in ("LGA1200", "LGA1700", "LGA1851", "sTR5", "sWRX8"):
        Socket.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0014_automatic_matches")]

    operations = [migrations.RunPython(add_sockets, migrations.RunPython.noop)]
