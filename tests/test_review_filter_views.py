import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import FoodItem, MenuItem, Station, Tag, TagCategory
from reviews.models import Review

pytestmark = pytest.mark.django_db


def create_review(
    dish_name: str,
    tags: list[Tag],
    menu_item: MenuItem | None = None,
    *,
    link_menu_item: bool = True,
) -> Review:
    if menu_item is None and link_menu_item:
        food_item = FoodItem.objects.create(name=dish_name)
        food_item.tags.set(tags)
        menu_item = MenuItem.objects.create(food_item=food_item)
    return Review.objects.create(
        dish_name=dish_name,
        menu_item=menu_item,
        rating=4,
        text=f"Review of {dish_name}",
    )


def test_reviews_filter_by_selected_food_item_tag(client) -> None:
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")
    create_review("Veggie bowl", [])
    create_review("Chicken bowl", [])
    Review.objects.create(dish_name="Unlinked dish", rating=4, text="Older review")
    FoodItem.objects.get(name="Veggie bowl").tags.add(vegetarian)

    response = client.get("/reviews/", {"review_tag": str(vegetarian.pk)})

    assert response.status_code == 200
    content = response.content.decode()
    assert "Veggie bowl" in content
    assert "Chicken bowl" not in content
    assert "Unlinked dish" not in content
    assert 'class="tag-dropdown review-filter__dropdown"' in content
    assert "Filter reviews by tag" in content
    selected_tag_html = content.split(f'id="review-tag-{vegetarian.pk}"', 1)[1]
    assert f'value="{vegetarian.pk}"' in selected_tag_html[:220]
    assert "checked" in selected_tag_html[:220]


def test_reviews_ignore_unknown_tag_filter(client) -> None:
    create_review("Chicken bowl", [])

    response = client.get("/reviews/", {"review_tag": "not-a-tag"})

    assert response.status_code == 200
    assert "Chicken bowl" in response.content.decode()


def test_reviews_page_groups_reviews_by_station_and_places_other_last(client) -> None:
    wok = Station.objects.create(name="Wok Bar")
    grill = Station.objects.create(name="Grill")
    Station.objects.create(name="Empty Station")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Black bean burger"), station=grill
    )
    wok_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Tofu stir fry"), station=wok
    )
    create_review("Black bean burger", [], menu_item=grill_item)
    create_review("Tofu stir fry", [], menu_item=wok_item)
    create_review("Mystery dessert", [], link_menu_item=False)

    response = client.get(reverse("reviews"))

    assert response.status_code == 200
    content = response.content.decode()
    groups_html = content.split('class="station-review-groups"', 1)[1]
    assert f'<h3 id="station-{grill.pk}"' in groups_html
    assert f'<h3 id="station-{wok.pk}"' in groups_html
    assert '<h3 id="station-other"' in groups_html
    assert "Empty Station" not in groups_html
    assert (
        groups_html.index(f'id="station-{grill.pk}"')
        < groups_html.index(f'id="station-{wok.pk}"')
        < groups_html.index('id="station-other"')
    )
    assert groups_html.index("Black bean burger") < groups_html.index("Tofu stir fry")
    assert groups_html.index("Tofu stir fry") < groups_html.index("Mystery dessert")


def test_reviews_page_filters_reviews_by_selected_station(client) -> None:
    grill = Station.objects.create(name="Grill")
    wok = Station.objects.create(name="Wok Bar")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Black bean burger"), station=grill
    )
    wok_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Tofu stir fry"), station=wok
    )
    create_review("Black bean burger", [], menu_item=grill_item)
    create_review("Tofu stir fry", [], menu_item=wok_item)
    create_review("Mystery dessert", [], link_menu_item=False)

    response = client.get(reverse("reviews"), {"review_station": str(grill.pk)})

    assert response.status_code == 200
    content = response.content.decode()
    feed_html = content.split('id="review-feed-heading"', 1)[1]
    assert "Black bean burger" in feed_html
    assert "Tofu stir fry" not in feed_html
    assert "Mystery dessert" not in feed_html
    assert 'id="station-other"' not in feed_html
    assert "Clear filters" in feed_html
    assert f'<option value="{grill.pk}" selected>' in feed_html


def test_reviews_page_combines_station_and_tag_filters(client) -> None:
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")
    grill = Station.objects.create(name="Grill")
    wok = Station.objects.create(name="Wok Bar")
    grill_veggie = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Veggie burger"), station=grill
    )
    grill_veggie.food_item.tags.add(vegetarian)
    grill_beef = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Beef burger"), station=grill
    )
    wok_veggie = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Veggie stir fry"), station=wok
    )
    wok_veggie.food_item.tags.add(vegetarian)
    create_review("Veggie burger", [], menu_item=grill_veggie)
    create_review("Beef burger", [], menu_item=grill_beef)
    create_review("Veggie stir fry", [], menu_item=wok_veggie)

    response = client.get(
        reverse("reviews"),
        {"review_station": str(grill.pk), "review_tag": str(vegetarian.pk)},
    )

    assert response.status_code == 200
    content = response.content.decode()
    feed_html = content.split('id="review-feed-heading"', 1)[1]
    assert "Veggie burger" in feed_html
    assert "Beef burger" not in feed_html
    assert "Veggie stir fry" not in feed_html


def test_reviews_page_shows_filtered_empty_state_when_no_reviews_match(client) -> None:
    grill = Station.objects.create(name="Grill")
    wok = Station.objects.create(name="Wok Bar")
    wok_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Tofu stir fry"), station=wok
    )
    create_review("Tofu stir fry", [], menu_item=wok_item)

    response = client.get(reverse("reviews"), {"review_station": str(grill.pk)})

    assert response.status_code == 200
    content = response.content.decode()
    assert "No reviews match the selected filters." in content
    assert "Clear filters" in content


def test_reviews_page_ignores_unknown_station_filter(client) -> None:
    grill = Station.objects.create(name="Grill")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Black bean burger"), station=grill
    )
    create_review("Black bean burger", [], menu_item=grill_item)

    response = client.get(reverse("reviews"), {"review_station": "not-a-station"})

    assert response.status_code == 200
    assert "Black bean burger" in response.content.decode()


def test_invalid_review_submission_still_renders_station_grouped_reviews(
    client,
) -> None:
    client.force_login(
        User.objects.create_user(
            username="station-student",
            email="station-student@csuchico.edu",
            password="unused",
        )
    )
    grill = Station.objects.create(name="Grill")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Black bean burger"), station=grill
    )
    create_review("Black bean burger", [], menu_item=grill_item)

    response = client.post(
        reverse("reviews"),
        {"rating": 0},
    )

    assert response.status_code == 200
    content = response.content.decode()
    assert f'<h3 id="station-{grill.pk}"' in content
    assert "Black bean burger" in content
