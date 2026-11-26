"""
Task 7: Confidence Score architecture.

Confidence is not "how good is this food" (that's the ranking score)
— it's "how much should you trust this particular score", given how
much supporting data actually existed when it was computed. A food
ranked #1 purely because it's the only candidate with any nutrient
data at all should carry a visibly lower confidence than one ranked
#1 with full bioavailability, interaction, and multi-signal support.

Three components, averaged into an overall figure:

  data_completeness           — fraction of the nutrient priorities
                                 this candidate actually had amount
                                 data for
  signal_strength              — how strong the underlying biomarker
                                 evidence was for the nutrients driving
                                 this recommendation (from
                                 NutrientSignal.strength)
  interaction_data_availability — fraction of relevant nutrients that
                                 had bioavailability/interaction data
                                 available, vs. being scored blind

This is a separate class from both the ranking strategy and the
explainability engine (SRP) so it keeps working unchanged if the
ranking strategy is later replaced by an ML model — a model can
report its own prediction-confidence, but this structural/data-
completeness confidence is still meaningful as a lower bound.
"""
from app.services.nutrition_intelligence.dto import (
    ConfidenceBreakdown,
    FoodCandidate,
    NutrientSignal,
    UserNutritionContext,
)


class ConfidenceScorer:
    def score(
        self,
        candidate: FoodCandidate,
        context: UserNutritionContext,
        signals_by_nutrient: dict,  # UUID -> NutrientSignal
        bioavailability_by_nutrient: dict,  # UUID -> float | None
        interactions_by_nutrient: dict,  # UUID -> list
    ) -> ConfidenceBreakdown:
        priorities = context.nutrient_priorities
        if not priorities:
            return ConfidenceBreakdown(
                overall=0.3, data_completeness=0.0, signal_strength=0.0, interaction_data_availability=0.0
            )

        data_completeness = self._data_completeness(candidate, priorities)
        signal_strength = self._signal_strength(priorities, signals_by_nutrient)
        interaction_availability = self._interaction_data_availability(
            priorities, bioavailability_by_nutrient, interactions_by_nutrient
        )

        overall = (data_completeness + signal_strength + interaction_availability) / 3

        return ConfidenceBreakdown(
            overall=round(overall, 3),
            data_completeness=round(data_completeness, 3),
            signal_strength=round(signal_strength, 3),
            interaction_data_availability=round(interaction_availability, 3),
        )

    @staticmethod
    def _data_completeness(candidate: FoodCandidate, priorities: list) -> float:
        if not priorities:
            return 0.0
        present = sum(1 for p in priorities if p.nutrient_id in candidate.nutrient_amounts)
        return present / len(priorities)

    @staticmethod
    def _signal_strength(priorities: list, signals_by_nutrient: dict[object, "NutrientSignal"]) -> float:
        strengths = []
        for p in priorities:
            signal = signals_by_nutrient.get(p.nutrient_id)
            strengths.append(signal.strength if signal else p.weight)
        return sum(strengths) / len(strengths) if strengths else 0.0

    @staticmethod
    def _interaction_data_availability(priorities: list, bio_by_nutrient: dict, interactions_by_nutrient: dict) -> float:
        if not priorities:
            return 0.0
        scores = []
        for p in priorities:
            has_bio = p.nutrient_id in bio_by_nutrient and bio_by_nutrient[p.nutrient_id] is not None
            has_interactions = bool(interactions_by_nutrient.get(p.nutrient_id))
            scores.append((int(has_bio) + int(has_interactions)) / 2)
        return sum(scores) / len(scores)
