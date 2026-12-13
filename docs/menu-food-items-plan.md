# Food Items and Menu Items

## Delivered scope

This feature uses two related catalog models:

- `FoodItem` is the reusable dish record. An eligible signed-in campus user can
  submit its name, description, and optional existing tags from the Menu page.
  The submitter is retained for attribution and the record is immediately
  available for staff to select. FoodItem tags are the canonical tags for every
  menu publication of that dish.
- `MenuItem` is a scheduled publication of a `FoodItem`. Staff schedule a
  specific calendar date, optional serving station, and start/end time in
  Django admin. `Station` records are manually maintained names in the
  `stations` table. Dated records are retained for historical reporting.
- FoodItem submissions from the Menu page create both the reusable FoodItem and
  an inactive MenuItem draft. The submission's meal period selects a fixed
  same-day window: breakfast (7:30–11:00), lunch (11:00–16:00), dinner
  (16:00–22:00), brunch (7:30–16:00), or lunch and dinner (11:00–22:00).
  The date defaults to the current project-local date.

The access levels are `public` for reading today’s menu, `authenticated`
for submitting a FoodItem, and `staff/admin` for scheduling or editing menu
entries. Server-side eligibility checks enforce the authenticated boundary.

Schedules are same-day windows tied to one calendar date. End times must be
later than start times; overnight windows remain intentionally deferred.
Every `MenuItem` references a reusable `FoodItem`.

## Today’s public menu

`/menu/` and its `/map/` alias use the campus date and time in
America/Los_Angeles. The page shows the full schedule, including earlier and
later servings, before opening and after closing. Three desktop columns become
stacked sections with meal jump links below 48 rem.

| Day | Opens | Closes |
| --- | --- | --- |
| Monday–Thursday | 7:30 AM | 10:00 PM |
| Friday | 7:30 AM | 9:00 PM |
| Saturday | 10:00 AM | 9:00 PM |
| Sunday | 10:00 AM | 10:00 PM |

Breakfast runs from opening to 11:00 AM, Lunch from 11:00 AM to 4:00 PM, and
Dinner from 4:00 PM to closing. The meal whose window includes the page load
shows **Available now**, even if the section is empty. Each window includes its
start and excludes its end. Empty sections say **No items scheduled**.

Date-specific hours take precedence over the weekly schedule in campus local
time. Éstom Jámani closes at 3:00 PM on November 20, 2026, is closed November
21–28 inclusive, and opens 10:00 AM–10:00 PM on November 29. Closed dates show a
closure message. On shortened dates, meal and serving windows end at closing
and meals with no operating window are omitted.

Only active servings scheduled for the campus date and overlapping operating
hours appear. Each entry shows the dish name, station when assigned, hours,
optional description, and rating. Every overlapping meal shows the full
campus-clipped serving window. For example, a Friday 3:00–10:00 PM serving
displays 3:00–9:00 PM in Lunch and Dinner. Order is by clipped start time,
then menu item ID. Operating hours apply when rendering the menu. Stored times
continue to drive admin scheduling and the fixed suggestion presets above.

Each FoodItem’s rating uses reviews linked through any of its stored servings
across dates and stations. Each linked review counts once. Separately cataloged
FoodItems have their own ratings, and reviews without a stored serving link
are excluded. The page shows the average to one decimal place and the review
count, for example **4.3/5 (12)**, with expanded screen-reader wording. Dishes
with zero linked reviews show **No reviews yet**.

## Verification

Model tests cover FoodItem attribution, menu relationships, date-and-time
filtering, and schedule validation. Menu view tests cover campus dates, hours
and meal boundaries, grouping, ordering, exclusion, and ratings. Chromium tests
cover desktop columns, mobile keyboard jump links, and the eligible-user
FoodItem suggestion flow.

## Acceptance criteria

- Staff choose a concrete `available_on` date instead of a recurring weekday.
- `MenuItem.objects.available_at(moment)` returns only active entries whose
  date and same-day time window contain `moment` in the project timezone.
- Past offerings remain stored for reporting and linked ratings.
- Every scheduled row references a `FoodItem` and requires a date and both times.
- A `MenuItem` may reference a manually maintained `Station`; new popup
  submissions require one, while older menu rows may remain unassigned.
- New FoodItem submissions create inactive MenuItem drafts with the selected
  station, date, and meal-period window.
