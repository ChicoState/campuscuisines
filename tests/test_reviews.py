from datetime import time, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from django.utils.formats import date_format

from catalog.models import MenuItem, Station, Tag, TagCategory
from reviews.forms import RATING_CHOICES, ReviewForm
from reviews.models import Review

pytestmark = pytest.mark.django_db


def test_review_form_offers_five_whole_star_choices_with_descriptions() -> None:
    assert RATING_CHOICES == [
        (1, "1 out of 5 stars — Bad"),
        (2, "2 out of 5 stars — Mediocre"),
        (3, "3 out of 5 stars — Fine"),
        (4, "4 out of 5 stars — Good"),
        (5, "5 out of 5 stars — Amazing"),
    ]


def test_review_form_links_the_selected_menu_item_for_a_repeated_dish(
    todays_menu_item,
) -> None:
    menu_item = MenuItem.objects.create(
        food_item=todays_menu_item.food_item,
        station=Station.objects.create(name="Main Grill"),
        available_on=todays_menu_item.available_on,
        available_from=time(16),
        available_until=time(22),
    )

    form = ReviewForm(
        data={
            "menu_item": menu_item.pk,
            "rating": 5,
            "text": "Great texture and flavor.",
        }
    )

    assert form.is_valid()
    serving_date = date_format(todays_menu_item.available_on, "M j, Y")
    assert [choice for _, choice in form.fields["menu_item"].choices] == [
        "Choose a dish",
        f"Mushroom ramen — {serving_date}, 11:00 AM–4:00 PM",
        f"Mushroom ramen — {serving_date}, 4:00 PM–10:00 PM · Main Grill",
    ]
    review = form.save()

    assert review.menu_item == menu_item


@pytest.mark.parametrize(
    ("day_offset", "is_active"), [(-1, True), (1, True), (0, False), (None, True)]
)
def test_review_form_excludes_unavailable_menu_items(
    todays_menu_item, day_offset, is_active
) -> None:
    unavailable_item = MenuItem.objects.create(
        food_item=todays_menu_item.food_item,
        available_on=(
            timezone.localdate() + timedelta(days=day_offset)
            if day_offset is not None
            else None
        ),
        available_from=time(11) if day_offset is not None else None,
        available_until=time(16) if day_offset is not None else None,
        is_active=is_active,
    )
    form = ReviewForm(
        data={
            "menu_item": unavailable_item.pk,
            "rating": 5,
            "text": "Great texture and flavor.",
        }
    )

    assert list(form.fields["menu_item"].queryset) == [todays_menu_item]
    assert not form.is_valid()
    assert form.has_error("menu_item", "invalid_choice")


def test_review_form_requires_a_menu_item_even_if_a_dish_name_is_posted() -> None:
    form = ReviewForm(
        data={
            "dish_name": "Temporary chef special",
            "rating": 5,
            "text": "Great texture and flavor.",
        }
    )
    assert not form.is_valid()
    assert form.has_error("menu_item", "required")


def test_review_form_ignores_posted_tags(todays_menu_item) -> None:
    form = ReviewForm(
        data={
            "menu_item": todays_menu_item.pk,
            "rating": 5,
            "text": "Great texture and flavor.",
            "tags": ["999"],
        }
    )

    assert form.is_valid()
    assert "tags" not in form.fields
    form.save()
    assert not todays_menu_item.food_item.tags.exists()


def test_tag_names_are_unique_within_their_category() -> None:
    category = TagCategory.objects.create(  # type: ignore[reportAttributeAccessIssue]
        name="Allergens"
    )
    Tag.objects.create(  # type: ignore[reportAttributeAccessIssue]
        category=category, name="Contains peanuts"
    )

    with pytest.raises(IntegrityError):
        Tag.objects.create(  # type: ignore[reportAttributeAccessIssue]
            category=category, name="Contains peanuts"
        )


@pytest.mark.parametrize("rating", range(1, 6))
def test_review_form_accepts_each_whole_star_rating(
    rating: int, todays_menu_item
) -> None:
    form = ReviewForm(
        data={
            "menu_item": todays_menu_item.pk,
            "rating": rating,
            "text": "T" * 500,
        }
    )

    assert form.is_valid()


@pytest.mark.parametrize("rating", [0, 6])
def test_review_model_rejects_ratings_outside_five_star_range(rating: int) -> None:
    review = Review(
        dish_name="Tacos",
        rating=rating,
        text="Crisp and flavorful.",
    )

    with pytest.raises(ValidationError):
        review.full_clean()


def test_review_rating_label_formats_whole_stars() -> None:
    review = Review(
        dish_name="Tacos",
        rating=3,
        text="Crisp and flavorful.",
    )

    assert review.rating_label == "3 out of 5 stars — Fine"


@pytest.mark.django_db
def test_review_database_constraint_rejects_invalid_rating() -> None:
    with pytest.raises(IntegrityError):
        Review.objects.create(  # type: ignore[reportAttributeAccessIssue]
            dish_name="Tacos",
            rating=0,
            text="Crisp and flavorful.",
        )


def test_review_form_rejects_oversized_content(todays_menu_item) -> None:
    form = ReviewForm(
        data={
            "menu_item": todays_menu_item.pk,
            "rating": 5,
            "text": "T" * 501,
        }
    )

    assert not form.is_valid()
    assert form.has_error("text", "max_length")
