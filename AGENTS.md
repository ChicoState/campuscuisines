# Agent guidance

## Status and source of truth

This repository has a Django application foundation for Campus Cuisines. Read `infrastructure_plan.md` before changes; it records selected Python 3.13, Django 5.2 LTS, pip-tools lock files, WhiteNoise static delivery, local PostgreSQL/MinIO, and Cloud Run as the future release target. Do not change those decisions without using the applicable planning skill and updating the plan.

## Repository map

- `config/`: Django settings, routing, and WSGI/ASGI entry points.
- `accounts/`: custom user model, Google identity eligibility, access guards,
  sign-in/logout views, admin entry, and migrations. Do not change
  `AUTH_USER_MODEL` after migrations exist.
- `core/`, `templates/`, `static/`: public homepage, shared navigation pages,
  reusable image assets, templates, and browser assets. `ImageAsset` is independent
  of product models.
- `templates/account/`, `static/account/`: reusable Google sign-in content and dialog assets; preserve the standalone sign-in page for protected redirects and no-JavaScript access.
- `core/management/commands/purge_deleted_images.py`: manual cleanup of image records and objects soft-deleted for more than 30 days.
- `reviews/`: public dish-review model, form, explicit review-image association, admin registration, and migrations.
- `announcements/`: database-backed announcements, per-user/session dismissals, history page, and admin registration.
- `docs/`: living specifications and approved implementation plans, including
  `dish-reviews-plan.md`, `image-upload-plan.md`, `google-accounts-plan.md`,
  `navigation-pages-plan.md`, and storage-lifecycle decisions.
- Restaurant endpoints are not created yet. `catalog.FoodItem` stores reusable user-submitted dishes and canonical tags; `catalog.Station` stores manually maintained station names; and `catalog.MenuItem` stores dated, same-day scheduled menu publications with optional stations and an `is_active` publication switch. Eligible users can submit a FoodItem plus an inactive MenuItem draft from the `/menu/` popup. The public `/images/` page is a read-only gallery of already-published image assets.
- `requirements.in` / `requirements.txt` / `pyproject.toml`: reproducible Python toolchain and quality configuration.
- `compose.yml`, `Dockerfile`, `.dockerignore`, `.env.example`: local Django/PostgreSQL/MinIO services and production-image configuration.
- `scripts/`: configuration verifier and Compose smoke test.
- `tests/`: infrastructure, image-asset, review, view, and browser tests.
- `.github/workflows/`: PR quality checks and the manual Cloud Run release workflow. Releases publish to private GHCR and copy the verified digest to private Artifact Registry for deployment. See `docs/gcp-demo-deployment-plan.md` for configuration and branch access.
- `.agents/skills/`: local skill instructions.

## Required workflow

1. Read this file, `infrastructure_plan.md`, and the applicable local `SKILL.md` before changing files.
2. Use `spec-driven-development` and `planning-and-task-breakdown` for product scope; `infra-builder` for planned infrastructure; `incremental-implementation` and `test-driven-development` for application behavior; `frontend-ui-engineering` for UI; `api-and-interface-design` for public APIs; `security-and-hardening` for auth, storage, uploads, or external integrations; `test-in-browser` or `browser-testing-with-devtools` for browser verification; `ci-cd-and-automation` for workflows; `documentation-and-adrs` for durable decisions; `code-review-and-quality` before merge; and `git-workflow-and-versioning` for every change/commit.
3. Do not implement product behavior as part of infrastructure work. Do not add secrets, generated reports, local volumes, production data, or remote credentials to Git.
4. Update the README and this file when a command, service lifecycle, repository path, or developer prerequisite changes.

## Verification

Use Python 3.13 with the hash-locked requirements file. Run:

```sh
export DJANGO_DEBUG=true
python scripts/verify_infrastructure.py
ruff format --check .
ruff check .
pyright
python manage.py check
pytest
./scripts/smoke.sh
```

CI runs the same infrastructure checks plus Bandit, pip-audit, Gitleaks, CodeQL, Docker image build/Trivy scanning, and—after application code is added—Django checks, full test coverage, and browser tests.

`./scripts/smoke.sh` always cleans up with `docker compose down --volumes --remove-orphans`. For manual development, run `docker compose up --build web`; it starts the application with PostgreSQL and MinIO. Stop the local stack with the same cleanup command when finished. Named volumes hold disposable local data.

`DJANGO_DEBUG` defaults to `false`. Local debug behavior requires an explicit
`DJANGO_DEBUG=true` opt-in (the committed `.env.example` supplies it for Compose);
never restore a debug-enabled fallback.

## Image-asset lifecycle

- Image bytes belong in the configured private object store; PostgreSQL retains the
  generated key and metadata. Never move uploads into `STATIC_ROOT` or database blobs.
- `ImageAsset.objects` excludes soft-deleted rows. Use `ImageAsset.soft_delete()` to
  hide an asset and revoke future signed URLs; reserve `ImageAsset.all_objects` for
  recovery/retention code.
- Run `docker compose exec web python manage.py purge_deleted_images` manually in
  local development. It purges objects and records soft-deleted for more than 30 days.
  A production daily scheduler and its least-privilege identity are not implemented.
- New rendering code must use `core.services.images.signed_image_url`; it signs for
  five minutes only after ownership/publication authorization and rejects deleted assets.
- Configure `OBJECT_STORAGE_ENDPOINT` for server-side object operations and
  `OBJECT_STORAGE_PUBLIC_ENDPOINT` for browser-consumed signed URLs. In local
  Compose these are `http://minio:9000` and `http://localhost:9000`; do not use the
  internal Docker hostname in a browser-facing URL.
- Cloud Run uses `GOOGLE_CLOUD_STORAGE_BUCKET` for private object storage and IAM
  signing through its web service account. Review photo uploads use
  `REVIEW_IMAGE_UPLOADS_ENABLED`, which defaults to the local debug setting and is
  explicitly enabled on Cloud Run. Eligible users can attach one image through
  `ReviewImage`. It publishes with the review and renders through a signed URL.
  Future multi-image support must extend this relationship.

## Feature access levels

`docs/google-accounts-plan.md` is the approved account and Google OAuth plan.
Every new user-facing feature must state and test one access level in its
specification: `public` (explicit read-only anonymous access), `authenticated`
(eligible signed-in user), or `staff/admin` (eligible staff user). Treat an
unclassified feature as `authenticated`; client-side visibility is never an
authorization boundary. Google OAuth is the only normal account creation/sign-in
path and the server must enforce the configured eligible-email domains.
Account administration is superuser-only; routine staff receive specific model
permissions through an operator-controlled procedure.
Each developer must configure real Google OAuth credentials in their untracked
`.env` and recreate the `web` container after changing them. A missing client ID or
secret makes the Google login start return a local 503 response.

## Change checklist

- Keep the change in the plan’s scope and avoid product code in infrastructure tasks.
- Regenerate and review `requirements.txt` whenever `requirements.in` changes; never hand-edit the lock file.
- Run the relevant local checks and state any unavailable prerequisite exactly.
- Inspect `git diff --check` and ensure no secrets are in the diff.
- Update documentation for changed commands, configuration, or prerequisites.
