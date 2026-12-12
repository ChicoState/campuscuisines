from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import TypedDict, cast

from django.db.models import Q, QuerySet

from catalog.filters import filter_tagged_queryset, get_selected_tag_ids
from catalog.models import MenuItem, Station

from .models import Review

__all__ = [
    "StationReviewGroup",
    "UNASSIGNED_STATION_LABEL",
    "filter_reviews_by_selected_station_ids",
    "filter_reviews_by_selected_tag_ids",
    "filter_reviews_by_stations",
    "filter_reviews_by_tags",
    "get_selected_station_ids",
    "get_selected_tag_ids",
    "group_reviews_by_station",
]

UNASSIGNED_STATION_LABEL = "Other"


class StationReviewGroup(TypedDict):
    station: Station | None
    name: str
    slug_id: str
    reviews: list[Review]


def filter_reviews_by_tags(
    reviews: QuerySet[Review], raw_tag_ids: Iterable[str | int]
) -> QuerySet[Review]:
    selected_tag_ids = get_selected_tag_ids(raw_tag_ids)
    return filter_reviews_by_selected_tag_ids(reviews, selected_tag_ids)


def filter_reviews_by_selected_tag_ids(
    reviews: QuerySet[Review], selected_tag_ids: set[int]
) -> QuerySet[Review]:
    return filter_tagged_queryset(reviews, selected_tag_ids)


def get_selected_station_ids(raw_station_ids: Iterable[str | int]) -> set[int]:
    requested_ids = {
        int(value)
        for value in raw_station_ids
        if str(value).isdigit() and int(value) > 0
    }
    if not requested_ids:
        return set()
    return set(
        Station.objects.filter(pk__in=requested_ids).values_list("pk", flat=True)
    )


def filter_reviews_by_stations(
    reviews: QuerySet[Review], raw_station_ids: Iterable[str | int]
) -> QuerySet[Review]:
    selected_station_ids = get_selected_station_ids(raw_station_ids)
    return filter_reviews_by_selected_station_ids(reviews, selected_station_ids)


def filter_reviews_by_selected_station_ids(
    reviews: QuerySet[Review], selected_station_ids: set[int]
) -> QuerySet[Review]:
    if not selected_station_ids:
        return reviews
    return reviews.filter(
        Q(station_id__in=selected_station_ids)
        | Q(station__isnull=True, menu_item__station_id__in=selected_station_ids)
    )


def group_reviews_by_station(reviews: Sequence[Review]) -> list[StationReviewGroup]:
    if not reviews:
        return []

    station_buckets: defaultdict[Station | None, list[Review]] = defaultdict(list)
    for review in reviews:
        direct_station = cast(Station | None, review.station)
        if direct_station is not None:
            station: Station | None = direct_station
        else:
            menu_item = cast(MenuItem | None, review.menu_item)
            station = (
                cast(Station | None, menu_item.station)
                if menu_item is not None
                else None
            )
        station_buckets[station].append(review)

    named_stations = sorted(
        (station for station in station_buckets if station is not None),
        key=lambda station: (
            cast(str, station.name).casefold(),
            cast(str, station.name),
            cast(int, station.pk),
        ),
    )

    groups: list[StationReviewGroup] = [
        {
            "station": station,
            "name": cast(str, station.name),
            "slug_id": f"station-{station.pk}",
            "reviews": station_buckets[station],
        }
        for station in named_stations
    ]

    unassigned_reviews = station_buckets.get(None)
    if unassigned_reviews:
        groups.append(
            {
                "station": None,
                "name": UNASSIGNED_STATION_LABEL,
                "slug_id": "station-other",
                "reviews": unassigned_reviews,
            }
        )

    return groups
