import pytest

from catalog.models import FoodItem, MenuItem, Tag, TagCategory
from reviews.models import Review

pytestmark = pytest.mark.django_db


def create_review(dish_name: str, tags: list[Tag]) -> Review:
    food_item = FoodItem.objects.create(name=dish_name)
    food_item.tags.set(tags)
    return Review.objects.create(
        dish_name=dish_name,
        menu_item=MenuItem.objects.create(food_item=food_item),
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
