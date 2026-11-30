# Food Items and Menu Items

## Delivered scope

This feature uses two related catalog models:

- `FoodItem` is the reusable dish record. An eligible signed-in campus user can
  submit its name, description, and optional existing tags from the Menu page.
  The submitter is retained for attribution and the record is immediately
  available for staff to select.
- `MenuItem` is a scheduled publication of a `FoodItem`. Staff schedule a
  specific calendar date and a start/end time in Django admin. The public Menu
  page displays active entries only when the current date and time in the
  configured project timezone are within that schedule. Each dated record is
  retained so past offerings form a menu history.

The access levels are `public` for reading the current menu, `authenticated`
for submitting a FoodItem, and `staff/admin` for scheduling or editing menu
entries. Server-side eligibility checks enforce the authenticated boundary.

Schedules are same-day windows tied to one calendar date. End times must be
later than start times; overnight windows remain intentionally deferred.
Existing placeholder `MenuItem` name/description rows remain readable for
backward compatibility, but new scheduled entries should provide `available_on`
and reference a `FoodItem`. Rows with dates in the past remain queryable for
historical reporting, while the public current-menu query naturally excludes
them.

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
- Legacy placeholder rows without a schedule remain readable for review
  compatibility; newly scheduled rows require a date and both times.
