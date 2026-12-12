"""The ingredient normaliser is the join key for pantry search and nutrition,
so the same ingredient written two ways must land on the same key."""

from datetime import date

from adapters.foodcom import _d, _lit
from ingredient_parser import normalize_name, parse


def test_prep_words_and_order_collapse_to_one_key():
    assert normalize_name("finely chopped onion") == "onion"
    assert normalize_name("Onion, chopped") == "onion"
    assert normalize_name("onions (about 2 large)") == "onion"


def test_accents_are_folded():
    assert normalize_name("Jalapeño") == "jalapeno"


def test_plurals_become_singular():
    assert normalize_name("cherries") == "cherry"
    assert normalize_name("boxes") == "box"
    assert normalize_name("carrots") == "carrot"
    assert normalize_name("glass") == "glass"  # -ss is not a plural


def test_parse_reads_amount_unit_and_name():
    assert parse("2 tbsp finely chopped parsley") == (2.0, "tbsp", "parsley")
    assert parse("1 1/2 cups flour") == (1.5, "cup", "flour")
    assert parse("3/4 teaspoon salt") == (0.75, "tsp", "salt")


def test_parse_vulgar_fractions():
    assert parse("½ cup sugar") == (0.5, "cup", "sugar")
    assert parse("1½ cups milk") == (1.5, "cup", "milk")


def test_parse_skips_can_sizes_in_parentheses():
    qty, unit, _ = parse("1 (14.5 oz) can tomatoes")
    assert (qty, unit) == (1.0, "can")


def test_parse_without_amount_keeps_the_name():
    assert parse("salt") == (None, None, "salt")
    assert parse("") == (None, None, "")


def test_foodcom_list_cells():
    assert _lit("['a', 'b']") == ["a", "b"]
    assert _lit("") == []
    assert _lit("not a list") == []
    assert _lit("{'a': 1}") == []


def test_foodcom_dates():
    assert _d("2009-05-01") == date(2009, 5, 1)
    assert _d("") is None
    assert _d("05/01/2009") is None
