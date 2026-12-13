# Campus Cuisines GCP demo deployment plan

The demo will run for less than two weeks in the dedicated Google Cloud project already linked to credits. It has a $75 total budget and expects a few concurrent users. Anyone with the URL can browse. Eligible Chico State users can post reviews with one photo, which publishes immediately with the review. Start with an empty database and add sample content manually. Keep the database and photos across browser sessions, container restarts, and releases, then delete the demo resources by hand after grading.

This plan builds on the [infrastructure plan](../infrastructure_plan.md). The release workflow, Cloud SQL connection, and production photo uploads require repository changes before deployment.

## Google Cloud configuration

| Resource | Recommended setting |
| --- | --- |
| Region | `us-west1` (Oregon) for Cloud Run, Cloud SQL, Artifact Registry, and the photo bucket |
| Cloud Run service | `campus-cuisines`, built-in HTTPS URL, public access, port `8080`, request-based billing, 1 vCPU, 512 MiB RAM, 0 minimum instances, 2 maximum instances |
| Cloud SQL | PostgreSQL 17 to match local development, Enterprise edition, single zone, `db-f1-micro`, 10 GB SSD, automated backups, and a dedicated database and application user |
| Cloud Run migration job | `campus-cuisines-migrate`, one task, using the release image and the same Cloud SQL instance as the web service |
| Cloud Storage | One private regional Standard bucket for review photos, with uniform bucket-level access and public access prevention |
| Artifact Registry | One Docker repository named `campus-cuisines`. Publish version tags and deploy by image digest. |
| Secret Manager | Store the Django signing key, database credentials, and Google OAuth client secret. Keep the Django key stable across releases. |

Attach Cloud SQL to the web service and migration job. Use the socket directory `/cloudsql/PROJECT_ID:us-west1:INSTANCE_NAME`. Give the web and migration identities Cloud SQL Client access and access to their required secrets. Give the web identity bucket-scoped object access and permission to sign through the IAM Credentials API. Keep the GitHub deployer identity separate from the application identities. [Cloud Run regions](https://docs.cloud.google.com/run/docs/locations) · [Cloud SQL connection guide](https://docs.cloud.google.com/sql/docs/postgres/connect-run) · [Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets) · [Cloud Storage access](https://docs.cloud.google.com/storage/docs/public-access-prevention) · [Signing permissions](https://docs.cloud.google.com/storage/docs/authentication/creating-signatures)

At the published shared-core rate of $0.0105 per hour, 14 days of `db-f1-micro` compute is about $3.53 before storage, backups, and other usage. Include setup days in the estimate and create a $75 project-scoped billing alert. An alerts-only budget sends notifications and usage can continue after the threshold. [Cloud SQL pricing](https://cloud.google.com/sql/pricing) · [Cloud Billing alerts](https://docs.cloud.google.com/billing/docs/how-to/budgets)

## Django and Google sign-in

| Runtime setting | Value |
| --- | --- |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | Exact Cloud Run hostname, without the scheme or path |
| `DJANGO_SECRET_KEY` | Secret Manager reference |
| `DATABASE_URL` | Secret Manager reference for the application database credentials and connection information |
| `GOOGLE_OAUTH_ALLOWED_EMAIL_DOMAINS` | `csuchico.edu` |
| `GOOGLE_OAUTH_CLIENT_ID` | Client ID from the separate demo OAuth web client |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Secret Manager reference |

Create a separate Google OAuth web application client. Once the Cloud Run hostname is available, register `https://<run-host>/accounts/google/login/callback/` and use that host in Django. The app requests basic identity scopes, so Google OAuth Testing mode alone does not restrict sign-in to an invite list. Django enforces Chico State email eligibility server-side. [Repository OAuth plan](google-accounts-plan.md#local-google-oauth-setup-and-test-guide) · [Google OAuth app states](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview)

Complete these application changes before sharing the public URL.

1. Support the Cloud SQL socket in [Django database settings](../config/settings.py). Preserve the local PostgreSQL URL and ensure the deployment requires its configured database.
2. Add a Cloud Storage backend and keyless signing through Cloud Run's service identity. Keep MinIO for local development. Route image links through the existing [authorization and signing service](../core/services/images.py) and retain its five-minute expiry. Keep image bytes in Cloud Storage and metadata in PostgreSQL.
3. Add an explicit setting to enable [review photo uploads](../core/views.py) with debug disabled. Posting remains **authenticated**, and viewing published reviews and photos remains **public**. Keep one validated photo per review, immediate publication, and the existing `ReviewImage` association.

## GitHub release workflow

1. Configure the `production` environment with the approved release ref and set `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, and `GCP_SERVICE_ACCOUNT`. Use Workload Identity Federation restricted to the repository's numeric ID and approved release ref. [Google's GitHub federation guide](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
2. Complete the [release workflow](../.github/workflows/release.yml) and use its manual release trigger for the demo. Run the release checks, build and scan the Docker image, publish it to Artifact Registry, and record its digest.
3. Run `python manage.py migrate --noinput` in the Cloud Run job using that digest. Wait for the job to succeed before deploying the same digest to the public service. On a failed release, route traffic back to the last healthy revision after checking that it works with the migrated schema. [Cloud Run job execution](https://docs.cloud.google.com/run/docs/execute/jobs)
4. On the first release, use the service's assigned hostname to finish Django and Google OAuth configuration. Run the anonymous and signed-in smoke checks before sending the URL to reviewers.

## Demo verification and teardown

- Apply migrations to the empty demo database, then add sample content manually before grading.
- Check anonymous browsing, eligible sign-in, rejection of an ineligible account, and a signed-out visitor's ability to see a published photo. Verify that anonymous visitors cannot upload photos.
- Redeploy and check that the review and photo still appear.
- After grading, manually delete the dedicated project when ready to discard the database and photos. Remove the demo deployment variables from GitHub. No teardown automation or offline data export is planned.
