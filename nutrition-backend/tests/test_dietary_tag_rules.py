"""Rules that turn IFCT category + name into safety tags (see rules.py docstring)."""
import pytest

from app.infrastructure.ingestion.dietary_tags.rules import (
    ALL_TAG_VOCABULARY, SUPPORTED_ALLERGENS, SUPPORTED_LIFESTYLE_RESTRICTIONS, derive_tags,
)


def names(food, category, kind=None):
    return {t.name for t in derive_tags(food, category) if kind is None or t.category == kind}


@pytest.mark.parametrize("food,category", [
    ("Pork, liver", "Animal Meat"),
    ("Poultry, chicken, liver", "Poultry"),
    ("Rohu (Labeo rohita)", "Freshwater Fish and Shellfish"),
    ("Prawns, small (Macrobrachium sp.)", "Marine Shellfish"),
    ("Squid, black (Loligo sp.)", "Marine Mollusks"),
])
def test_animal_flesh_violates_every_meat_free_restriction(food, category):
    assert names(food, category, "lifestyle") == {"vegetarian", "eggetarian", "vegan"}


def test_egg_is_not_vegetarian_but_is_eggetarian():
    assert names("Egg, poultry, whole, boiled", "Egg and Egg Products", "lifestyle") == {"vegetarian", "vegan"}


def test_milk_only_violates_vegan():
    assert names("Milk, whole, Cow", "Milk and Milk Products", "lifestyle") == {"vegan"}
    assert "milk" in names("Milk, whole, Cow", "Milk and Milk Products", "allergen")


@pytest.mark.parametrize("food,category", [
    ("Lentil dal (Lens culinaris)", "Grain Legumes"),
    ("Ragi (Eleusine coracana)", "Cereals and Millets"),
    ("Spinach (Spinacia oleracea)", "Green Leafy Vegetables"),
])
def test_plant_foods_carry_no_lifestyle_tags(food, category):
    assert names(food, category, "lifestyle") == set()


def test_freshwater_category_splits_fish_from_shellfish_by_name():
    assert names("Rohu (Labeo rohita)", "Freshwater Fish and Shellfish", "allergen") == {"fish"}
    assert names("Prawns, big (Macrobrachium rosenbergii)", "Freshwater Fish and Shellfish", "allergen") == {"shellfish"}
    assert names("Crab (Pachygrapsus sp.)", "Freshwater Fish and Shellfish", "allergen") == {"shellfish"}
    # a misspelling that really exists in the IFCT data
    assert names("Tiger praw n s (Macrobrachium sp.)", "Freshwater Fish and Shellfish", "allergen") == {"shellfish"}


def test_mollusks_count_as_shellfish_allergen():
    assert names("Oyster (Crassostrea sp.)", "Marine Mollusks", "allergen") == {"shellfish"}


@pytest.mark.parametrize("food,expected", [
    ("Ground nut (Arachis hypogea)", {"peanut"}),
    ("Almond (Prunus amygdalus)", {"tree_nut"}),
    ("Cashew nut (Anacardium occidentale)", {"tree_nut"}),
    ("Walnut (Juglans regia)", {"tree_nut"}),
    ("Pistachio nuts (Pistacla vera)", {"tree_nut"}),      # the IFCT's own typo
    ("Coconut, kernel, fresh (Cocos nucifera)", {"tree_nut"}),  # conservative
    ("Gingelly seeds, white (Sesamum indicum)", {"sesame"}),
    ("Soya bean, brown (Glycine max)", {"soy"}),
    ("Wheat flour, atta (Triticum aestivum)", {"gluten"}),
    ("Barley (Hordeum vulgare)", {"gluten"}),
    ("Mustard seeds (Brassica juncea)", {"mustard"}),
])
def test_allergen_name_rules(food, expected):
    assert names(food, "Nuts and Oil Seeds", "allergen") >= expected


@pytest.mark.parametrize("food,category", [
    ("Sunflower seeds (Helianthus annuus)", "Nuts and Oil Seeds"),
    ("Arecanut, dried, brown (Areca catechu)", "Nuts and Oil Seeds"),
    ("Rice, raw, milled (Oryza sativa)", "Cereals and Millets"),
    ("Mustard greens (Brassica juncea)", "Green Leafy Vegetables"),
])
def test_no_false_allergens_on_unrelated_foods(food, category):
    assert names(food, category, "allergen") == set()


def test_unknown_or_missing_category_does_not_crash_or_overtag():
    assert derive_tags("Mystery food", None) == []


def test_every_derived_tag_is_in_the_published_vocabulary_and_has_a_reason():
    vocab = {(n, k) for n, k, _ in ALL_TAG_VOCABULARY}
    samples = [("Pork, liver", "Animal Meat"), ("Prawns, big (Macrobrachium)", "Freshwater Fish and Shellfish"),
               ("Egg, duck, whole, raw", "Egg and Egg Products"), ("Almond (Prunus amygdalus)", "Nuts and Oil Seeds"),
               ("Wheat, bulgur (Triticum aestivum)", "Cereals and Millets")]
    for food, category in samples:
        for tag in derive_tags(food, category):
            assert (tag.name, tag.category) in vocab
            assert tag.reason.startswith("rule: ")


def test_supported_lists_match_the_vocabulary():
    assert {n for n, k, _ in ALL_TAG_VOCABULARY if k == "lifestyle"} == set(SUPPORTED_LIFESTYLE_RESTRICTIONS)
    assert {n for n, k, _ in ALL_TAG_VOCABULARY if k == "allergen"} == set(SUPPORTED_ALLERGENS)
