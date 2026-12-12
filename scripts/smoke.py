"""Smoke test: exercise every endpoint against a running API and report timings.

python scripts/smoke.py                       # assumes http://localhost:8000
python scripts/smoke.py --base http://host:8000
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request

FAILS = 0


def call(base: str, path: str, params: dict | None = None, expect: int = 200):
    global FAILS
    url = base + path
    if params:
        pairs: list[tuple[str, str]] = []
        for k, v in params.items():
            if isinstance(v, (list, tuple)):
                pairs.extend((k, str(x)) for x in v)
            else:
                pairs.append((k, str(v)))
        url += "?" + urllib.parse.urlencode(pairs)

    t0 = time.perf_counter()
    try:
        # Dev smoke test: the base URL is the one given on the command line.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(url, timeout=60) as r:
            body = json.load(r)
            code = r.status
    except urllib.error.HTTPError as e:
        code, body = e.code, {}
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL {path}: {e}")
        FAILS += 1
        return {}

    ms = (time.perf_counter() - t0) * 1000
    ok = "ok " if code == expect else "FAIL"
    if code != expect:
        FAILS += 1
    print(
        f"  {ok} {ms:7.0f}ms  {code}  {path}{'?' + urllib.parse.urlencode(params or {}, doseq=True) if params else ''}"
    )
    return body


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    args = ap.parse_args()
    b = args.base.rstrip("/") + "/api"

    print("health")
    h = call(b, "/health")
    if h.get("recipes_approx"):
        print(f"       recipes~{h['recipes_approx']:,} (planner estimate)")

    print("\nfacets")
    f = call(b, "/facets")
    if f:
        print(
            f"       {len(f.get('cuisines', []))} cuisines, "
            f"{len(f.get('courses', []))} courses, "
            f"{f.get('total_recipes', 0):,} recipes"
        )

    print("\nsearch")
    for q in [
        "chicken",
        "chocolate cake",
        "thai curry",
        "pasta garlic",
        "zzzznotathing",
    ]:
        r = call(b, "/search", {"q": q, "limit": 5})
        if r:
            top = r["results"][0]["title"] if r["results"] else "(none)"
            print(f"       total={r['total']:>7,}  top={top[:52]}")

    print("\nsearch: filters")
    call(b, "/search", {"q": "soup", "tag": ["vegetarian"], "max_minutes": 30})
    call(b, "/search", {"tag": ["italian", "main-dish"], "sort": "rating", "limit": 5})
    call(b, "/search", {"sort": "quickest", "max_minutes": 15, "limit": 5})
    call(b, "/search", {"q": "cake", "offset": 240, "limit": 12})

    print("\nrecipe detail")
    r = call(b, "/search", {"q": "lasagna", "limit": 1})
    if r and r.get("results"):
        rid = r["results"][0]["id"]
        d = call(b, f"/recipes/{rid}")
        if d:
            print(
                f"       '{d['title'][:44]}' {len(d['ingredients'])} ing, "
                f"{len(d['instructions'])} steps, {len(d['reviews'])} reviews, "
                f"nutrition={'yes' if d.get('nutrition') else 'no'}"
            )
        call(b, f"/recipes/{rid}/similar")
    call(b, "/recipes/999999999", expect=404)

    print("\npantry")
    for have in (
        ["chicken", "rice", "onion"],
        ["eggs", "flour", "milk", "butter"],
        ["tomato", "basil", "garlic", "pasta"],
    ):
        p = call(b, "/pantry", {"have": have, "max_missing": 3})
        if p and p.get("results"):
            t = p["results"][0]
            print(
                f"       terms={p['matched_terms']} -> {len(p['results'])} hits; "
                f"best '{t['title'][:38]}' missing={t['missing']}"
            )

    print(f"\n{'ALL PASSED' if FAILS == 0 else str(FAILS) + ' FAILURES'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
