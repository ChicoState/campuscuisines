import importlib
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import User
from catalog.filters import filter_tagged_queryset
from catalog.models import FoodItem, MenuItem, Station, Tag, TagCategory

pytestmark = pytest.mark.django_db


def create_menu_item(name: str, tags: list[Tag]) -> MenuItem:
    food_item = FoodItem.objects.create(name=name)
    food_item.tags.set(tags)
    item = MenuItem.objects.create(food_item=food_item)
    return item


def test_menu_items_use_food_item_tags() -> None:
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")

    create_menu_item("Veggie bowl", [vegetarian])

    assert list(FoodItem.objects.get(name="Veggie bowl").tags.all()) == [vegetarian]


def test_shared_tag_filter_supports_food_item_queries() -> None:
    dietary = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=dietary, name="Vegetarian")
    vegan = Tag.objects.create(category=dietary, name="Vegan")
    flavor = TagCategory.objects.create(name="Flavor")
    spicy = Tag.objects.create(category=flavor, name="Spicy")

    matching_item = create_menu_item("Spicy veggie bowl", [vegetarian, spicy])
    create_menu_item("Vegan noodles", [vegan])

    filtered = filter_tagged_queryset(
        FoodItem.objects.all(), {vegetarian.pk, vegan.pk, spicy.pk}
    )

    assert list(filtered) == [matching_item.food_item]


def test_food_item_records_submitter_and_shared_tags() -> None:
    user = User.objects.create_user(
        username="food-contributor", email="food-contributor@csuchico.edu"
    )
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")

    food_item = FoodItem.objects.create(
        name="Vegetable ramen",
        description="Miso broth and seasonal vegetables.",
        submitted_by=user,
    )
    food_item.tags.add(vegetarian)

    assert food_item.submitted_by == user
    assert list(food_item.tags.all()) == [vegetarian]


def test_menu_item_can_be_assigned_to_a_station() -> None:
    station = Station.objects.create(name="Main Grill")
    food_item = FoodItem.objects.create(name="Lunch bowl")

    menu_item = MenuItem.objects.create(food_item=food_item, station=station)

    assert menu_item.station == station


def test_menu_item_links_food_item_and_matches_current_date_and_time() -> None:
    food_item = FoodItem.objects.create(name="Lunch bowl")
    now = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
    menu_item = MenuItem.objects.create(
        food_item=food_item,
        available_on=now.date(),
        available_from=(now - timedelta(minutes=30)).time(),
        available_until=(now + timedelta(minutes=30)).time(),
    )

    assert list(MenuItem.objects.available_at(now)) == [menu_item]


def test_menu_item_rejects_an_end_time_before_its_start_time() -> None:
    menu_item = MenuItem(
        food_item=FoodItem(name="Breakfast burrito"),
        available_on=timezone.localdate(),
        available_from="12:00",
        available_until="11:00",
    )

    with pytest.raises(ValidationError):
        menu_item.full_clean()


def test_menu_item_rejects_a_partial_dated_schedule() -> None:
    menu_item = MenuItem(
        food_item=FoodItem(name="Lunch special"),
        available_from="12:00",
        available_until="13:00",
    )

    with pytest.raises(ValidationError, match="Date and both availability times"):
        menu_item.full_clean()


def test_menu_item_available_query_excludes_inactive_and_wrong_time() -> None:
    now = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
    food_item = FoodItem.objects.create(name="Dinner special")
    active = MenuItem.objects.create(
        food_item=food_item,
        available_on=now.date(),
        available_from=(now - timedelta(minutes=5)).time(),
        available_until=(now + timedelta(minutes=5)).time(),
    )
    MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Inactive special"),
        available_on=now.date(),
        available_from=(now - timedelta(minutes=5)).time(),
        available_until=(now + timedelta(minutes=5)).time(),
        is_active=False,
    )

    MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Yesterday's special"),
        available_on=now.date() - timedelta(days=1),
        available_from=(now - timedelta(minutes=5)).time(),
        available_until=(now + timedelta(minutes=5)).time(),
    )

    assert list(MenuItem.objects.available_at(now)) == [active]


@pytest.mark.parametrize(
    "module_path",
    [
        "catalog.migrations.0004_move_legacy_menu_item_fields",
        "catalog.migrations.0005_merge_menu_item_tags",
        "reviews.migrations.0007_report_details",
    ],
)
def test_migration_flushes_deferred_constraints_only_on_postgresql(
    module_path: str,
) -> None:
    migration_module = importlib.import_module(module_path)

    pg_editor = SimpleNamespace(
        connection=SimpleNamespace(vendor="postgresql"),
        execute=Mock(),
    )
    migration_module._flush_deferred_constraints(pg_editor)
    pg_editor.execute.assert_called_once_with("SET CONSTRAINTS ALL IMMEDIATE")

    sqlite_editor = SimpleNamespace(
        connection=SimpleNamespace(vendor="sqlite"),
        execute=Mock(),
    )
    migration_module._flush_deferred_constraints(sqlite_editor)
    sqlite_editor.execute.assert_not_called()
