# Dish Reviews MVP Implementation Plan

## Current access policy

This plan records the original review MVP. The later approved
`google-accounts-plan.md` supersedes its anonymous-submission rules: anyone may
read published reviews, but only eligible signed-in campus users may submit
reviews. This applies in debug mode too.

## Reviewer attribution

Review submission is **authenticated**. The pop-up collects the review without a
name field. The server links the signed-in account through the
`Review.reviewer` foreign key. The public feed displays the linked account's
current username. The migration leaves existing reviews unlinked. If an
account is deleted, its reviews stay visible without an author. Client tests
cover both review submission routes and verify that posted account IDs cannot
override the signed-in account. A Chromium test verifies the form and attribution.

## Dish selection in the review pop-up

Review submission is **authenticated**. The required dish dropdown lists active
menu entries scheduled for today's date in the campus time zone, including all
meal periods. Options show the dish name, serving date and hours, and station
when one is assigned. If there are no options, the form explains why publishing
is unavailable.

The review form validates the selected entry against today's active menu at
submission, saves its ID in `Review.menu_item`, and copies its dish name into
`Review.dish_name` for the feed. Previously published reviews continue to use
their stored names. Form and browser tests verify available choices, rejection
of out-of-date or inactive entries, and persistence of the selected entry.
The menu averages ratings across all servings linked to the same FoodItem.
Existing reviews without a serving link stay in the public feed.

## Food item tags

The authenticated review form collects the selected menu entry. The public
review filter follows that entry to its food item and uses the food item's
current tags. Reviews without a menu entry appear in the unfiltered feed.
The migration drops the old review-tag associations and preserves food item tags.

## Summary

Keep the current informational Campus Cuisines homepage introduction. The Reviews
page contains the review form and newest-first public feed. Eligible signed-in
users can select a dish and submit a whole 1–5 star rating and an
up-to-500-character review; valid submissions publish immediately.

The separate catalog/menu feature owns FoodItems, MenuItems, stations, and
FoodItem tags. See `tag-filtering-plan.md` for the public review filter.
Moderation, favorites, production uploads, and rate limiting are outside the
original MVP. The later
approved review-image integration adds one optional image only when
`DJANGO_DEBUG=true`; see
`review-image-integration-plan.md`.

## Key changes

- Add a feature-owned `reviews` Django app and register it in Django settings.
- Add a `Review` model with:
  - `dish_name`: required, maximum 100 characters.
  - `reviewer`: foreign key to the submitting account.
- `rating`: integer whole-star values `1`–`5`; enforce this range in validation
  and with a database constraint. The rating picker describes each selection:
  1 = Bad, 2 = Mediocre, 3 = Fine, 4 = Good, and 5 = Amazing. Published
  reviews display only their star count, without the description.
  - `text`: required, maximum 500 characters.
  - `created_at`: automatic timestamp, displayed beneath the review body and
    used for newest-first ordering.
- Keep `/` as the homepage. Its view renders the current welcome content first,
  followed by the review form and feed.
- Use a Django `ModelForm`; render rating as five accessible native radio
  controls, visually presented as five clickable, literal star glyphs. Selecting
  a star fills it and every star to its left yellow; unselected stars remain
  visibly muted. Show a visible selected score and description alongside
  keyboard operation, visible focus, validation errors, and accessible rating
  text such as “4 out of 5 stars — Good.”
- Render all reviews below the form in `-created_at, -id` order. Each entry
  shows dish name, reviewer name, visual/textual rating, review text, and its
  timestamp beneath the text. Before the first post, show an empty-state
  message.
- Use Django CSRF protection, server-side validation, ORM access, and template
  auto-escaping. Eligible user posts publish immediately; spam protection is
  intentionally deferred and documented.
- Keep review-specific model, form, and rendering logic in `reviews`; extend
  the existing homepage template and shared CSS without removing its
  introductory content.

## Ordered tasks

- [ ] Create the `reviews` app, model, initial migration, and Django admin
  registration.
  - Acceptance: valid reviews persist; timestamps are assigned automatically;
    ratings outside 1–5 cannot persist through the database constraint.
  - Verify: focused model/migration tests and `python manage.py check`.

- [ ] Connect review creation and listing to the existing homepage.
  - Acceptance: the original welcome section remains at the top; GET renders
    the review form and newest-first feed below it; valid POST creates one
    review and redirects; invalid POST retains entered values and shows field
    errors.
  - Verify: Django client tests for valid, missing, oversized, and invalid-
    rating submissions.

- [ ] Implement the responsive review UI and accessible five-star picker.
  - Acceptance: each star is selectable by mouse and keyboard; selecting a
    star highlights it and all preceding stars; selected and displayed ratings
    include non-visual text; each review shows its
    timestamp beneath its body; an empty feed has a meaningful message.
  - Verify: browser test for form submission, visible feed entry, and
    timestamp; manual keyboard checks at mobile and desktop widths.

- [ ] Update documentation and repository tests.
  - Acceptance: docs match delivered behavior and deferred scope; homepage
    tests verify welcome content, review functionality, and timestamp
    rendering.
  - Verify: `git diff --check`, test suite, and static checks.

## Test plan

- Model/form validation: required values, 50/100/500-character boundaries, and
  only the five allowed whole-star values.
- Integration: a submitted valid review is saved once, redirects to `/`,
  appears before older reviews, and preserves the welcome section.
- UI: the welcome content, empty feed, validation errors, visible five-star
  selection with descriptions, rendered review star count without a
  description, timestamp placement, and escaped user-supplied review content.
- Full verification: `python scripts/verify_infrastructure.py`, `ruff format
  --check .`, `ruff check .`, `pyright`, `python manage.py check`, `pytest`,
  and `./scripts/smoke.sh`.

## Assumptions and defaults

- “Newest first” means descending `created_at`, then descending ID to resolve
  same-timestamp ties.
- Timestamps use the project’s configured `America/Los_Angeles` timezone and
  are rendered in a reader-friendly local date-and-time format.
- No new dependencies, APIs, uploads, or authentication flow are needed for
  this MVP.
- This is the initial reviews schema; no pre-existing review ratings are
  migrated.
