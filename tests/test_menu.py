from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import FoodItem, MenuItem, Station
from reviews.models import Review

pytestmark = pytest.mark.django_db

CAMPUS = ZoneInfo("America/Los_Angeles")
FRIDAY = date(2026, 12, 11)
MEALS = ("breakfast", "lunch", "dinner")


def get_menu(client, monkeypatch, day, at):
    moment = datetime.combine(day, at, tzinfo=CAMPUS).astimezone(UTC)
    monkeypatch.setattr(timezone, "now", lambda: moment)
    response = client.get(reverse("menu"))
    assert response.status_code == 200
    return response.content.decode()


def meal_section(html, meal):
    return html.split(f'id="{meal}"', 1)[1].split("</section>", 1)[0]


@pytest.mark.parametrize(
    ("day", "opens", "closes", "opening_label", "closing_label"),
    [
        (date(2026, 11, 29), time(10), time(22), "10:00 AM", "10:00 PM"),
        (date(2026, 12, 7), time(7, 30), time(22), "7:30 AM", "10:00 PM"),
        (date(2026, 12, 10), time(7, 30), time(22), "7:30 AM", "10:00 PM"),
        (FRIDAY, time(7, 30), time(21), "7:30 AM", "9:00 PM"),
        (date(2026, 12, 12), time(10), time(21), "10:00 AM", "9:00 PM"),
        (date(2026, 12, 13), time(10), time(22), "10:00 AM", "10:00 PM"),
    ],
)
def test_meal_hours_and_badge_at_exact_boundaries(
    client, monkeypatch, day, opens, closes, opening_label, closing_label
) -> None:
    boundaries = (
        ((datetime.combine(day, opens) - timedelta(minutes=1)).time(), None),
        (opens, "breakfast"),
        (time(10, 59), "breakfast"),
        (time(11), "lunch"),
        (time(15, 59), "lunch"),
        (time(16), "dinner"),
        (time(closes.hour - 1, 59), "dinner"),
        (closes, None),
    )
    for at, current_meal in boundaries:
        html = get_menu(client, monkeypatch, day, at)
        assert f"{opening_label}–11:00 AM" in meal_section(html, "breakfast")
        assert "11:00 AM–4:00 PM" in meal_section(html, "lunch")
        assert f"4:00 PM–{closing_label}" in meal_section(html, "dinner")
        assert [
            meal for meal in MEALS if "Available now" in meal_section(html, meal)
        ] == ([current_meal] if current_meal else [])


def test_anonymous_menu_clips_groups_and_orders_today_servings(client, monkeypatch):
    station = Station.objects.create(name="Grill")

    def schedule(name, start, end, *, day=FRIDAY, **fields):
        return MenuItem.objects.create(
            food_item=FoodItem.objects.create(
                name=name, description="Seasonal special"
            ),
            available_on=day,
            available_from=time(start) if isinstance(start, int) else start,
            available_until=time(end) if isinstance(end, int) else end,
            **fields,
        )

    schedule("First clipped dish", 7, 11)
    schedule("Second clipped dish", 6, 9)
    schedule("Later breakfast dish", 8, 10)
    combined = schedule("Afternoon stew", 15, 22, station=station)
    schedule("Follows stew", 16, 20)
    schedule("Ends at opening", 5, time(7, 30))
    schedule("Starts at closing", 21, 23)
    schedule("Inactive draft", 12, 13, is_active=False)
    schedule("Other date", 12, 13, day=FRIDAY + timedelta(days=1))

    for at in (time(7), time(12), time(22)):
        html = get_menu(client, monkeypatch, FRIDAY, at)
        breakfast = meal_section(html, "breakfast")
        assert (
            breakfast.index("First clipped dish")
            < breakfast.index("Second clipped dish")
            < breakfast.index("Later breakfast dish")
        )
        assert "7:30 AM–11:00 AM" in breakfast
        assert "7:30 AM–9:00 AM" in breakfast
        assert "First clipped dish" not in meal_section(html, "lunch")
        for meal in ("lunch", "dinner"):
            section = meal_section(html, meal)
            assert "Afternoon stew" in section
            assert "Grill" in section
            assert "3:00 PM–9:00 PM" in section
            assert "Seasonal special" in section
        assert "Follows stew" not in meal_section(html, "lunch")
        dinner = meal_section(html, "dinner")
        assert dinner.index("Afternoon stew") < dinner.index("Follows stew")
        assert all(
            name not in html
            for name in (
                "Ends at opening",
                "Starts at closing",
                "Inactive draft",
                "Other date",
            )
        )

    combined.refresh_from_db()
    assert combined.available_until == time(22)


@override_settings(TIME_ZONE="UTC")
def test_menu_uses_campus_date_even_when_django_uses_utc(client, monkeypatch):
    MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Friday tacos"),
        available_on=FRIDAY,
        available_from=time(19),
        available_until=time(21),
    )
    html = get_menu(client, monkeypatch, FRIDAY, time(20))
    assert "Friday tacos" in meal_section(html, "dinner")
    assert "Available now" in meal_section(html, "dinner")
    assert "No items scheduled" in meal_section(html, "lunch")


@pytest.mark.parametrize("day", range(21, 29))
def test_menu_honors_november_closure_even_without_servings(client, monkeypatch, day):
    closure_date = date(2026, 11, day)
    html = get_menu(client, monkeypatch, closure_date, time(12))
    assert "Éstom Jámani is closed today." in html
    assert "Available now" not in html

    if day == 27:
        MenuItem.objects.create(
            food_item=FoodItem.objects.create(name="Scheduled closure special"),
            available_on=closure_date,
            available_from=time(11),
            available_until=time(14),
        )
        html = get_menu(client, monkeypatch, closure_date, time(12))
        assert "Scheduled closure special" not in html
        assert "Available now" not in html


def test_menu_clips_lunch_and_omits_dinner_on_early_closing_date(client, monkeypatch):
    early_close = date(2026, 11, 20)
    MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Afternoon stew"),
        available_on=early_close,
        available_from=time(14),
        available_until=time(18),
    )
    html = get_menu(client, monkeypatch, early_close, time(14, 59))
    lunch = meal_section(html, "lunch")
    assert "11:00 AM–3:00 PM" in lunch
    assert "2:00 PM–3:00 PM" in lunch
    assert "Available now" in lunch
    assert 'id="dinner"' not in html
    assert "Available now" not in get_menu(client, monkeypatch, early_close, time(15))


def test_ratings_follow_food_item_links_across_dates_and_stations(client, monkeypatch):
    grill = Station.objects.create(name="Grill")
    deli = Station.objects.create(name="Deli")
    soup = FoodItem.objects.create(name="Tomato soup")
    separate_soup = FoodItem.objects.create(name="Tomato soup")
    bread = FoodItem.objects.create(name="Bread")
    combined = MenuItem.objects.create(
        food_item=soup,
        station=grill,
        available_on=FRIDAY,
        available_from=time(15),
        available_until=time(22),
    )
    MenuItem.objects.create(
        food_item=soup,
        station=deli,
        available_on=FRIDAY,
        available_from=time(17),
        available_until=time(20),
    )
    past_serving = MenuItem.objects.create(
        food_item=soup,
        station=deli,
        available_on=FRIDAY - timedelta(days=1),
        available_from=time(12),
        available_until=time(14),
        is_active=False,
    )
    different_dish = MenuItem.objects.create(
        food_item=separate_soup,
        available_on=FRIDAY,
        available_from=time(8),
        available_until=time(10),
    )
    MenuItem.objects.create(
        food_item=bread,
        available_on=FRIDAY,
        available_from=time(8),
        available_until=time(10),
    )
    for serving, rating in (
        (combined, 5),
        (past_serving, 4),
        (past_serving, 4),
        (None, 1),
    ):
        Review.objects.create(
            dish_name="Tomato soup",
            reviewer_name="Student",
            text="Review",
            menu_item=serving,
            rating=rating,
        )

    client.force_login(
        User.objects.create_user(username="student", email="student@csuchico.edu")
    )
    response = client.post(
        reverse("reviews"),
        {
            "menu_item": different_dish.pk,
            "dish_name": "Tomato soup",
            "reviewer_name": "Student",
            "text": "Review for the breakfast soup",
            "rating": 1,
        },
    )
    assert response.status_code == 302
    assert Review.objects.get(text="Review for the breakfast soup").menu_item == (
        different_dish
    )

    html = get_menu(client, monkeypatch, FRIDAY, time(12))
    breakfast, lunch, dinner = (meal_section(html, meal) for meal in MEALS)
    assert "1.0/5 (1)" in breakfast
    assert "1.0 out of 5 stars from 1 review<" in breakfast
    assert "No reviews yet" in breakfast
    assert lunch.count("4.3/5 (3)") == 1
    assert dinner.count("Tomato soup") == 2
    assert dinner.count("4.3/5 (3)") == 2
    assert "4.3 out of 5 stars from 3 reviews" in dinner
