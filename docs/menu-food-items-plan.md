# Food Items and Menu Items

## Delivered scope

This feature uses two related catalog models:

- `FoodItem` is the reusable dish record. An eligible signed-in campus user can
  submit its name, description, and optional existing tags from the Menu page.
  The submitter is retained for attribution and the record is immediately
  available for staff to select. FoodItem tags are the canonical tags for every
  menu publication of that dish.
- `MenuItem` is a scheduled publication of a `FoodItem`. Staff schedule a
  specific calendar date, serving station, and start/end time in Django admin.
  `Station` records are manually maintained names in the `stations` table. The
  public Menu page
  displays active entries only when the current date and time in the configured
  project timezone are within that schedule. Each dated record is retained so
  past offerings form a menu history.
- FoodItem submissions from the Menu page create both the reusable FoodItem and
  an inactive MenuItem draft. The submission's meal period selects a fixed
  same-day window: breakfast (7:30–11:00), lunch (11:00–16:00), dinner
  (16:00–22:00), brunch (7:30–16:00), or lunch and dinner (11:00–22:00).
  The date defaults to the current project-local date.

The access levels are `public` for reading the current menu, `authenticated`
for submitting a FoodItem, and `staff/admin` for scheduling or editing menu
entries. Server-side eligibility checks enforce the authenticated boundary.

Schedules are same-day windows tied to one calendar date. End times must be
later than start times; overnight windows remain intentionally deferred.
Every `MenuItem` references a reusable `FoodItem`; rows with dates in the past
remain queryable for historical reporting, while the public current-menu query
naturally excludes them.

## Verification

Model tests cover FoodItem attribution, menu relationships, date-and-time
filtering, inactive entries, historical rows, and invalid time ranges. The
navigation tests cover public rendering and eligible-user FoodItem submission.

## Acceptance criteria

- Staff choose a concrete `available_on` date instead of a recurring weekday.
- `MenuItem.objects.available_at(moment)` returns only active entries whose
  date and same-day time window contain `moment` in the project timezone.
- Past dated offerings remain stored and are excluded only from the current-menu
  query, not deleted or overwritten.
- Every scheduled row references a `FoodItem` and requires a date and both times.
- A `MenuItem` may reference a manually maintained `Station`; new popup
  submissions require one, while older menu rows may remain unassigned.
- New FoodItem submissions create inactive MenuItem drafts with the selected
  station, date, and meal-period window.
