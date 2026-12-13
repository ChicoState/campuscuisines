# Campus Cuisines GCP demo deployment plan

The demo will run for less than two weeks in the dedicated Google Cloud project already linked to credits. It has a $75 total budget and expects a few concurrent users. Anyone with the URL can browse. Eligible Chico State users can post reviews with one photo, which publishes immediately with the review. Start with an empty database and add sample content manually. Keep the database and photos across browser sessions, container restarts, and releases, then delete the demo resources by hand after grading.

This plan builds on the [infrastructure plan](../infrastructure_plan.md). The release workflow runs Django migrations, deploys the same image digest to the demo web service, and checks the public HTTPS endpoints. Both supported branches use the same database, service, and photo bucket.

## Google Cloud configuration

| Resource | Recommended setting |
| --- | --- |
| Region | `us-west1` (Oregon) for Cloud Run, Cloud SQL, Artifact Registry, and the photo bucket |
| Cloud Run service | `campus-cuisines`, built-in HTTPS URL, public access, port `8080`, request-based billing, 1 vCPU, 512 MiB RAM, 0 minimum instances, 2 maximum instances |
| Cloud SQL | `campus-cuisines-db`, PostgreSQL 17, Enterprise edition, single zone, `db-f1-micro`, 10 GB SSD, automated backups, and a dedicated database and application user |
| Cloud Run migration job | `campus-cuisines-migrate`, one task, using the release image and the same Cloud SQL instance as the web service |
| Cloud Storage | `campuscuisines-photos`, private regional Standard bucket for review photos, with uniform bucket-level access and public access prevention |
| GitHub Container Registry | Private release package `ghcr.io/chicostate/campuscuisines`. Publish release tags and record the digest of the scanned image. |
| Artifact Registry | Standard private Docker repository `campus-cuisines`. Cloud Run imports the verified copy from `us-west1-docker.pkg.dev/campuscuisines/campus-cuisines/campus-cuisines`. |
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
| `CLOUD_SQL_SOCKET_DIR` | `/cloudsql/campuscuisines:us-west1:campus-cuisines-db` |
| `GOOGLE_CLOUD_STORAGE_BUCKET` | `campuscuisines-photos` |
| `REVIEW_IMAGE_UPLOADS_ENABLED` | `true` on the web service |
| `GOOGLE_OAUTH_ALLOWED_EMAIL_DOMAINS` | `csuchico.edu` |
| `GOOGLE_OAUTH_CLIENT_ID` | Client ID from the separate demo OAuth web client |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Secret Manager reference |

Create a separate Google OAuth web application client. Once the Cloud Run hostname is available, register `https://<run-host>/accounts/google/login/callback/` and use that host in Django. The app requests basic identity scopes, so Google OAuth Testing mode alone does not restrict sign-in to an invite list. Django enforces Chico State email eligibility server-side. [Repository OAuth plan](google-accounts-plan.md#local-google-oauth-setup-and-test-guide) · [Google OAuth app states](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview)

The [Django settings](../config/settings.py) require the Cloud SQL socket and
database URL on Cloud Run. The URL supplies the database name and credentials.
Cloud Storage handles production photos with keyless five-minute signing through
the [existing authorization service](../core/services/images.py), and local
development uses MinIO. Posting a review photo requires an **authenticated**
eligible campus user. Published reviews and photos are **public**. A review can
publish one validated photo through the existing `ReviewImage` association.

## GitHub release workflow

Allow `main` and `chore/deployment` in the GitHub `production` environment. The
GCP provider accepts manual runs of the repository's `release.yml` on those
branches in that environment. Set these GitHub Actions repository variables.
[Google's GitHub federation guide](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)

`github-deployer` has Artifact Registry Writer on the deployment repository. The
workflow uses `GITHUB_TOKEN` to read the private GHCR package and Google federation
to authenticate to Artifact Registry. [Artifact Registry permissions](https://docs.cloud.google.com/artifact-registry/docs/docker/pushing-and-pulling)

| Variable | Value |
| --- | --- |
| `GCP_PROJECT_ID` | `campuscuisines` |
| `GCP_REGION` | `us-west1` |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | `projects/70641005582/locations/global/workloadIdentityPools/github-actions/providers/github` |
| `GCP_SERVICE_ACCOUNT` | `github-deployer@campuscuisines.iam.gserviceaccount.com` |
| `GOOGLE_OAUTH_CLIENT_ID` | Demo OAuth web client ID |

1. Register `https://campus-cuisines-70641005582.us-west1.run.app/accounts/google/login/callback/` as the OAuth redirect URI.
2. In GitHub Actions, select **Release to Cloud Run**, choose the branch, and enter a version such as `v0.1.0-rc.1`. Leave **Publish the GHCR image without deploying** unchecked for a full release. The [workflow](../.github/workflows/release.yml) runs the release checks, builds and scans the image, and publishes it to private GHCR.
3. The deployment job copies the GHCR image by digest to private Artifact Registry and verifies that the destination tag resolves to the same digest before running migrations. [Cloud Run image integration](https://docs.cloud.google.com/artifact-registry/docs/integrate-cloud-run)
4. The workflow waits for `python manage.py migrate --noinput` to complete in the Cloud Run job, deploys the same digest, and checks the homepage, sign-in page, and collected CSS. If the smoke checks fail and a previous revision served traffic, the workflow restores the previous traffic allocation. Review migrations for compatibility with the previous release. [Cloud Run job execution](https://docs.cloud.google.com/run/docs/execute/jobs)

## Demo verification and teardown

- Apply migrations to the empty demo database, then add sample content manually before grading.
- Check anonymous browsing, eligible sign-in, rejection of an ineligible account, and a signed-out visitor's ability to see a published photo. Verify that anonymous visitors cannot upload photos.
- Redeploy and check that the review and photo still appear.
- After grading, manually delete the dedicated project when ready to discard the database and photos. Remove the demo deployment variables from GitHub. No teardown automation or offline data export is planned.
