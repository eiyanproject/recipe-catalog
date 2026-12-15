"""The version /api/health reports: what the after-update check
(scripts/smoke.sh) reads to show which build is running."""

from app.config import APP_VERSION, build_version


def test_without_a_commit_the_version_says_unknown(monkeypatch):
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    assert build_version() == f"{APP_VERSION}+unknown"


def test_the_commit_the_image_was_built_from(monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "abc1234")
    assert build_version() == f"{APP_VERSION}+abc1234"


def test_a_blank_commit_is_unknown(monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "  ")
    assert build_version() == f"{APP_VERSION}+unknown"
