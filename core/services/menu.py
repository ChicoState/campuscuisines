from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count
from django.utils import timezone

from catalog.models import MenuItem
from reviews.models import Review

CAMPUS_TIMEZONE = ZoneInfo("America/Los_Angeles")
LUNCH_START = time(11)
DINNER_START = time(16)
HOURS_OVERRIDES: dict[date, tuple[time, time] | None] = {
    date(2026, 11, 20): (time(7, 30), time(15)),
    **dict.fromkeys((date(2026, 11, day) for day in range(21, 29)), None),
    date(2026, 11, 29): (time(10), time(22)),
}


@dataclass(frozen=True)
class MenuServing:
    item: MenuItem
    starts_at: time
    ends_at: time
    average_rating: float | None
    review_count: int


@dataclass(frozen=True)
class MenuMeal:
    slug: str
    starts_at: time
    ends_at: time
    is_current: bool
    servings: list[MenuServing]


def todays_menu(moment: datetime | None = None) -> list[MenuMeal]:
    now = timezone.localtime(moment or timezone.now(), CAMPUS_TIMEZONE)
    today = now.date()
    current_time = now.time()
    weekday = now.weekday()
    regular_hours = (
        time(10) if weekday >= 5 else time(7, 30),
        time(21) if weekday in (4, 5) else time(22),
    )
    hours = HOURS_OVERRIDES.get(today, regular_hours)
    if hours is None:
        return []
    opens, closes = hours

    items = list(
        MenuItem.objects.filter(
            is_active=True,
            available_on=today,
            available_from__lt=closes,
            available_until__gt=opens,
        ).select_related("food_item", "station")
    )
    review_totals = (
        Review.objects.filter(
            menu_item__food_item_id__in={item.food_item_id for item in items}
        )
        .values("menu_item__food_item_id")
        .annotate(average_rating=Avg("rating"), review_count=Count("pk"))
        .order_by()
    )
    ratings = {
        row["menu_item__food_item_id"]: (row["average_rating"], row["review_count"])
        for row in review_totals
    }
    servings = [
        MenuServing(
            item,
            max(item.available_from, opens),
            min(item.available_until, closes),
            *ratings.get(item.food_item_id, (None, 0)),
        )
        for item in items
    ]
    servings.sort(key=lambda serving: (serving.starts_at, serving.item.pk))

    meals = (
        ("breakfast", opens, LUNCH_START),
        ("lunch", LUNCH_START, DINNER_START),
        ("dinner", DINNER_START, closes),
    )
    return [
        MenuMeal(
            slug,
            starts_at,
            ends_at,
            starts_at <= current_time < ends_at,
            [
                serving
                for serving in servings
                if serving.starts_at < ends_at and serving.ends_at > starts_at
            ],
        )
        for slug, meal_start, meal_end in meals
        if (starts_at := max(meal_start, opens)) < (ends_at := min(meal_end, closes))
    ]
