"""A smoke test of the API without a database: /api/search, /api/pantry and
the path-traversal case on the SPA catch-all.

The database is replaced by a recording cursor, so these check what the
routers *do* with a request (validation, normalisation, the SQL they build and
that its placeholders line up with its parameters), not what Postgres returns.
The queries' real behaviour is covered by scripts/smoke.py and scripts/smoke.sh
against a live stack.

Test viewpoints (see the Test viewpoints note): V-01 normal, V-02 empty and
boundary, V-03 bad input, V-14 config (PUBLIC_ONLY, STATIC_DIR).
"""

import importlib

import pytest
from app import config
from app.routers import pantry, search
from fastapi.testclient import TestClient


class FakeCursor:
    """Stands in for the psycopg cursor: records every statement, replays rows."""

    def __init__(self, count=0, rows=()):
        self.count = count
        self.rows = list(rows)
        self.calls: list[tuple[str, list]] = []

    def execute(self, sql, params=None):
        self.calls.append((sql, list(params or [])))

    def fetchone(self):
        return {"n": self.count}

    def fetchall(self):
        return self.rows


def card(**over):
    base = {
        "id": 1,
        "title": "Garlic chicken",
        "source": "foodcom",
        "tags": ["main-dish"],
        "review_count": 3,
        "rank": 0.5,
    }
    return base | over


@pytest.fixture
def make_client(monkeypatch):
    """A client over the real app whose routers use a FakeCursor."""

    def build(cur, public_only=False, static_dir=None):
        monkeypatch.setenv("PUBLIC_ONLY", "true" if public_only else "false")
        monkeypatch.setenv("STATIC_DIR", str(static_dir or "/nonexistent-static"))
        config.get_settings.cache_clear()
        from contextlib import contextmanager

        @contextmanager
        def fake_cursor():
            yield cur

        for mod in (search, pantry):
            monkeypatch.setattr(mod, "cursor", fake_cursor)
        from app import main

        main = importlib.reload(main)
        # No `with`: the lifespan would open a real connection pool.
        return TestClient(main.app)

    yield build
    config.get_settings.cache_clear()
    # Leave app.main as the default configuration for later tests.
    monkeypatch.undo()
    from app import main

    importlib.reload(main)


def placeholders(sql: str) -> int:
    return sql.count("%s")


# --- search -----------------------------------------------------------------


def test_search_returns_the_cards_and_drops_the_rank(make_client):
    cur = FakeCursor(count=1, rows=[card()])
    r = make_client(cur).get("/api/search", params={"q": "chicken"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["results"][0]["title"] == "Garlic chicken"
    assert "rank" not in body["results"][0]
    assert body["truncated"] is False


def test_search_sql_placeholders_match_its_parameters(make_client):
    cur = FakeCursor()
    make_client(cur).get(
        "/api/search",
        params={
            "q": "soup",
            "tags": ["vegetarian", "italian"],
            "max_minutes": 30,
            "min_rating": 4,
            "max_ingredients": 8,
            "source": "foodcom",
            "limit": 5,
        },
    )
    assert len(cur.calls) == 2  # the count, then the page
    for sql, params in cur.calls:
        assert placeholders(sql) == len(params), sql


def test_user_text_only_ever_travels_as_a_parameter(make_client):
    hostile = "x'; DROP TABLE recipe; --"
    cur = FakeCursor()
    r = make_client(cur).get(
        "/api/search", params={"q": hostile, "source": hostile, "tags": hostile}
    )
    assert r.status_code == 200
    for sql, params in cur.calls:
        assert "DROP TABLE" not in sql
        assert hostile in params or [hostile] in params


def test_unknown_sort_falls_back_to_relevance(make_client):
    cur = FakeCursor()
    r = make_client(cur).get("/api/search", params={"q": "a", "sort": "1; DROP"})
    assert r.status_code == 200
    assert "DROP" not in cur.calls[-1][0]


def test_no_query_sorts_by_popularity_not_rank(make_client):
    cur = FakeCursor()
    make_client(cur).get("/api/search")
    assert "review_count DESC" in cur.calls[-1][0]
    assert "ts_rank_cd" not in cur.calls[-1][0]


def test_a_broad_relevance_search_says_it_was_approximated(make_client):
    cur = FakeCursor(count=search.RANK_POOL + 1, rows=[card()])
    body = make_client(cur).get("/api/search", params={"q": "chicken"}).json()
    assert body["truncated"] is True


def test_a_narrow_search_is_exact(make_client):
    cur = FakeCursor(count=search.RANK_POOL, rows=[card()])
    body = make_client(cur).get("/api/search", params={"q": "chicken"}).json()
    assert body["truncated"] is False


def test_offset_is_capped(make_client):
    cur = FakeCursor()
    body = make_client(cur).get("/api/search", params={"offset": 10**9}).json()
    assert body["offset"] == config.Settings().max_offset
    assert cur.calls[-1][1][-1] == config.Settings().max_offset


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"max_minutes": 0},
        {"min_rating": 5.5},
        {"limit": "many"},
    ],
)
def test_out_of_range_search_parameters_are_422(make_client, params):
    cur = FakeCursor()
    assert make_client(cur).get("/api/search", params=params).status_code == 422
    assert cur.calls == []  # rejected before touching the database


def test_public_only_restricts_every_query_to_commercial_sources(make_client):
    cur = FakeCursor()
    make_client(cur, public_only=True).get("/api/search", params={"q": "a"})
    assert all("commercial_ok" in sql for sql, _ in cur.calls)

    cur = FakeCursor()
    make_client(cur, public_only=False).get("/api/search", params={"q": "a"})
    assert all("commercial_ok" not in sql for sql, _ in cur.calls)


# --- pantry -----------------------------------------------------------------


def pantry_card(**over):
    return card(matched=2, missing=1, missing_names=["flour"]) | over


def test_pantry_normalises_and_dedups_terms(make_client):
    cur = FakeCursor(rows=[pantry_card()])
    r = make_client(cur).get(
        "/api/pantry", params={"have": ["Chicken, chopped Onions", "chicken"]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["matched_terms"] == ["chicken", "onion"]
    assert body["results"][0]["missing_names"] == ["flour"]


def test_pantry_ignores_staples_unless_told_not_to(make_client):
    cur = FakeCursor()
    body = (
        make_client(cur)
        .get("/api/pantry", params={"have": ["salt", "sugar", "rice"]})
        .json()
    )
    assert body["matched_terms"] == ["rice"]

    body = (
        make_client(FakeCursor())
        .get(
            "/api/pantry",
            params={"have": ["salt", "rice"], "ignore_staples": "false"},
        )
        .json()
    )
    assert body["matched_terms"] == ["rice", "salt"]


def test_pantry_with_only_staples_skips_the_database(make_client):
    cur = FakeCursor()
    r = make_client(cur).get("/api/pantry", params={"have": ["salt, water", " "]})
    assert r.status_code == 200
    assert r.json()["results"] == []
    assert r.json()["matched_terms"] == []
    assert cur.calls == []


def test_pantry_sql_placeholders_match_its_parameters(make_client):
    cur = FakeCursor()
    make_client(cur).get(
        "/api/pantry",
        params={
            "have": ["chicken", "rice"],
            "max_minutes": 30,
            "max_missing": 2,
            "min_matched": 2,
            "limit": 10,
        },
    )
    ((sql, params),) = cur.calls
    assert placeholders(sql) == len(params)
    assert params[0] == ["chicken", "rice"]  # word tokens, matched by equality
    assert params[-2:] == [2, 10]  # max_missing, limit


def test_pantry_matches_on_words_of_multi_word_names(make_client):
    cur = FakeCursor()
    make_client(cur).get("/api/pantry", params={"have": ["soy sauce"]})
    assert cur.calls[0][1][0] == ["sauce", "soy"]


def test_pantry_requires_something_to_have(make_client):
    assert make_client(FakeCursor()).get("/api/pantry").status_code == 422


@pytest.mark.parametrize(
    "params",
    [{"max_missing": -1}, {"max_missing": 21}, {"min_matched": 0}, {"limit": 101}],
)
def test_out_of_range_pantry_parameters_are_422(make_client, params):
    r = make_client(FakeCursor()).get("/api/pantry", params={"have": "rice"} | params)
    assert r.status_code == 422


def test_pantry_public_only(make_client):
    cur = FakeCursor()
    make_client(cur, public_only=True).get("/api/pantry", params={"have": "rice"})
    assert "commercial_ok" in cur.calls[0][0]


# --- the SPA catch-all and path traversal ------------------------------------


@pytest.fixture
def spa(make_client, tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>the app</html>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("OUTSIDE-THE-STATIC-DIR")
    return make_client(FakeCursor(), static_dir=static)


def test_spa_serves_the_index_and_falls_back_to_it_for_client_routes(spa):
    assert "the app" in spa.get("/").text
    assert "the app" in spa.get("/recipe/123").text


def test_spa_serves_a_real_file_inside_the_static_dir(spa):
    assert spa.get("/assets/app.js").text == "console.log(1)"
    assert "the app" in spa.get("/index.html").text


@pytest.mark.xfail(
    strict=False,
    reason="SEC-01, live bug: the catch-all serves any file the app can read "
    "(api/app/main.py spa()). Fix: resolve the path, require it under "
    "static_dir, else return index.html. Fixed on branch RCP-2 (not in this base); drop this marker once it merges.",
)
@pytest.mark.parametrize(
    "path",
    [
        "/..%2fsecret.txt",
        "/%2e%2e/secret.txt",
        "/%2fetc%2fhostname",  # an absolute path replaces the base in pathlib
    ],
)
def test_spa_never_serves_a_file_outside_the_static_dir(spa, path):
    r = spa.get(path)
    assert "OUTSIDE-THE-STATIC-DIR" not in r.text
    assert "the app" in r.text  # the safe answer is the index page
