from datetime import datetime, time, timedelta
from pathlib import Path
from typing import cast

import pytest
from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import FoodItem, MenuItem, Station
from core.models import ImageAsset
from core.services.menu import CAMPUS_TIMEZONE
from reviews.models import Review, ReviewImage


def eligible_user() -> User:
    return User.objects.create_user(
        username="student", email="student@csuchico.edu", password="unused"
    )


@pytest.mark.django_db
def test_reviews_page_shows_an_empty_review_feed(client) -> None:
    response = client.get(reverse("reviews"))

    assert response.status_code == 200
    assert "No reviews yet" in response.content.decode()


@pytest.mark.django_db
def test_reviews_page_renders_five_rating_stars(client) -> None:
    response = client.get(reverse("reviews"))
    content = response.content.decode()
    assert content.count('class="rating-picker__star" data-rating-star=') == 5


@pytest.mark.django_db
def test_signed_in_homepage_does_not_render_review_tools(client) -> None:
    client.force_login(eligible_user())
    response = client.get(reverse("home"))

    content = response.content.decode()
    assert "Review tools" not in content
    assert 'class="rating-picker__star"' not in content
    assert 'class="tag-dropdown"' not in content


@pytest.mark.django_db
@pytest.mark.parametrize("route", ["home", "reviews"])
def test_valid_review_submission_creates_a_review_and_redirects(
    client, todays_menu_item, route: str
) -> None:
    reviewer = eligible_user()
    other_user = User.objects.create_user(
        username="another-student", email="another-student@csuchico.edu"
    )
    client.force_login(reviewer)
    response = client.post(
        reverse(route),
        {
            "menu_item": todays_menu_item.pk,
            "dish_name": "Tampered name",
            "reviewer": other_user.pk,
            "rating": 4,
            "text": "Warm, savory, and excellent.",
        },
    )

    assert response.status_code == 302
    review = Review.objects.get()
    assert review.menu_item == todays_menu_item
    assert review.dish_name == "Mushroom ramen"
    assert review.reviewer == reviewer
    review.full_clean()


@pytest.mark.django_db
def test_reviews_show_the_current_username_and_survive_account_deletion(client) -> None:
    reviewer = eligible_user()
    review = Review.objects.create(
        dish_name="Mushroom ramen",
        reviewer=reviewer,
        rating=4,
        text="Warm, savory, and excellent.",
    )
    User.objects.filter(pk=reviewer.pk).update(username="renamed-student")

    for route in ("home", "reviews"):
        assert (
            "Reviewed by renamed-student" in client.get(reverse(route)).content.decode()
        )

    reviewer.delete()
    review.refresh_from_db()
    assert review.reviewer is None
    content = client.get(reverse("reviews")).content.decode()
    assert "Mushroom ramen" in content
    assert "Reviewed by" not in content


@pytest.mark.django_db
def test_review_submission_renders_only_the_selected_star_count(
    client, todays_menu_item
) -> None:
    client.force_login(eligible_user())
    response = client.post(
        reverse("home"),
        {
            "menu_item": todays_menu_item.pk,
            "rating": 4,
            "text": "Warm, savory, and excellent.",
        },
        follow=True,
    )

    assert response.status_code == 200
    review_rating = (
        response.content.decode()
        .split('class="review__rating"', 1)[1]
        .split("</p>", 1)[0]
    )
    assert "4 out of 5 stars" in review_rating
    assert "Good" not in review_rating


@pytest.mark.django_db
def test_review_submission_requires_a_csrf_token(todays_menu_item) -> None:
    csrf_client = Client(enforce_csrf_checks=True)

    response = csrf_client.post(
        reverse("home"),
        {
            "menu_item": todays_menu_item.pk,
            "rating": 3,
            "text": "Warm, savory, and excellent.",
        },
    )

    assert response.status_code == 403  # type: ignore[reportAttributeAccessIssue]
    assert Review.objects.count() == 0  # type: ignore[reportAttributeAccessIssue]


@pytest.mark.django_db
def test_invalid_review_submission_keeps_values_and_shows_errors(
    client, todays_menu_item
) -> None:
    client.force_login(eligible_user())
    response = client.post(
        reverse("home"),
        {"menu_item": todays_menu_item.pk, "rating": 0},
    )

    content = response.content.decode()
    assert response.status_code == 200
    assert f'<option value="{todays_menu_item.pk}" selected>' in content
    assert "Ensure this value is greater than or equal to 1" in content
    assert "This field is required" in content
    assert Review.objects.count() == 0  # type: ignore[reportAttributeAccessIssue]


@pytest.mark.django_db
def test_anonymous_homepage_is_public_but_review_submission_is_authenticated(
    client, todays_menu_item
) -> None:
    get_response = client.get(reverse("home"))
    post_response = client.post(
        reverse("home"),
        {
            "menu_item": todays_menu_item.pk,
            "rating": 4,
            "text": "Warm, savory, and excellent.",
        },
    )

    assert get_response.status_code == 200
    assert "data-account-login-trigger>Sign in</a>" in get_response.content.decode()
    assert post_response.status_code == 302
    assert post_response.url == "/accounts/login/?next=/"
    assert not Review.objects.exists()  # type: ignore[reportAttributeAccessIssue]


@pytest.mark.django_db
def test_ineligible_signed_in_user_cannot_submit_a_review(
    client, todays_menu_item
) -> None:
    outsider = User.objects.create_user(
        username="outsider", email="outsider@gmail.com", password="unused"
    )
    client.force_login(outsider)

    response = client.post(
        reverse("home"),
        {
            "menu_item": todays_menu_item.pk,
            "rating": 4,
            "text": "Warm, savory, and excellent.",
        },
    )

    assert response.status_code == 302
    assert response.url == "/accounts/login/?next=/"
    assert not Review.objects.exists()  # type: ignore[reportAttributeAccessIssue]


@pytest.mark.django_db
def test_homepage_lists_newest_review_first_and_escapes_review_text(client) -> None:
    older = Review.objects.create(  # type: ignore[reportAttributeAccessIssue]
        dish_name="Older dish",
        rating=3,
        text="Perfectly fine.",
    )
    newer = Review.objects.create(  # type: ignore[reportAttributeAccessIssue]
        dish_name="Newer dish",
        rating=5,
        text="<script>alert('not executable')</script>",
    )
    Review.objects.filter(pk=older.pk).update(  # type: ignore[reportAttributeAccessIssue]
        created_at=timezone.now() - timedelta(days=1)
    )

    response = client.get(reverse("reviews"))

    content = response.content.decode()
    assert content.index("Newer dish") < content.index("Older dish")
    assert "&lt;script&gt;alert(&#x27;not executable&#x27;)&lt;/script&gt;" in content
    review_rating = content.split('class="review__rating"', 1)[1].split("</p>", 1)[0]
    assert "5 out of 5 stars" in review_rating
    assert "Amazing" not in review_rating
    assert newer.created_at.strftime("%Y") in content


@pytest.mark.django_db
def test_homepage_has_dining_shortcuts_and_account_navigation(client) -> None:
    response = client.get(reverse("home"))

    assert response.status_code == 200
    html = response.content.decode()
    assert '<a class="brand" href="/">Campus Cuisines</a>' in html
    primary = html.split('<nav aria-label="Primary navigation">', 1)[1].split(
        "</nav>", 1
    )[0]
    assert 'aria-current="page">Home</a>' in primary
    assert f'<a href="{reverse("about")}">About Us</a>' in primary
    shortcuts = html.split('aria-label="Campus dining">', 1)[1].split("</nav>", 1)[0]
    assert f'<a href="{reverse("menu")}">View menu</a>' in shortcuts
    assert f'<a href="{reverse("reviews")}">Read reviews</a>' in shortcuts
    assert "data-account-login-trigger>Sign in</a>" in html

    client.force_login(eligible_user())
    signed_in_html = client.get(reverse("home")).content.decode()
    assert f'<a href="{reverse("account")}">Account</a>' in signed_in_html


@pytest.mark.django_db
def test_homepage_shows_campus_hours_and_two_current_menu_servings(
    client, monkeypatch
) -> None:
    noon = datetime(2026, 11, 20, 12, tzinfo=CAMPUS_TIMEZONE)
    monkeypatch.setattr(timezone, "now", lambda: noon)
    grill = Station.objects.create(name="Grill")
    for name, starts, is_active in (
        ("Grilled tofu", time(11), True),
        ("Tomato soup", time(11, 30), True),
        ("Third lunch dish", time(12), True),
        ("Inactive dish", time(11), False),
    ):
        MenuItem.objects.create(
            food_item=FoodItem.objects.create(name=name),
            station=grill,
            available_on=noon.date(),
            available_from=starts,
            available_until=time(16),
            is_active=is_active,
        )
    html = client.get(reverse("home")).content.decode()
    assert '<time datetime="2026-11-20">November 20</time> · Lunch' in html
    assert "11:00 AM–3:00 PM" in html
    assert "<dt>Dinner</dt>" not in html
    assert "Grilled tofu" in html
    assert "Tomato soup" in html
    assert "Third lunch dish" not in html
    assert "Inactive dish" not in html

    monkeypatch.setattr(timezone, "now", lambda: noon + timedelta(days=1))
    closed = client.get(reverse("home")).content.decode()
    assert "Éstom Jámani is closed today." in closed
    assert "Grilled tofu" not in closed


@pytest.mark.django_db
def test_homepage_previews_three_recent_reviews_and_only_published_images(client):
    reviews = [
        Review.objects.create(dish_name=f"Dish {number}", text="Good meal", rating=4)
        for number in range(4)
    ]
    for number, alt, published in (
        (3, "Published dish photo", True),
        (2, "Unpublished dish photo", False),
    ):
        image = ImageAsset.objects.create(
            file=f"images/dish-{number}.png",
            alt_text=alt,
            published_at=timezone.now() if published else None,
        )
        ReviewImage.objects.create(review=reviews[number], image=image)

    html = client.get(reverse("home")).content.decode()
    assert html.index("Dish 3") < html.index("Dish 2") < html.index("Dish 1")
    assert "Dish 0" not in html
    assert 'alt="Published dish photo"' in html
    assert "X-Amz-Signature=" in html
    assert "Unpublished dish photo" not in html


@pytest.mark.django_db
def test_homepage_renders_admin_announcement_dialog(client) -> None:
    response = client.get(reverse("home"))

    content = response.content.decode()
    assert response.status_code == 200
    assert "data-announcement-open" in content
    assert "<dialog" in content
    assert 'class="announcement-dialog"' in content
    assert content.count("data-announcement-item") == 2
    assert "Test announcement" in content
    assert "Posted by Admin" in content
    assert "core/announcements.js" in content


def test_homepage_stylesheet_is_discoverable() -> None:
    assert finders.find("core/site.css")


def test_rating_picker_uses_visible_star_glyphs_with_a_contrasting_color() -> None:
    stylesheet_path = cast(str | None, finders.find("core/site.css"))

    assert stylesheet_path is not None
    stylesheet = Path(stylesheet_path).read_text()
    assert "color: var(--color-muted)" in stylesheet
    assert "clip-path" not in stylesheet


def test_review_section_headings_stack_their_label_title_and_action() -> None:
    stylesheet_path = cast(str | None, finders.find("core/site.css"))

    assert stylesheet_path is not None
    stylesheet = Path(stylesheet_path).read_text()
    heading_rules = stylesheet.split(".reviews-section__heading {", 1)[1].split("}", 1)[
        0
    ]

    assert "display: grid" in heading_rules
    assert "justify-items: start" in heading_rules
    assert "gap: var(--space-2)" in heading_rules

    assert ".reviews-section__action" in stylesheet
    action_rules = stylesheet.split(".reviews-section__action {", 1)[1].split("}", 1)[0]
    assert "position: fixed" in action_rules
    assert "bottom: var(--space-4)" in action_rules
    assert "right: var(--space-4)" in action_rules
