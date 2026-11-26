"""
Tests for NutritionRecommendationService (services/nutrition_intelligence/
recommendation_service.py) — the top-level orchestrator that is the
actual "Recommendation Engine" the API calls. This had ZERO test
coverage before Phase 3, despite every other layer it composes
(BiomarkerInterpreter, NutrientSignalMapper, FoodRankingEngine, safety
filters, ExplainabilityEngine, ConfidenceScorer) already having tests.

Deliberately uses the REAL implementations of every collaborator
(BiomarkerInterpreter, NutrientSignalMapper, FoodRankingEngine +
real safety filters + RuleBasedRankingStrategy, ExplainabilityEngine,
ConfidenceScorer) wired against fake repositories — this is what
proves the orchestrator wires them correctly together, which a test
against mocked collaborators could not: mocking every collaborator
would only prove the orchestrator calls mocks, not that the real
pieces compose as designed. Per the project owner's Phase 3
instruction, no logic from any of those layers is reimplemented here.

STATIC VERIFICATION ONLY — see HANDOFF.md §8. Never executed in this
sandbox. Verified via py_compile, manual signature tracing against
every constructor/method this test calls, and the AST-based
undefined-name / ABC-completeness scripts described in HANDOFF.md.
"""
import uuid

import pytest

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.domain.repositories.dietary_tag_repository import DietaryTagRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.interaction_repository import InteractionRepository
from app.domain.repositories.nutrient_knowledge_repository import BioavailabilityRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository, UpperLimitRepository
from app.services.biomarker_service import BiomarkerService
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.candidate_assembler import CandidateAssembler
from app.services.nutrition_intelligence.confidence import ConfidenceScorer
from app.services.nutrition_intelligence.dto import (
    BiomarkerReading,
    DietaryTagInfo,
    NutrientPriority,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.explainability import ExplainabilityEngine
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper
from app.services.nutrition_intelligence.ranking.engine import FoodRankingEngine
from app.services.nutrition_intelligence.ranking.rule_based_strategy import RuleBasedRankingStrategy
from app.services.nutrition_intelligence.ranking.safety_filters import (
    AllergenSafetyFilter,
    LifestyleRestrictionFilter,
    MedicalContraindicationFilter,
    PregnancySafetyFilter,
    ReligiousRestrictionFilter,
)
from app.services.nutrition_intelligence.recommendation_service import NutritionRecommendationService

# --- Minimal fakes for every repository the orchestrator touches ---


class _Biomarker:
    def __init__(self, id_, name, unit):
        self.id = id_
        self.name = name
        self.unit = unit


class _ReferenceRange:
    def __init__(self, low, high, severely_low=None):
        self.low_threshold = low
        self.high_threshold = high
        self.severely_low_threshold = severely_low


class FakeBiomarkerRepo(BiomarkerRepository):
    def add(self, biomarker):  # only the Biomarker Catalog importer calls add()
        raise NotImplementedError

    def __init__(self, biomarkers, ranges):
        self._by_id = {b.id: b for b in biomarkers}
        self._ranges = ranges

    def get_by_id(self, biomarker_id):
        return self._by_id.get(biomarker_id)

    def get_by_name(self, name):
        return next((b for b in self._by_id.values() if b.name == name), None)

    def list_all(self):
        return list(self._by_id.values())

    def get_reference_range(self, biomarker_id, gender, age_years):
        return self._ranges.get(biomarker_id)

    def add_reference_range(self, reference_range):
        self._ranges[reference_range.biomarker_id] = reference_range
        return reference_range


class _Nutrient:
    def __init__(self, name):
        self.name = name


class _Mapping:
    def __init__(self, nutrient_id, nutrient_name, direction, strength):
        self.nutrient_id = nutrient_id
        self.nutrient = _Nutrient(nutrient_name)
        self.direction = direction
        self.inference_strength = strength


class FakeMappingRepo(BiomarkerNutrientMappingRepository):
    def __init__(self, mappings_by_biomarker):
        self._by_biomarker = mappings_by_biomarker

    def get_nutrients_for_biomarker(self, biomarker_id):
        return self._by_biomarker.get(biomarker_id, [])

    def get_biomarkers_for_nutrient(self, nutrient_id):
        return []

    def add(self, mapping):
        return mapping


class _Food:
    def __init__(self, id_, name, category_id=None):
        self.id = id_
        self.name = name
        self.category_id = category_id


class FakeFoodRepo(FoodRepository):
    def __init__(self, foods):
        self._by_id = {f.id: f for f in foods}

    def get_by_id(self, food_id):
        return self._by_id.get(food_id)

    def get_by_source_ref(self, source, source_ref_id):
        return None

    def get_by_name(self, name):
        return next((f for f in self._by_id.values() if f.name == name), None)

    def search_by_name(self, query, limit=20, offset=0):
        return []

    def list_by_category(self, category_id, limit=20, offset=0):
        return []

    def add(self, food):
        return food

    def update(self, food):
        return food

    def delete(self, food_id):
        return None


class _FoodNutrientLink:
    def __init__(self, nutrient_id, amount_per_100g):
        self.nutrient_id = nutrient_id
        self.amount_per_100g = amount_per_100g


class FakeFoodNutrientRepo(FoodNutrientRepository):
    def __init__(self, links_by_food):
        self._links_by_food = links_by_food

    def upsert(self, food_nutrient):
        return food_nutrient

    def list_for_food(self, food_id):
        return self._links_by_food.get(food_id, [])


class FakeDietaryTagRepo(DietaryTagRepository):
    def __init__(self, tags_by_food=None):
        self._tags_by_food = tags_by_food or {}

    def get_tags_for_food(self, food_id):
        return self._tags_by_food.get(food_id, [])

    def get_tags_for_foods(self, food_ids):
        return {fid: self._tags_by_food.get(fid, []) for fid in food_ids}


class _FoodDietaryTagFixture:
    """Matches the shape CandidateAssembler reads: `.tag.name`,
    `.tag.category`, `.presence` — see candidate_assembler.py."""
    def __init__(self, tag_name, tag_category, presence):
        self.tag = DietaryTagInfo(name=tag_name, category=tag_category, presence=presence)
        self.presence = presence


class FakeBioavailabilityRepo(BioavailabilityRepository):
    def __init__(self, by_nutrient=None):
        self._by_nutrient = by_nutrient or {}

    def get_profiles_for_nutrient(self, nutrient_id):
        return []

    def get_best_match(self, nutrient_id, food_category_id):
        return self._by_nutrient.get(nutrient_id)


class FakeInteractionRepo(InteractionRepository):
    def __init__(self, by_nutrient=None):
        self._by_nutrient = by_nutrient or {}

    def get_interactions_for_nutrient(self, nutrient_id):
        return self._by_nutrient.get(nutrient_id, [])

    def get_interaction_between(self, nutrient_id, other_nutrient_id):
        return None

    def add(self, interaction):
        return interaction


class FakeUpperLimitRepo(UpperLimitRepository):
    def __init__(self, by_nutrient=None):
        self._by_nutrient = by_nutrient or {}

    def get_for_nutrient(self, nutrient_id, gender, age_years):
        return self._by_nutrient.get(nutrient_id)

    def add(self, ul):
        return ul


def _build_service(
    biomarkers, ranges, mappings_by_biomarker, foods, links_by_food, tags_by_food=None,
    bioavailability_by_nutrient=None, interactions_by_nutrient=None, upper_limits_by_nutrient=None,
):
    biomarker_repo = FakeBiomarkerRepo(biomarkers, ranges)
    interpreter = BiomarkerInterpreter(BiomarkerService(biomarker_repo))
    signal_mapper = NutrientSignalMapper(FakeMappingRepo(mappings_by_biomarker))
    candidate_assembler = CandidateAssembler(
        FakeFoodRepo(foods), FakeFoodNutrientRepo(links_by_food), FakeDietaryTagRepo(tags_by_food)
    )
    ranking_engine = FoodRankingEngine(
        safety_filters=[
            AllergenSafetyFilter(),
            ReligiousRestrictionFilter(),
            LifestyleRestrictionFilter(),
            PregnancySafetyFilter(),
            MedicalContraindicationFilter(),
        ],
        ranking_strategy=RuleBasedRankingStrategy(),
    )
    return NutritionRecommendationService(
        biomarker_interpreter=interpreter,
        nutrient_signal_mapper=signal_mapper,
        candidate_assembler=candidate_assembler,
        ranking_engine=ranking_engine,
        explainability_engine=ExplainabilityEngine(),
        confidence_scorer=ConfidenceScorer(),
        bioavailability_repo=FakeBioavailabilityRepo(bioavailability_by_nutrient),
        interaction_repo=FakeInteractionRepo(interactions_by_nutrient),
        upper_limit_repo=FakeUpperLimitRepo(upper_limits_by_nutrient),
    )


class _BioProfile:
    def __init__(self, pct):
        self.bioavailability_percent = pct


def test_recommend_from_biomarkers_end_to_end_ranks_iron_rich_food_first():
    """A low-ferritin reading should flow all the way through:
    classification -> Iron deficiency signal -> nutrient priority ->
    Spinach (has iron) outranks Rice (doesn't) -> both come back with
    reasons and confidence."""
    ferritin_id = uuid.uuid4()
    iron_id = uuid.uuid4()
    spinach_id, rice_id = uuid.uuid4(), uuid.uuid4()

    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    service = _build_service(
        biomarkers=[ferritin],
        ranges={ferritin_id: _ReferenceRange(low=20, high=250)},
        mappings_by_biomarker={
            ferritin_id: [_Mapping(iron_id, "Iron", "low_indicates_deficiency", 0.9)]
        },
        foods=[_Food(spinach_id, "Spinach"), _Food(rice_id, "Rice")],
        links_by_food={
            spinach_id: [_FoodNutrientLink(iron_id, 2.7)],
            rice_id: [],
        },
    )

    recommendations = service.recommend_from_biomarkers(
        readings=[BiomarkerReading(biomarker_id=ferritin_id, value=10)],
        gender="female", age_years=30,
        candidate_food_ids=[spinach_id, rice_id],
    )

    assert len(recommendations) == 2
    assert recommendations[0].food_name == "Spinach"
    assert recommendations[0].score > recommendations[1].score
    assert any(r.nutrient_id == iron_id for r in recommendations[0].reasons)
    assert 0.0 <= recommendations[0].confidence.overall <= 1.0


def test_recommend_from_biomarkers_normal_reading_produces_no_priorities_but_still_returns_candidates():
    ferritin_id = uuid.uuid4()
    food_id = uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    service = _build_service(
        biomarkers=[ferritin],
        ranges={ferritin_id: _ReferenceRange(low=20, high=250)},
        mappings_by_biomarker={},
        foods=[_Food(food_id, "Bread")],
        links_by_food={food_id: []},
    )

    recommendations = service.recommend_from_biomarkers(
        readings=[BiomarkerReading(biomarker_id=ferritin_id, value=100)],  # within range -> normal
        gender="female", age_years=30,
        candidate_food_ids=[food_id],
    )

    assert len(recommendations) == 1
    assert recommendations[0].score == pytest.approx(0.0)
    # No priorities -> confidence falls back to the "no priorities" floor
    assert recommendations[0].confidence.overall == pytest.approx(0.3)


def test_recommend_from_biomarkers_excludes_allergen_and_only_returns_safe_foods():
    ferritin_id = uuid.uuid4()
    iron_id = uuid.uuid4()
    spinach_id, peanut_id = uuid.uuid4(), uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")

    service = _build_service(
        biomarkers=[ferritin],
        ranges={ferritin_id: _ReferenceRange(low=20, high=250)},
        mappings_by_biomarker={ferritin_id: [_Mapping(iron_id, "Iron", "low_indicates_deficiency", 0.9)]},
        foods=[_Food(spinach_id, "Spinach"), _Food(peanut_id, "Peanut Butter")],
        links_by_food={
            spinach_id: [_FoodNutrientLink(iron_id, 2.7)],
            peanut_id: [_FoodNutrientLink(iron_id, 1.9)],
        },
        tags_by_food={
            peanut_id: [_FoodDietaryTagFixture("peanut", "allergen", "contains")],
        },
    )

    recommendations = service.recommend_from_biomarkers(
        readings=[BiomarkerReading(biomarker_id=ferritin_id, value=10)],
        gender="female", age_years=30,
        candidate_food_ids=[spinach_id, peanut_id],
        context_overrides=UserNutritionContext(gender="female", age_years=30, allergen_tags=["peanut"]),
    )

    names = {r.food_name for r in recommendations}
    assert names == {"Spinach"}  # Peanut Butter excluded, never appears in output


def test_recommend_with_explicit_priorities_skips_biomarker_interpretation():
    iron_id = uuid.uuid4()
    spinach_id = uuid.uuid4()
    service = _build_service(
        biomarkers=[], ranges={}, mappings_by_biomarker={},
        foods=[_Food(spinach_id, "Spinach")],
        links_by_food={spinach_id: [_FoodNutrientLink(iron_id, 2.7)]},
    )
    context = UserNutritionContext(
        gender="male", age_years=40,
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.8)],
    )

    recommendations = service.recommend_with_explicit_priorities(
        context=context, candidate_food_ids=[spinach_id]
    )

    assert len(recommendations) == 1
    assert recommendations[0].food_name == "Spinach"
    assert recommendations[0].score > 0


def test_recommend_respects_top_n():
    iron_id = uuid.uuid4()
    food_ids = [uuid.uuid4() for _ in range(5)]
    service = _build_service(
        biomarkers=[], ranges={}, mappings_by_biomarker={},
        foods=[_Food(fid, f"Food {i}") for i, fid in enumerate(food_ids)],
        links_by_food={fid: [_FoodNutrientLink(iron_id, 1.0)] for fid in food_ids},
    )
    context = UserNutritionContext(
        gender="male", age_years=40,
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.5)],
    )

    recommendations = service.recommend_with_explicit_priorities(
        context=context, candidate_food_ids=food_ids, top_n=2
    )
    assert len(recommendations) == 2


def test_bioavailability_and_interactions_are_fetched_and_flow_into_confidence():
    iron_id = uuid.uuid4()
    spinach_id = uuid.uuid4()
    service = _build_service(
        biomarkers=[], ranges={}, mappings_by_biomarker={},
        foods=[_Food(spinach_id, "Spinach")],
        links_by_food={spinach_id: [_FoodNutrientLink(iron_id, 2.7)]},
        bioavailability_by_nutrient={iron_id: _BioProfile(15.0)},
    )
    context_with_data = UserNutritionContext(
        gender="female", age_years=30,
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.9)],
    )
    with_bio = service.recommend_with_explicit_priorities(context_with_data, [spinach_id])[0]

    service_no_bio = _build_service(
        biomarkers=[], ranges={}, mappings_by_biomarker={},
        foods=[_Food(spinach_id, "Spinach")],
        links_by_food={spinach_id: [_FoodNutrientLink(iron_id, 2.7)]},
    )
    without_bio = service_no_bio.recommend_with_explicit_priorities(context_with_data, [spinach_id])[0]

    assert with_bio.score > without_bio.score
    assert with_bio.confidence.interaction_data_availability > without_bio.confidence.interaction_data_availability
