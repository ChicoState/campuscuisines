# Campus Cuisines

Campus Cuisines is a Django web application foundation for campus-food content. It
includes a public homepage with campus dining hours, a menu preview, recent
reviews, and shortcuts to Menu and Reviews. It also provides responsive
navigation, a minimal custom user model, and a reusable private image-asset
workflow. The Menu page
publishes scheduled `MenuItem` records backed by reusable `FoodItem` records;
eligible signed-in users can submit a FoodItem and an inactive MenuItem draft. Staff
maintain stations and activate scheduled menu entries in Django admin. The Reviews
page provides a public review feed. Eligible signed-in users can select a dish from
today's active menu and submit a whole-star rating and review under their account
username. Explicit local debug mode also permits one optional image per review.
The application also provides Google-only Chico State accounts. Anyone can browse
published content; only an eligible, verified `@csuchico.edu` Google identity can
publish reviews or upload images.

## Repository map

| Path | Purpose |
| --- | --- |
| `requirements.in`, `requirements.txt`, `requirements-dev.in`, `requirements-dev.txt`, `pyproject.toml` | Python 3.13 runtime/development dependency inputs, hash-locked dependencies, and quality-tool configuration |
| `compose.yml`, `Dockerfile` | Local Django/PostgreSQL/MinIO stack and non-root production Gunicorn image |
| `scripts/` | Infrastructure verification and Docker-backed smoke test |
| `tests/` | Infrastructure, Django route/settings, and opt-in Chromium browser smoke tests |
| `.github/workflows/` | Pull-request checks and guarded future Cloud Run release workflow |
| `.agents/skills/` | Repository-specific agent workflows |
| `config/` | Django settings, routes, and WSGI/ASGI entry points |
| `accounts/` | Google-only account journey, eligibility adapter, custom user model, and migrations |
| `core/`, `templates/`, `static/` | Public homepage, reusable image-asset workflow, templates, and browser assets |
| `catalog/` | Reusable FoodItems, dated MenuItems, canonical FoodItem tags, stations, forms, admin registration, and migrations |
| `reviews/` | Public dish-review model, form, explicit image association, admin registration, and migrations |
| `docs/` | Living implementation specifications, plans, and architecture decisions, including the [navigation pages plan](docs/navigation-pages-plan.md) and [dish reviews MVP plan](docs/dish-reviews-plan.md) |

## Getting started

1. Install [Git](https://git-scm.com/downloads), [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine plus Compose), and a current [web browser](https://www.google.com/chrome/). Verify with `git --version`, `docker version`, and `docker compose version`.
2. Install Python 3.13 only if you intend to run quality tools outside Docker. Use the [official Python installer](https://www.python.org/downloads/) or your platform version manager, then verify `python3.13 --version`.
3. Create local-only configuration: `cp .env.example .env`. This explicitly enables
   debug mode for Compose development; without `DJANGO_DEBUG=true`, Django defaults
   to secure non-debug mode. Replace the placeholder values in `.env`; never commit
   it.
4. Install the exact locked toolchain using Python 3.13:

   ```sh
   python3.13 -m venv .venv
   . .venv/bin/activate
   python -m pip install --require-hashes -r requirements-dev.txt
   ```

5. Start the local application. Compose runs the application, PostgreSQL, and MinIO; it applies local migrations before starting Django:

   ```sh
   docker compose up --build web
   ```

   Open <http://127.0.0.1:8000/> in a browser. Stop the services and remove their disposable local data with `docker compose down --volumes --remove-orphans`.

6. Run the normal non-Docker checks. These use SQLite by default and skip the opt-in
   Chromium test. Set debug mode explicitly in this shell; Django otherwise requires
   a configured secret key and enables its non-debug security settings:

   ```sh
   export DJANGO_DEBUG=true
   python scripts/verify_infrastructure.py
   ruff format --check .
   ruff check .
   pyright
   python manage.py check
   pytest
   ```

7. To run the test suite against the same PostgreSQL engine used by Compose and CI, start PostgreSQL and set a host-reachable connection URL:

   ```sh
   docker compose up -d postgres
   DATABASE_URL=postgresql://campuscuisines:change-this-local-only@127.0.0.1:5432/campuscuisines pytest --create-db
   ```

8. To run the Chromium browser smoke test, install the browser once, then opt in:

   ```sh
   python -m playwright install chromium
   RUN_BROWSER_TESTS=true pytest -m browser
   ```

   On an Ubuntu machine missing browser libraries, use `python -m playwright install --with-deps chromium`; this may require administrator approval. CI installs Chromium and runs this test automatically.

9. Run the local-service smoke test. It starts PostgreSQL and MinIO, verifies readiness, then removes the containers and named volumes:

   ```sh
   ./scripts/smoke.sh
   ```

The Docker image installs only the runtime lock file, collects fingerprinted static files with WhiteNoise, and runs as a non-root user. Compose overrides its production Gunicorn command with Django’s development server and bind-mounts the source code for local edits. Production must supply `DJANGO_DEBUG=false`, a real `DJANGO_SECRET_KEY`, `DATABASE_URL`, and appropriate `DJANGO_ALLOWED_HOSTS`; Cloud Run’s HTTPS proxy is supported through `X-Forwarded-Proto`. See the [Django WSGI deployment documentation](https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/).

## Image assets and retention

`/images/upload/` accepts JPEG, PNG, and WebP files after Pillow validates their
content, size (5 MiB), and decoded dimensions (16 megapixels). Image bytes are
stored in the private configured object-storage bucket; PostgreSQL stores the
UUID-based object key and image metadata. They are never stored in `STATIC_ROOT`
or as database blobs.

Uploads always require an eligible Google-authenticated user and the asset is owned
by that user. A newly uploaded asset is private. Django signs a
five-minute object-storage URL only for its owner in the draft view, or for a future
public feature after that feature explicitly sets `published_at`. In explicit local
debug mode, an authenticated review author can upload one image, automatically sets
its alt text to `Photo of <dish name>`, and publishes it with the review. The repository
has no gallery or public image browsing page; future multi-image review support will extend the explicit
`ReviewImage` association.

Local Compose uses two endpoints for the same private MinIO bucket:
`OBJECT_STORAGE_ENDPOINT=http://minio:9000` for Django's container-to-container
storage operations and `OBJECT_STORAGE_PUBLIC_ENDPOINT=http://localhost:9000` for
signed URLs opened by a host browser. Keep the former private. Production must set
the public endpoint to the browser-reachable S3-compatible host; signed image URLs
remain private and expire after five minutes.

Call `ImageAsset.soft_delete()` to hide an asset immediately and revoke new URL
issuance. The record and private object remain recoverable for 30 days. Purge
eligible assets from the configured Compose storage service with:

```sh
docker compose exec web python manage.py purge_deleted_images
```

The command deletes the storage object before its database record, leaves the record
for a later retry if storage deletion fails, and can be run repeatedly. Local runs
are manual. Production still needs a separately provisioned, least-privilege daily
scheduler before release; no scheduler is included here. See
[ADR-001](docs/decisions/0001-private-image-storage-lifecycle.md) for the full
storage, visibility, and retention rationale.

## Common commands

| Command | Purpose |
| --- | --- |
| `python scripts/verify_infrastructure.py` | Check required infrastructure files and core configuration |
| `ruff format --check . && ruff check .` | Format and lint checks |
| `pyright` | Type-check configured Python files |
| `DJANGO_DEBUG=true python manage.py check` | Run Django system checks in explicit local debug mode |
| `DJANGO_DEBUG=true pytest` | Run infrastructure and Django tests; browser tests skip unless opted in |
| `DJANGO_DEBUG=true DATABASE_URL=postgresql://campuscuisines:change-this-local-only@127.0.0.1:5432/campuscuisines pytest --create-db` | Run tests against local Compose PostgreSQL |
| `DJANGO_DEBUG=true RUN_BROWSER_TESTS=true pytest -m browser` | Run Chromium smoke tests, including the menu layout and suggestion flow, after `python -m playwright install chromium` |
| `docker compose exec web python manage.py purge_deleted_images` | Permanently remove storage objects and records soft-deleted more than 30 days ago |
| `docker compose exec web python manage.py migrate` | Apply pending database migrations to the running Compose database |
| `./scripts/smoke.sh` | Validate Compose services, then clean them up |
| `docker compose up --build web` | Start the local application, PostgreSQL, and MinIO at `http://localhost:8000/` |
| `docker compose down --volumes --remove-orphans` | Stop services and delete local data |

CI runs Django checks, the full pytest suite against PostgreSQL, 70% coverage enforcement, Chromium homepage and image-workflow smoke tests, security scans, and a production-image static-file check. Static files use Django `collectstatic` with WhiteNoise; Django documents `STATIC_ROOT` and the static-files workflow in its [staticfiles reference](https://docs.djangoproject.com/en/5.2/ref/contrib/staticfiles/).

## Public pages

The shared primary navigation links to Home (`/`), Reviews (`/reviews/`),
Menu (`/menu/`, with `/map/` retained as a compatibility route), About Us (`/about/`), and Account (`/account/`). Home is a
landing page with a short recent-review preview. The full review form and feed live
on Reviews. Account remains an intentionally placeholder page while its product
requirements are developed.

`/images/` is a direct, non-navigation route that displays only published,
non-deleted image assets. Existing `/images/upload/` and `/images/<id>/` routes remain
available for the private image workflow.

### Menu submissions and scheduling

The public `/menu/` page shows today’s Breakfast, Lunch, and Dinner schedule in
campus time, with serving hours clipped to dining hours and ratings based on
linked reviews. Eligible signed-in users can open the “Suggest a food item”
popup to enter the FoodItem name, description, canonical tags, a manually
maintained station, a date defaulted to the current project-local date, and one
meal period.

- Breakfast: 7:30 AM–11:00 AM
- Lunch: 11:00 AM–4:00 PM
- Dinner: 4:00 PM–10:00 PM
- Brunch: 7:30 AM–4:00 PM
- Lunch and Dinner: 11:00 AM–10:00 PM

One valid submission creates the FoodItem and an inactive MenuItem draft in a single
transaction. Staff can edit stations and menu schedules in Django admin, then use
`is_active` to publish or hide entries. `FoodItem.tags` is canonical; MenuItems do
not maintain a separate tag relationship. Existing databases must apply all catalog
migrations before opening the MenuItem admin.

## Google-only accounts and access levels

The homepage and published review feed are `public` read-only features. Review
submission, review images, image uploads, and private image details are
`authenticated` features. Django administration is `staff/admin`: an eligible
Google-authenticated user must also be staff. The server enforces these levels;
template visibility is not authorization.

Google is the only normal sign-in and account-creation path. The app requests only
`openid`, `email`, and `profile`, uses PKCE, and validates Google’s provider-verified
email against the configured allowlist before creating or using an account. It does
not expose local signup, password login, password reset, account connection, or
provider-disconnection routes.

### Local OAuth setup

Create a Google OAuth Web application and register exactly:

```text
http://127.0.0.1:8000/accounts/google/login/callback/
```

Put the client ID and secret in an untracked `.env`:

```dotenv
GOOGLE_OAUTH_CLIENT_ID=your-local-client-id
GOOGLE_OAUTH_CLIENT_SECRET=your-local-client-secret
GOOGLE_OAUTH_ALLOWED_EMAIL_DOMAINS=csuchico.edu
```

Each developer must create their own `.env` after pulling the branch; Git does not
track this file. Replace the example placeholders with a real Google OAuth Web
application client ID and secret. After changing `.env`, recreate the web container
with `docker compose up --build --force-recreate web` so Django receives the new
values. If Google reports `Missing required parameter: client_id`, check that both
values are present inside the running container without displaying them:

```sh
docker compose exec web python -c 'import os; print({key: bool(os.getenv(key)) for key in ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET")})'
```

Both results must be `True`. If either is `False`, check the local `.env` and any
shell variables that may override it, then recreate `web`. Missing credentials now
produce a local 503 response instead of sending an invalid request to Google.

Use `docker compose up --build web`, open `http://127.0.0.1:8000/`, and choose
“Sign in” to open the dialog, then “Continue with Google.” Direct links,
protected-page redirects, and browsers without JavaScript use `/accounts/login/`.
The dialog markup and appearance live in `templates/account/_login_dialog.html`
and `static/account/login-dialog.css`; both entry points share the Google form in
`templates/account/_login_content.html`. `localhost` and `127.0.0.1` are
different OAuth origins.
Automated tests use provider fixtures and never real credentials.

Normal staff access also starts through Google. A password superuser is an
operator-controlled break-glass mechanism only: use the local/server console or an
approved management procedure to create or repair it, record its use, and never
expose a password login route to users.

### Staff permissions

An operator can grant limited admin access after the person has signed in through
Google once. In production, run an approved, audited `manage.py shell` job with
access to the production database; the deployment mechanism for that job is not
implemented yet. For review moderation, an example is:

```python
from accounts.models import User
from django.contrib.auth.models import Group, Permission

user = User.objects.get(email="moderator@csuchico.edu")
group, _ = Group.objects.get_or_create(name="review-moderators")
group.permissions.add(
    *Permission.objects.filter(
        content_type__app_label="reviews",
        codename__in=["view_review", "change_review"],
    )
)
user.is_staff = True
user.save(update_fields=["is_staff"])
user.groups.add(group)
```

Check the group's existing permissions before assigning it; remove group membership
and clear `is_staff` when access ends. Staff can administer only models for which
they have permissions. Managing user accounts is reserved for eligible superusers,
even when another staff member has `accounts` model permissions. Do not grant
`is_superuser` for routine moderation or enable a public password login route.
## Announcements

The shared header includes a database-backed announcement panel with a count badge.
Users can dismiss announcements; authenticated dismissals persist per account and
anonymous dismissals persist per browser session. The save control is currently a
visual placeholder and does not persist state. `/announcements/history/` lists all
active and archived announcements. Manage announcement content and active state in
Django admin.

## Dish reviews MVP

The Reviews page contains the review form and newest-first feed. The homepage retains
the welcome content and a concise review preview. A review requires:

- A dish from today's active menu
- A whole 1–5 star rating: Bad, Mediocre, Fine, Good, or Amazing
- Review text (up to 500 characters)

Eligible authenticated users can publish reviews immediately. Each new review
links to its author's account, and the public feed displays their current username.
The review feed's tag filter uses the tags of the food item linked to each review.
With `DJANGO_DEBUG=true`, an optional JPEG, PNG, or WebP image can be selected from
the authenticated review form; it is automatically described as `Photo of <dish name>`
and displayed with the review. This deliberately small review MVP does not include
review moderation, production review-image uploads, favorites, rate limiting, or spam
protection. Food catalog, menu scheduling, stations, and FoodItem tags are documented
in the separate [menu and food-items plan](docs/menu-food-items-plan.md). See the approved [dish reviews plan](docs/dish-reviews-plan.md)
and [review image integration plan](docs/review-image-integration-plan.md) for scope.

## Troubleshooting

- **Docker permission denied:** ensure Docker Desktop/Engine is running and your Linux user can access the Docker socket; then rerun `docker version`.
- **Port 5432, 9000, or 9001 already in use:** stop the conflicting local service or change the corresponding host-port mapping in `compose.yml`.
- **Browser test says Chromium is unavailable:** run `python -m playwright install chromium`; on Ubuntu, use the `--with-deps` command above if libraries are missing.
- **Hash installation fails:** use Python 3.13 and do not edit `requirements.txt` by hand. Regenerate it only with the documented `pip-tools` command below.
- **Local data needs resetting:** run `docker compose down --volumes --remove-orphans`. This deletes only Campus Cuisines’ named local service volumes.

## Updating dependencies

The locks are generated with `pip-tools==7.6.1` on Python 3.13. To deliberately update them, run this controlled command and review the resulting diff:

```sh
docker run --rm -v "$PWD:/workspace" -w /workspace python:3.13-slim \
  sh -c "pip install 'pip<26' pip-tools==7.6.1 && pip-compile --generate-hashes --allow-unsafe -o requirements.txt requirements.in && pip-compile --generate-hashes --allow-unsafe -o requirements-dev.txt requirements-dev.in"
```

The `pip<26` bootstrap is required because the selected generator is not compatible with pip 26. GitHub Actions uses `setup-python`’s pip cache, as described in [GitHub’s dependency-caching documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching).

## Future GitHub and cloud prerequisites

Before a real release can run, configure the `production` GitHub environment, its approval rules, `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, and `GCP_SERVICE_ACCOUNT` repository variables, GitHub-to-Google workload identity federation, Google Cloud billing/project permissions, and runtime secrets such as `DJANGO_SECRET_KEY`, `DATABASE_URL`, and object-storage credentials. The release workflow intentionally fails before authentication or deployment until the Django project and those prerequisites exist.

The pull-request secret scan uses Gitleaks v3. If this repository is owned by a GitHub organization, obtain a Gitleaks license and save it in **Settings → Secrets and variables → Actions** as the repository or organization secret `GITLEAKS_LICENSE`; do not place the license in this repository. Personal-account repositories do not require that secret.
