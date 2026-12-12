"""Parse free-text ingredient lines into (qty, unit, name).

Food.com ships pre-cleaned ingredient names with no amounts, so its adapter
only calls `normalize_name`. The full `parse` path exists for sources that do
carry amounts (Wikibooks, TheMealDB) -- see adapters/wikibooks.py.

Deliberately regex + lexicon rather than an ML model: it is inspectable, has no
runtime dependency, and raw_text is always retained so a bad parse degrades to
"no amount shown" instead of losing data.
"""

from __future__ import annotations

import re
import unicodedata

UNITS = {
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tsp": "tsp",
    "t": "tsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "tbsp": "tbsp",
    "tbs": "tbsp",
    "cup": "cup",
    "cups": "cup",
    "c": "cup",
    "ounce": "oz",
    "ounces": "oz",
    "oz": "oz",
    "pound": "lb",
    "pounds": "lb",
    "lb": "lb",
    "lbs": "lb",
    "gram": "g",
    "grams": "g",
    "g": "g",
    "gr": "g",
    "kilogram": "kg",
    "kilograms": "kg",
    "kg": "kg",
    "milliliter": "ml",
    "milliliters": "ml",
    "ml": "ml",
    "millilitre": "ml",
    "liter": "l",
    "liters": "l",
    "l": "l",
    "litre": "l",
    "pint": "pint",
    "pints": "pint",
    "quart": "quart",
    "quarts": "quart",
    "gallon": "gallon",
    "gallons": "gallon",
    "clove": "clove",
    "cloves": "clove",
    "can": "can",
    "cans": "can",
    "package": "package",
    "packages": "package",
    "pkg": "package",
    "slice": "slice",
    "slices": "slice",
    "pinch": "pinch",
    "dash": "dash",
    "stick": "stick",
    "sticks": "stick",
    "bunch": "bunch",
}

# Unicode vulgar fractions ("½ cup") appear throughout wiki-sourced recipes.
VULGAR = {
    "¼": 0.25,
    "½": 0.5,
    "¾": 0.75,
    "⅓": 1 / 3,
    "⅔": 2 / 3,
    "⅛": 0.125,
    "⅜": 0.375,
    "⅝": 0.625,
    "⅞": 0.875,
}

# Preparation noise stripped from the name so "finely chopped onion" and
# "onion, chopped" collapse to the same pantry key.
PREP = re.compile(
    r"\b(finely|freshly|coarsely|thinly|roughly|lightly|well)?\s*"
    r"(chopped|minced|diced|sliced|grated|shredded|crushed|ground|melted|softened|"
    r"beaten|peeled|seeded|drained|rinsed|cooked|uncooked|raw|fresh|frozen|canned|"
    r"dried|optional|divided|to taste|for garnish|plus more)\b",
    re.IGNORECASE,
)
_QTY = re.compile(r"^\s*(\d+\s+\d+/\d+|\d+/\d+|\d+\.\d+|\d+)")
_PAREN = re.compile(r"\([^)]*\)")


def _to_float(tok: str) -> float | None:
    tok = tok.strip()
    try:
        if " " in tok:  # "1 1/2"
            whole, frac = tok.split(None, 1)
            num, den = frac.split("/")
            return float(whole) + float(num) / float(den)
        if "/" in tok:
            num, den = tok.split("/")
            return float(num) / float(den)
        return float(tok)
    except (ValueError, ZeroDivisionError):
        return None


def normalize_name(name: str) -> str:
    """Collapse an ingredient name to a stable pantry/nutrition join key."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = s.lower()
    s = _PAREN.sub(" ", s)
    s = PREP.sub(" ", s)
    s = re.sub(r"[^a-z0-9\s-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Trailing plural -> singular, cheaply. "tomatoes"->"tomatoe" is wrong but
    # consistent, which is what matters for a join key.
    if s.endswith("ies") and len(s) > 4:
        s = s[:-3] + "y"
    elif s.endswith("es") and len(s) > 4 and s[-3] in "shxz":
        s = s[:-2]
    elif s.endswith("s") and not s.endswith("ss") and len(s) > 3:
        s = s[:-1]
    return s


def parse(line: str) -> tuple[float | None, str | None, str]:
    """'2 tbsp finely chopped parsley' -> (2.0, 'tbsp', 'parsley')."""
    text = line.strip()
    if not text:
        return None, None, ""

    qty: float | None = None
    # Strip "(14.5 ounce)" style sizing before unit detection, otherwise the
    # paren swallows the real unit that follows it ("1 (14.5 oz) can ...").
    rest = _PAREN.sub(" ", text)

    for ch, val in VULGAR.items():
        if ch in rest:
            lead = rest.split(ch)[0].strip()
            qty = (_to_float(lead) or 0) + val if lead.isdigit() else val
            rest = rest.split(ch, 1)[1]
            break

    if qty is None:
        m = _QTY.match(rest)
        if m:
            qty = _to_float(m.group(1))
            rest = rest[m.end() :]

    rest = rest.strip(" -–\t")
    unit: str | None = None
    parts = rest.split(None, 1)
    if parts:
        cand = re.sub(r"[^a-z]", "", parts[0].lower())
        if cand in UNITS:
            unit = UNITS[cand]
            rest = parts[1] if len(parts) > 1 else ""

    rest = rest.lstrip(" of").strip() if rest.lower().startswith("of ") else rest
    return qty, unit, normalize_name(rest) or normalize_name(text)
