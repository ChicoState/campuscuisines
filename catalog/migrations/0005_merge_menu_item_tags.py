from django.db import migrations


def _flush_deferred_constraints(schema_editor) -> None:
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def merge_menu_item_tags(apps, schema_editor):
    MenuItem = apps.get_model("catalog", "MenuItem")
    for menu_item in MenuItem.objects.prefetch_related("tags"):
        menu_item.food_item.tags.add(*menu_item.tags.all())
    _flush_deferred_constraints(schema_editor)


def restore_menu_item_tags(apps, schema_editor):
    MenuItem = apps.get_model("catalog", "MenuItem")
    for menu_item in MenuItem.objects.select_related("food_item"):
        menu_item.tags.set(menu_item.food_item.tags.all())
    _flush_deferred_constraints(schema_editor)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_move_legacy_menu_item_fields"),
    ]

    operations = [
        migrations.RunPython(merge_menu_item_tags, restore_menu_item_tags),
        migrations.RemoveField(
            model_name="menuitem",
            name="tags",
        ),
    ]
