import pytest
from django.utils import timezone

from catalog.models import FoodItem, MenuItem, Station
from reviews.filters import (
    UNASSIGNED_STATION_LABEL,
    filter_reviews_by_stations,
    filter_reviews_by_tags,
    group_reviews_by_station,
)
from reviews.models import Review, Tag, TagCategory

pytestmark = pytest.mark.django_db


def make_review(
    dish_name: str,
    tags: list[Tag],
    menu_item: MenuItem | None = None,
    station: Station | None = None,
) -> Review:
    review = Review.objects.create(
        station=station,
        menu_item=menu_item,
        dish_name=dish_name,
        reviewer_name="Avery",
        rating=4,
        text=f"Review of {dish_name}",
        created_at=timezone.now(),
    )
    review.tags.set(tags)
    return review


def test_review_filter_matches_any_selected_tag_within_one_category() -> None:
    dietary = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=dietary, name="Vegetarian")
    vegan = Tag.objects.create(category=dietary, name="Vegan")
    spicy = TagCategory.objects.create(name="Flavor")
    hot = Tag.objects.create(category=spicy, name="Spicy")

    vegetarian_review = make_review("Veggie bowl", [vegetarian])
    vegan_review = make_review("Tofu noodles", [vegan])
    make_review("Chicken curry", [hot])

    filtered = filter_reviews_by_tags(
        Review.objects.all(), [str(vegetarian.pk), str(vegan.pk)]
    )

    assert list(filtered) == [vegan_review, vegetarian_review]


def test_review_filter_requires_a_match_in_each_selected_category() -> None:
    dietary = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=dietary, name="Vegetarian")
    flavor = TagCategory.objects.create(name="Flavor")
    spicy = Tag.objects.create(category=flavor, name="Spicy")

    matching_review = make_review("Spicy veggie bowl", [vegetarian, spicy])
    make_review("Veggie bowl", [vegetarian])
    make_review("Spicy chicken", [spicy])

    filtered = filter_reviews_by_tags(
        Review.objects.all(), [str(vegetarian.pk), str(spicy.pk)]
    )

    assert list(filtered) == [matching_review]


def test_review_filter_ignores_unknown_or_malformed_tag_ids() -> None:
    dietary = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=dietary, name="Vegetarian")
    matching_review = make_review("Veggie bowl", [vegetarian])
    other_review = make_review("Chicken bowl", [])

    filtered = filter_reviews_by_tags(
        Review.objects.all(), [str(vegetarian.pk), "not-an-id", "999999"]
    )

    assert list(filtered) == [matching_review]
    assert other_review not in filtered


def test_review_filter_without_selections_keeps_all_reviews() -> None:
    dietary = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=dietary, name="Vegetarian")
    oldest_review = make_review("Chicken bowl", [])
    newest_review = make_review("Veggie bowl", [vegetarian])

    filtered = filter_reviews_by_tags(Review.objects.all(), [])

    assert list(filtered) == [newest_review, oldest_review]


def test_review_station_filter_matches_selected_station() -> None:
    grill = Station.objects.create(name="Main Grill")
    deli = Station.objects.create(name="Deli Counter")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Cheeseburger"), station=grill
    )
    deli_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Turkey wrap"), station=deli
    )
    grill_review = make_review("Cheeseburger", [], menu_item=grill_item)
    make_review("Turkey wrap", [], menu_item=deli_item)
    make_review("Chef special", [])

    filtered = filter_reviews_by_stations(Review.objects.all(), [str(grill.pk)])

    assert list(filtered) == [grill_review]


def test_review_station_filter_matches_any_of_multiple_selected_stations() -> None:
    grill = Station.objects.create(name="Main Grill")
    deli = Station.objects.create(name="Deli Counter")
    bakery = Station.objects.create(name="Bakery")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Cheeseburger"), station=grill
    )
    deli_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Turkey wrap"), station=deli
    )
    bakery_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Croissant"), station=bakery
    )
    grill_review = make_review("Cheeseburger", [], menu_item=grill_item)
    deli_review = make_review("Turkey wrap", [], menu_item=deli_item)
    make_review("Croissant", [], menu_item=bakery_item)

    filtered = filter_reviews_by_stations(
        Review.objects.all(), [str(grill.pk), str(deli.pk)]
    )

    assert list(filtered) == [deli_review, grill_review]


def test_review_station_filter_ignores_unknown_or_malformed_station_ids() -> None:
    grill = Station.objects.create(name="Main Grill")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Cheeseburger"), station=grill
    )
    grill_review = make_review("Cheeseburger", [], menu_item=grill_item)
    other_review = make_review("Chef special", [])

    filtered = filter_reviews_by_stations(
        Review.objects.all(), [str(grill.pk), "not-an-id", "0", "-3", "999999"]
    )

    assert list(filtered) == [grill_review]
    assert other_review not in filtered


def test_review_station_filter_without_selections_keeps_all_reviews() -> None:
    grill = Station.objects.create(name="Main Grill")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Cheeseburger"), station=grill
    )
    oldest = make_review("Chef special", [])
    newest = make_review("Cheeseburger", [], menu_item=grill_item)

    filtered = filter_reviews_by_stations(Review.objects.all(), ["", "invalid"])

    assert list(filtered) == [newest, oldest]


def test_group_reviews_by_station_orders_alphabetically_with_other_last() -> None:
    zebra = Station.objects.create(name="Zebra Bowl")
    alpha = Station.objects.create(name="Alpha Grill")
    Station.objects.create(name="Empty Station")

    alpha_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Burger"), station=alpha
    )
    zebra_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Noodle bowl"), station=zebra
    )
    unassigned_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Daily soup"), station=None
    )

    alpha_older = make_review("Burger", [], menu_item=alpha_item)
    alpha_newer = make_review("Burger", [], menu_item=alpha_item)
    zebra_review = make_review("Noodle bowl", [], menu_item=zebra_item)
    unassigned_menu_review = make_review("Daily soup", [], menu_item=unassigned_item)
    unmatched_review = make_review("Pop-up taco", [])

    groups = group_reviews_by_station(
        list(Review.objects.select_related("menu_item__station"))
    )

    assert [group["name"] for group in groups] == [
        "Alpha Grill",
        "Zebra Bowl",
        UNASSIGNED_STATION_LABEL,
    ]
    assert groups[0]["slug_id"] == f"station-{alpha.pk}"
    assert groups[0]["reviews"] == [alpha_newer, alpha_older]
    assert groups[1]["reviews"] == [zebra_review]
    assert groups[2]["station"] is None
    assert groups[2]["slug_id"] == "station-other"
    assert groups[2]["reviews"] == [unmatched_review, unassigned_menu_review]


def test_group_reviews_by_station_omits_other_when_all_reviews_have_stations() -> None:
    grill = Station.objects.create(name="Main Grill")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Cheeseburger"), station=grill
    )
    grill_review = make_review("Cheeseburger", [], menu_item=grill_item)

    groups = group_reviews_by_station([grill_review])

    assert len(groups) == 1
    assert groups[0]["name"] == "Main Grill"


def test_group_reviews_by_station_returns_empty_list_for_no_reviews() -> None:
    assert group_reviews_by_station([]) == []


def test_review_station_filter_prefers_direct_station_over_menu_item_station() -> None:
    grill = Station.objects.create(name="Main Grill")
    deli = Station.objects.create(name="Deli Counter")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="House wrap"), station=grill
    )
    override_review = make_review("House wrap", [], menu_item=grill_item, station=deli)
    direct_only_review = make_review("Special sandwich", [], station=deli)

    deli_filtered = filter_reviews_by_stations(Review.objects.all(), [str(deli.pk)])
    grill_filtered = filter_reviews_by_stations(Review.objects.all(), [str(grill.pk)])

    assert list(deli_filtered) == [direct_only_review, override_review]
    assert list(grill_filtered) == []


def test_group_reviews_by_station_prefers_direct_station_over_menu_item_station() -> (
    None
):
    grill = Station.objects.create(name="Grill")
    deli = Station.objects.create(name="Deli")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="House wrap"), station=grill
    )
    override_review = make_review("House wrap", [], menu_item=grill_item, station=deli)

    groups = group_reviews_by_station(
        list(Review.objects.select_related("station", "menu_item__station"))
    )

    assert len(groups) == 1
    assert groups[0]["name"] == "Deli"
    assert groups[0]["reviews"] == [override_review]
