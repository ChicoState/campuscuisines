# Station-Based Review Separation and Filtering Plan

## Objective

Display published dish reviews on `/reviews/` separated into station sections and allow visitors to filter reviews by station alongside the existing tag filter, making it easier to read reviews for a specific serving station.

## Access Level

- **`public`**: Anonymous and signed-in users can read station-grouped reviews and filter reviews by station and tags on `/reviews/`.
- **`authenticated`**: Eligible signed-in campus users continue to own review submission and review reporting; no new write endpoints or permission boundaries are introduced.
- The homepage (`/`) remains an ungrouped 3-item recent-review preview.

## Station Attribution and Precedence

- `Review.station` is a nullable foreign key to `catalog.Station` (`on_delete=models.SET_NULL`, migration `reviews/migrations/0008_review_station.py`).
- On `/reviews/`, the "Make a review" form renders an optional `Station` selector (`<select name="station">`) directly above `Dish name`.
- When submitting a review:
  - If the user selects a `Station`, `ReviewForm` saves it on `review.station` and prefers a `MenuItem` matching `(food_item__name__iexact, station)` when linking `review.menu_item`.
  - If the user leaves `Station` blank and the submitted `dish_name` matches a `MenuItem` with a station (preferring stationed, active, most recent `available_on`, highest `id`), `ReviewForm` populates `review.station` from `matched_menu_item.station`.
- Effective station precedence when filtering and grouping reviews:
  1. `review.station` when set;
  2. `review.menu_item.station` when `review.station` is `None`;
  3. otherwise unassigned (`"Other"`).

## Filtering and Grouping Semantics

- **Query parameter**: `review_station` (parallel to `review_tag`) accepting `Station.pk` values, e.g. `/reviews/?review_station=2`.
- **Filter combination**:
  - Multiple `review_station` values match with **OR**.
  - `review_station` combines with `review_tag` via **AND**.
  - Empty, non-numeric, non-positive, or unknown station IDs are ignored safely without error.
  - When no valid station IDs are selected, all stations (and unassigned reviews) remain eligible.
- **Grouping and ordering**:
  - Matching reviews are grouped by `Station` in case-insensitive alphabetical station-name order (`(station.name.casefold(), station.name, station.pk)`).
  - Reviews within each station group preserve newest-first ordering (`-created_at, -id`).
  - Reviews without a station (`menu_item is None` or `menu_item.station is None`) appear under a fallback `"Other"` group at the bottom only when at least one unassigned matching review exists; they are excluded when a specific station filter is active.
  - Stations with zero matching reviews are omitted.
  - When no reviews match overall:
    - If filters are active (`review_station` or `review_tag`), display `"No reviews match the selected filters."`.
    - Otherwise, display `"No reviews yet. Be the first to share a campus favorite."`.

## Acceptance Criteria

- `/reviews/` displays matching reviews grouped under station headings in alphabetical order, with `"Other"` last only when unassigned reviews match.
- Stations with zero matching reviews are not rendered.
- Users can filter `/reviews/` by station via the `Filter reviews by station` control (`review_station`), combine station and tag filters, and clear active filters.
- Unknown or malformed `review_station` query parameters are ignored safely.
- Invalid review form POST submissions re-render `/reviews/` with station-grouped reviews intact.
- Submitting a review whose dish name matches both an unassigned `MenuItem` and a station-assigned `MenuItem` links the station-assigned `MenuItem`.

## Verification Commands

```sh
export DJANGO_DEBUG=true
python scripts/verify_infrastructure.py
ruff format --check .
ruff check .
pyright
python manage.py check
pytest
```
