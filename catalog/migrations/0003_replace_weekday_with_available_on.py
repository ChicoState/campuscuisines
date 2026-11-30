from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0002_alter_menuitem_options_menuitem_available_from_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="menuitem",
            name="available_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RemoveField(
            model_name="menuitem",
            name="weekday",
        ),
        migrations.AlterModelOptions(
            name="menuitem",
            options={"ordering": ["available_on", "available_from", "id"]},
        ),
    ]
