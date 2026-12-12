"""TheMealDB adapter -- the public-safe demo source.

Exists mostly to prove the adapter seam: it is an HTTP API rather than a CSV,
carries images (Food.com has none) and real quantities (Food.com has none), and
is ~800 recipes rather than 231k. Enumerated a-z via search.php?f= because the
free test key has no "list everything" endpoint.

Free test key is development-only per themealdb.com/terms_of_use.php. Set
MEALDB_KEY to a supporter key before using this in anything published.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Iterator

from ingredient_parser import normalize_name

from .base import BaseAdapter, CanonicalIngredient, CanonicalRecipe, SourceMeta

API = "https://www.themealdb.com/api/json/v1/{key}/search.php?f={letter}"


class TheMealDBAdapter(BaseAdapter):
    meta = SourceMeta(
        slug="themealdb",
        name="TheMealDB",
        url="https://www.themealdb.com",
        license="Free API, attribution required; supporter key needed to publish",
        commercial_ok=False,  # true only once a supporter key is in use
        attribution_required=True,
        attribution_text="Recipe data from TheMealDB (themealdb.com).",
    )

    def __init__(self, root: str, key: str | None = None) -> None:
        super().__init__(root)
        self.key = key or os.environ.get("MEALDB_KEY", "1")

    def _fetch(self, letter: str) -> list[dict]:
        url = API.format(key=self.key, letter=letter)
        req = urllib.request.Request(url, headers={"User-Agent": "recipe-catalog/0.1"})
        # TheMealDB's fixed https API URL (API above).
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.load(resp)
        return payload.get("meals") or []

    def recipes(self) -> Iterator[CanonicalRecipe]:
        for code in range(ord("a"), ord("z") + 1):
            letter = chr(code)
            try:
                meals = self._fetch(letter)
            except Exception as exc:  # noqa: BLE001 - keep going
                print("  themealdb: letter " + letter + " failed: " + str(exc))
                continue
            for m in meals:
                yield self._to_canonical(m)
            time.sleep(0.4)  # be polite to a free API

    @staticmethod
    def _to_canonical(m: dict) -> CanonicalRecipe:
        ings: list[CanonicalIngredient] = []
        for i in range(1, 21):
            name = (m.get("strIngredient" + str(i)) or "").strip()
            if not name:
                continue
            measure = (m.get("strMeasure" + str(i)) or "").strip()
            raw = (measure + " " + name).strip()
            qty, unit, _ = _parse_measure(measure)
            ings.append(
                CanonicalIngredient(
                    raw_text=raw,
                    qty=qty,
                    unit=unit,
                    name_normalized=normalize_name(name),
                )
            )

        steps = [
            s.strip() for s in (m.get("strInstructions") or "").split("\n") if s.strip()
        ]
        tags = [t.strip() for t in (m.get("strTags") or "").split(",") if t.strip()]
        for key in ("strCategory", "strArea"):
            if m.get(key):
                tags.append(m[key].strip())

        return CanonicalRecipe(
            external_id=m["idMeal"],
            title=(m.get("strMeal") or "").strip(),
            description=None,
            instructions=steps,
            ingredients=ings,
            tags=tags,
            image_url=m.get("strMealThumb"),
        )


def _parse_measure(measure: str):
    from ingredient_parser import parse

    if not measure:
        return None, None, ""
    return parse(measure + " x")
