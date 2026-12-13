# Station-Based Review Separation and Filtering Plan

## Objective

Display published dish reviews on `/reviews/` separated into station sections and allow visitors to filter reviews by station alongside the existing tag filter, making it easier to read reviews for a specific serving station.

## Access Level

- **`public`**: Anonymous and signed-in users can read station-grouped reviews and filter reviews by station and tags on `/reviews/`.
- **`authenticated`**: Eligible signed-in campus users continue to own review submission and review reporting; no new write endpoints or permission boundaries are introduced.
- The homepage (`/`) remains an ungrouped 3-item recent-review preview.

## Station Attribution

- Reviews derive their station from `review.menu_item.station` (`catalog.Station` via `catalog.MenuItem`).
- New reviews are submitted against an active `MenuItem` selected in the `Dish` dropdown on `/reviews/` (which already displays each item's station and service window), so no separate `Review.station` foreign key or station selector is needed on the review form.
- Legacy or unlinked reviews where `review.menu_item is None` or `review.menu_item.station is None` are grouped under `"Other"` when present.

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
- Submitting a review for an active `MenuItem` assigned to a station groups the new review under that station.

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
