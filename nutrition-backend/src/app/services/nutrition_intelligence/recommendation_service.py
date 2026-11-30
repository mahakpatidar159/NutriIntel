"""
Recommendation workflow orchestrator — composes every Nutrition
Intelligence Layer piece into the end-to-end flow described in
ARCHITECTURE §"Recommendation workflow":

  BiomarkerInterpreter -> NutrientSignalMapper -> CandidateAssembler
      -> FoodRankingEngine (safety filters + strategy)
      -> ExplainabilityEngine -> ConfidenceScorer -> FoodRecommendation[]

This class contains no scoring, filtering, or classification logic
itself — it only sequences calls to the single-responsibility
services above and shapes their outputs into the final DTO. Every
dependency is injected (constructor), so each stage can be replaced
or mocked independently, and swapping the ranking strategy for an ML
model touches only the `FoodRankingEngine` construction at the
composition root (api/deps.py) — this class is unaffected.
"""
from uuid import UUID

from app.domain.repositories.interaction_repository import InteractionRepository
from app.domain.repositories.nutrient_knowledge_repository import BioavailabilityRepository
from app.domain.repositories.reference_data_repository import UpperLimitRepository
from app.services.nutrition_intelligence.auto_candidates import AutoCandidateSelector
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.candidate_assembler import CandidateAssembler
from app.services.nutrition_intelligence.confidence import ConfidenceScorer
from app.services.nutrition_intelligence.dto import (
    BiomarkerReading,
    ConfidenceBreakdown,
    FoodRecommendation,
    NutrientPriority,
    NutrientSignal,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.explainability import ExplainabilityEngine
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper
from app.services.nutrition_intelligence.ranking.engine import FoodRankingEngine
from app.services.nutrition_intelligence.ranking.safety_filters import UpperLimitSafetyFilter


class NutritionRecommendationService:
    def __init__(
        self,
        biomarker_interpreter: BiomarkerInterpreter,
        nutrient_signal_mapper: NutrientSignalMapper,
        candidate_assembler: CandidateAssembler,
        ranking_engine: FoodRankingEngine,
        explainability_engine: ExplainabilityEngine,
        confidence_scorer: ConfidenceScorer,
        bioavailability_repo: BioavailabilityRepository,
        interaction_repo: InteractionRepository,
        upper_limit_repo: UpperLimitRepository,
        auto_candidate_selector: AutoCandidateSelector | None = None,
    ) -> None:
        self._interpreter = biomarker_interpreter
        self._signal_mapper = nutrient_signal_mapper
        self._candidate_assembler = candidate_assembler
        self._ranking_engine = ranking_engine
        self._explainability_engine = explainability_engine
        self._confidence_scorer = confidence_scorer
        self._bioavailability_repo = bioavailability_repo
        self._interaction_repo = interaction_repo
        self._upper_limit_repo = upper_limit_repo
        self._auto_candidate_selector = auto_candidate_selector

    def recommend_from_biomarkers(
        self,
        readings: list[BiomarkerReading],
        gender: str,
        age_years: int,
        candidate_food_ids: list[UUID],
        context_overrides: UserNutritionContext | None = None,
        top_n: int = 20,
    ) -> list[FoodRecommendation]:
        """
        Full pipeline entry point: raw lab readings in, ranked +
        explained + confidence-scored food recommendations out.
        `context_overrides` lets the caller supply allergies,
        pregnancy status, preferences, etc. on top of what's derived
        from the biomarkers (those fields aren't inferable from labs).
        """
        classifications = self._interpreter.interpret_batch(readings, gender, age_years)
        abnormal = self._interpreter.filter_abnormal(classifications)
        signals = self._signal_mapper.map_to_nutrient_signals(abnormal)

        context = self._build_context(signals, gender, age_years, context_overrides)
        return self._recommend(context, candidate_food_ids, signals, top_n)

    def recommend_with_explicit_priorities(
        self,
        context: UserNutritionContext,
        candidate_food_ids: list[UUID],
        top_n: int = 20,
    ) -> list[FoodRecommendation]:
        """Entry point for callers who already know which nutrients
        to target (e.g. a follow-up query) without re-running
        biomarker interpretation."""
        return self._recommend(context, candidate_food_ids, signals_by_nutrient={}, top_n=top_n)

    def _recommend(
        self,
        context: UserNutritionContext,
        candidate_food_ids: list[UUID],
        signals_by_nutrient: dict | list,
        top_n: int,
    ) -> list[FoodRecommendation]:
        if isinstance(signals_by_nutrient, list):
            signals_by_nutrient = {s.nutrient_id: s for s in signals_by_nutrient}

        if not candidate_food_ids and self._auto_candidate_selector is not None:
            # no foods supplied -> choose meal foods rich in the nutrients this person needs
            candidate_food_ids = self._auto_candidate_selector.select(context.nutrient_priorities)
        candidates = self._candidate_assembler.assemble_by_ids(candidate_food_ids)

        nutrient_ids = [p.nutrient_id for p in context.nutrient_priorities]
        bioavailability_by_nutrient = self._fetch_bioavailability(nutrient_ids)
        interactions_by_nutrient = self._fetch_interactions(nutrient_ids)
        upper_limits_by_nutrient = self._fetch_upper_limits(nutrient_ids, context)

        # The UL caution filter needs per-request data (depends on
        # gender/age), so it's built here and passed as an
        # `additional_filter` for just this call — everything else on
        # the engine is wired once, statelessly, at the composition root.
        ul_filter = UpperLimitSafetyFilter(upper_limits_by_nutrient)
        ranked = self._ranking_engine.rank(
            candidates,
            context,
            bioavailability_by_nutrient,
            interactions_by_nutrient,
            additional_filters=[ul_filter],
        )

        recommendations: list[FoodRecommendation] = []
        for ranked_candidate in ranked[:top_n]:
            if ranked_candidate.excluded:
                continue
            reasons = self._explainability_engine.explain(
                ranked_candidate.score_breakdown.reasons, ranked_candidate.caution_reasons
            )
            confidence = self._confidence_scorer.score(
                ranked_candidate.candidate,
                context,
                signals_by_nutrient,
                bioavailability_by_nutrient,
                interactions_by_nutrient,
            )
            recommendations.append(
                FoodRecommendation(
                    food_id=ranked_candidate.candidate.food_id,
                    food_name=ranked_candidate.candidate.name,
                    score=ranked_candidate.score_breakdown.total_score,
                    reasons=reasons,
                    confidence=confidence,
                )
            )
        return recommendations

    def _build_context(
        self,
        signals: list[NutrientSignal],
        gender: str,
        age_years: int,
        overrides: UserNutritionContext | None,
    ) -> UserNutritionContext:
        priorities = [
            NutrientPriority(
                nutrient_id=s.nutrient_id,
                direction="increase" if s.signal == "deficiency" else "limit",
                weight=s.strength,
            )
            for s in signals
        ]
        base = UserNutritionContext(gender=gender, age_years=age_years, nutrient_priorities=priorities)
        if overrides is None:
            return base
        merged = overrides.model_copy(update={"nutrient_priorities": priorities})
        return merged

    def _fetch_bioavailability(self, nutrient_ids: list[UUID]) -> dict[UUID, float | None]:
        result = {}
        for nutrient_id in nutrient_ids:
            profile = self._bioavailability_repo.get_best_match(nutrient_id, food_category_id=None)
            result[nutrient_id] = float(profile.bioavailability_percent) if profile else None
        return result

    def _fetch_interactions(self, nutrient_ids: list[UUID]) -> dict[UUID, list]:
        from app.services.nutrition_intelligence.interaction_service import InteractionService

        interaction_service = InteractionService(self._interaction_repo)
        return {
            nutrient_id: interaction_service.get_interactions_for_nutrient(nutrient_id)
            for nutrient_id in nutrient_ids
        }

    def _fetch_upper_limits(self, nutrient_ids: list[UUID], context: UserNutritionContext) -> dict[UUID, float]:
        result = {}
        for nutrient_id in nutrient_ids:
            ul = self._upper_limit_repo.get_for_nutrient(nutrient_id, context.gender, context.age_years)
            if ul is not None:
                result[nutrient_id] = float(ul.amount)
        return result
