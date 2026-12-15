"""The SPA catch-all must not answer unknown /api/* paths with the SPA."""

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>spa</html>")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    from app import config

    config.get_settings.cache_clear()
    import app.main as main

    main = importlib.reload(main)
    # No `with`: the lifespan would open a database pool.
    yield TestClient(main.app)
    config.get_settings.cache_clear()


@pytest.mark.parametrize(
    "path", ["/api/nope", "/api/nope/deeper", "/api/", "/api", "/api/recipes/x/y/z"]
)
def test_unknown_api_path_is_404_json(client, path):
    r = client.get(path)
    assert r.status_code == 404
    assert "spa" not in r.text


def test_unknown_api_path_404_for_other_methods(client):
    # The catch-all is GET-only, so these were already 405; never 200.
    assert client.post("/api/nope").status_code in (404, 405)


@pytest.mark.parametrize("path", ["/", "/recipe/42", "/pantry", "/apiary", "/apis/x"])
def test_spa_routes_still_serve_index(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "spa" in r.text
