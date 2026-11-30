"""
Rule-based dietary tags for the IFCT food table.

WHY THIS EXISTS. The Food Ranking Engine's safety filters (allergens,
vegetarian/vegan/eggetarian, ...) work by matching the user's restrictions to
tags attached to each food — but `dietary_tags` / `food_dietary_tags` shipped
EMPTY. Verified live: a vegetarian user was still recommended pork liver,
chicken liver and prawns, and a user with fish/shellfish/nut allergies was
still recommended prawns and almonds. The filters existed but had no data.

HOW TAGS ARE DERIVED. IFCT foods are raw ingredients with a food-group
category and a botanical/zoological name, so tags come from two transparent
signals only: (1) the IFCT category, (2) keywords in the food name (incl.
Latin names, e.g. 'Arachis' = groundnut). Every applied tag records the rule
that produced it (`note`), so a dietitian/allergist can audit and correct it.
No clinical data is invented here.

CONVENTION (matches tests/test_safety_filters_extended.py): a LIFESTYLE tag
named X with presence='contains' means "this food VIOLATES restriction X"
(chicken liver carries `vegetarian`, `eggetarian`, `vegan`). An ALLERGEN tag
named X with presence='contains' means "this food contains allergen X".

LIMITATIONS — read before relying on this for safety:
  * Derived by rule, NOT reviewed by an allergist/dietitian yet.
  * Raw-ingredient table only: no composite dishes, no 'may contain traces'
    or cross-contact, no cooking oils/additives.
  * Allergen rules lean conservative (coconut is tagged tree_nut; an
    ambiguous freshwater seafood item is tagged by name, defaulting to fish).
  * NOT covered (no data, no tags): pregnancy safety, medical
    contraindications, Jain/religious certification. Those filters stay
    inactive until real, cited data is loaded.
"""
import re
from dataclasses import dataclass

LIFESTYLE = "lifestyle"
ALLERGEN = "allergen"

SUPPORTED_LIFESTYLE_RESTRICTIONS = ("vegetarian", "eggetarian", "vegan")
SUPPORTED_ALLERGENS = (
    "fish", "shellfish", "egg", "milk", "peanut", "tree_nut", "sesame", "soy", "gluten", "mustard",
)

MEAT_FISH_CATEGORIES = {
    "Animal Meat", "Poultry", "Marine Fish", "Freshwater Fish and Shellfish",
    "Marine Shellfish", "Marine Mollusks",
}
SHELLFISH_CATEGORIES = {"Marine Shellfish", "Marine Mollusks", "Freshwater Fish and Shellfish"}

_SHELLFISH_NAME = re.compile(r"praw|crab|lobster|shrimp|clam|oyster|squid|octopus|mussel|scallop|cuttlefish|sepia", re.I)
_PEANUT = re.compile(r"\barachis\b|\bground ?nut|\bpeanut", re.I)
_TREE_NUT = re.compile(
    r"\bprunus amygdalus\b|\banacardium\b|\bjuglans\b|\bpist[a-z]+\b|\bpinus\b|\bcorylus\b|\bcarya\b|"
    r"\bmacadamia\b|\bbertholletia\b|\bcocos\b|\balmond|\bcashew|\bwalnut|\bhazelnut|\bpecan|\bpistachio|"
    r"\bpine seed|\bcoconut",
    re.I,
)
_SESAME = re.compile(r"\bsesamum\b|\bgingelly\b|\bsesame\b", re.I)
_SOY = re.compile(r"\bglycine max\b|\bsoya\b|\bsoy(a)?bean", re.I)
_GLUTEN = re.compile(r"\btriticum\b|\bhordeum\b|\bsecale\b|\bwheat\b|\bbarley\b|\brye\b|\bsemolina\b|\bmaida\b", re.I)
_MUSTARD_SEED = re.compile(r"\bmustard seeds?\b", re.I)


@dataclass(frozen=True)
class DerivedTag:
    name: str
    category: str   # 'lifestyle' | 'allergen'
    reason: str     # stored in food_dietary_tags.note for auditability


def derive_tags(food_name: str, category_name: str | None) -> list[DerivedTag]:
    """All tags (presence='contains') the rules assign to one food."""
    cat = category_name or ""
    tags: list[DerivedTag] = []

    def add(name: str, kind: str, reason: str) -> None:
        tags.append(DerivedTag(name, kind, f"rule: {reason}"))

    # ---- lifestyle: which restrictions does this food violate? ----
    if cat in MEAT_FISH_CATEGORIES:
        for restriction in ("vegetarian", "eggetarian", "vegan"):
            add(restriction, LIFESTYLE, f"category '{cat}' is animal flesh")
    elif cat == "Egg and Egg Products":
        add("vegetarian", LIFESTYLE, "category 'Egg and Egg Products' (egg is not vegetarian in the Indian convention)")
        add("vegan", LIFESTYLE, "category 'Egg and Egg Products'")
    elif cat == "Milk and Milk Products":
        add("vegan", LIFESTYLE, "category 'Milk and Milk Products'")

    # ---- allergens ----
    if cat == "Marine Fish":
        add("fish", ALLERGEN, "category 'Marine Fish'")
    elif cat == "Freshwater Fish and Shellfish" and not _SHELLFISH_NAME.search(food_name):
        add("fish", ALLERGEN, "category 'Freshwater Fish and Shellfish', name is not a shellfish")
    if cat in SHELLFISH_CATEGORIES and (cat != "Freshwater Fish and Shellfish" or _SHELLFISH_NAME.search(food_name)):
        add("shellfish", ALLERGEN, f"category '{cat}' / name is a crustacean or mollusc")
    if cat == "Egg and Egg Products":
        add("egg", ALLERGEN, "category 'Egg and Egg Products'")
    if cat == "Milk and Milk Products":
        add("milk", ALLERGEN, "category 'Milk and Milk Products'")
    if _PEANUT.search(food_name):
        add("peanut", ALLERGEN, "name matches groundnut/peanut/Arachis")
    if _TREE_NUT.search(food_name):
        add("tree_nut", ALLERGEN, "name matches a tree nut (conservatively includes coconut)")
    if _SESAME.search(food_name):
        add("sesame", ALLERGEN, "name matches sesame/gingelly/Sesamum")
    if _SOY.search(food_name):
        add("soy", ALLERGEN, "name matches soya/Glycine max")
    if _GLUTEN.search(food_name):
        add("gluten", ALLERGEN, "name matches wheat/barley/rye/semolina/Triticum/Hordeum")
    if _MUSTARD_SEED.search(food_name):
        add("mustard", ALLERGEN, "name matches mustard seeds")

    # de-duplicate by (name, category), keep first reason
    seen, unique = set(), []
    for t in tags:
        if (t.name, t.category) not in seen:
            seen.add((t.name, t.category))
            unique.append(t)
    return unique


ALL_TAG_VOCABULARY: tuple[tuple[str, str, str], ...] = tuple(
    [(n, LIFESTYLE, f"Food violates the '{n}' restriction") for n in SUPPORTED_LIFESTYLE_RESTRICTIONS]
    + [(n, ALLERGEN, f"Food contains the '{n}' allergen") for n in SUPPORTED_ALLERGENS]
)
