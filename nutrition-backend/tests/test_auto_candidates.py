"""AutoCandidateSelector — chooses candidate foods when none are supplied."""
import uuid
from types import SimpleNamespace

from app.services.nutrition_intelligence.auto_candidates import AutoCandidateSelector
from app.services.nutrition_intelligence.dto import NutrientPriority

IRON, CALCIUM = uuid.uuid4(), uuid.uuid4()


def row(name, category):
    food = SimpleNamespace(id=uuid.uuid4(), name=name, category=SimpleNamespace(name=category) if category else None)
    return SimpleNamespace(food=food)


class FakeLookup:
    def __init__(self, by_nutrient):
        self.by_nutrient, self.calls = by_nutrient, []

    def top_foods_for_nutrient(self, nutrient_id, limit=10):
        self.calls.append((nutrient_id, limit))
        return self.by_nutrient.get(nutrient_id, [])


def prio(nid, direction="increase"):
    return NutrientPriority(nutrient_id=nid, direction=direction, weight=0.9)


def test_skips_spices_sugars_and_misc_which_would_dominate_a_raw_content_ranking():
    turmeric, jaggery, toddy = row("Turmeric powder", "Condiments and Spices"), row("Jaggery", "Sugars"), row("Toddy", "Miscellaneous Foods")
    lentil, spinach = row("Lentil dal", "Grain Legumes"), row("Spinach", "Green Leafy Vegetables")
    lookup = FakeLookup({IRON: [turmeric, jaggery, toddy, lentil, spinach]})
    chosen = AutoCandidateSelector(lookup).select([prio(IRON)])
    assert chosen == [lentil.food.id, spinach.food.id]


def test_only_increase_priorities_are_used():
    lookup = FakeLookup({IRON: [row("Lentil", "Grain Legumes")]})
    assert AutoCandidateSelector(lookup).select([prio(IRON, "limit")]) == []
    assert lookup.calls == []


def test_foods_shared_between_nutrients_appear_once():
    shared = row("Spinach", "Green Leafy Vegetables")
    lookup = FakeLookup({IRON: [shared, row("Lentil", "Grain Legumes")], CALCIUM: [shared, row("Ragi", "Cereals and Millets")]})
    chosen = AutoCandidateSelector(lookup).select([prio(IRON), prio(CALCIUM)])
    assert len(chosen) == 3 and len(set(chosen)) == 3


def test_per_nutrient_and_total_caps_are_respected():
    rows = [row(f"food{i}", "Grain Legumes") for i in range(50)]
    assert len(AutoCandidateSelector(FakeLookup({IRON: rows}), per_nutrient=10).select([prio(IRON)])) == 10
    both = {IRON: [row(f"a{i}", "Fruits") for i in range(20)], CALCIUM: [row(f"b{i}", "Fruits") for i in range(20)]}
    assert len(AutoCandidateSelector(FakeLookup(both), per_nutrient=20, max_total=25).select([prio(IRON), prio(CALCIUM)])) == 25


def test_food_without_a_category_is_kept():
    r = row("Mystery food", None)
    assert AutoCandidateSelector(FakeLookup({IRON: [r]})).select([prio(IRON)]) == [r.food.id]


def test_no_priorities_means_no_candidates():
    assert AutoCandidateSelector(FakeLookup({})).select([]) == []
