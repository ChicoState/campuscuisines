from django.db import migrations, models
from django.db.models import deletion


def _flush_deferred_constraints(schema_editor) -> None:
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def move_legacy_menu_items(apps, schema_editor):
    FoodItem = apps.get_model("catalog", "FoodItem")
    MenuItem = apps.get_model("catalog", "MenuItem")
    legacy_items = MenuItem.objects.filter(food_item__isnull=True).order_by("pk")
    missing_names = list(legacy_items.filter(name="").values_list("pk", flat=True))
    if missing_names:
        raise RuntimeError(
            "Cannot migrate MenuItem rows without a FoodItem or legacy name: "
            f"{missing_names}"
        )

    for menu_item in legacy_items:
        food_item = FoodItem.objects.create(
            name=menu_item.name,
            description=menu_item.description,
        )
        menu_item.food_item_id = food_item.pk
        menu_item.save(update_fields=["food_item"])
    _flush_deferred_constraints(schema_editor)


def restore_legacy_menu_item_fields(apps, schema_editor):
    MenuItem = apps.get_model("catalog", "MenuItem")
    for menu_item in MenuItem.objects.select_related("food_item"):
        menu_item.name = menu_item.food_item.name
        menu_item.description = menu_item.food_item.description
        menu_item.save(update_fields=["name", "description"])
    _flush_deferred_constraints(schema_editor)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_replace_weekday_with_available_on"),
    ]

    operations = [
        migrations.RunPython(
            move_legacy_menu_items,
            restore_legacy_menu_item_fields,
        ),
        migrations.AlterField(
            model_name="menuitem",
            name="food_item",
            field=models.ForeignKey(
                on_delete=deletion.PROTECT,
                related_name="menu_items",
                to="catalog.fooditem",
            ),
        ),
        migrations.RemoveField(
            model_name="menuitem",
            name="description",
        ),
        migrations.RemoveField(
            model_name="menuitem",
            name="name",
        ),
    ]
