from datetime import timedelta
from pathlib import Path
from runpy import run_path
from urllib.parse import quote

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.utils.crypto import get_random_string

SETTINGS_FILE = Path(__file__).resolve().parents[1] / "config" / "settings.py"


def test_cloud_run_uses_postgres_socket_and_private_cloud_storage(monkeypatch) -> None:
    monkeypatch.setenv("K_SERVICE", "campus-cuisines")
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv("REVIEW_IMAGE_UPLOADS_ENABLED", "true")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "test-only-key")
    password = f"{get_random_string(32)}@test"
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql://tester:{quote(password, safe='')}@postgres/testdb",
    )
    socket_dir = "/cloudsql/project:us-west1:campus-cuisines-db"
    monkeypatch.setenv("CLOUD_SQL_SOCKET_DIR", socket_dir)
    monkeypatch.setenv("GOOGLE_CLOUD_STORAGE_BUCKET", "test-photos")

    settings = run_path(str(SETTINGS_FILE))

    database = settings["DATABASES"]["default"]
    assert database["HOST"] == socket_dir
    assert database["NAME"] == "testdb"
    assert database["USER"] == "tester"
    assert database["PASSWORD"] == password
    assert settings["REVIEW_IMAGE_UPLOADS_ENABLED"]
    storage = settings["STORAGES"]["default"]
    assert storage["BACKEND"] == "storages.backends.gcloud.GoogleCloudStorage"
    assert storage["OPTIONS"]["bucket_name"] == "test-photos"
    assert storage["OPTIONS"]["default_acl"] is None
    assert storage["OPTIONS"]["querystring_auth"]
    assert storage["OPTIONS"]["iam_sign_blob"]
    assert storage["OPTIONS"]["expiration"] == timedelta(minutes=5)


def test_cloud_run_job_does_not_fall_back_to_sqlite(monkeypatch) -> None:
    monkeypatch.setenv("CLOUD_RUN_JOB", "campus-cuisines-migrate")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "test-only-key")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ImproperlyConfigured, match="Cloud SQL requires DATABASE_URL"):
        run_path(str(SETTINGS_FILE))
