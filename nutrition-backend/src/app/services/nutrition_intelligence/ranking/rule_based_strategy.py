"""
Default FoodRankingStrategy implementation: deterministic, explainable
rule-based scoring. Combines four weighted components:

  1. Nutrient match   — does this food supply the nutrients the user
                         needs more/less of, and by how much?
  2. Bioavailability   — is that nutrient in a well-absorbed form?
  3. Interactions      — does anything about this food's other
                         nutrients help or hurt absorption of the
                         targeted nutrient?
  4. Preference        — explicit like/dislike signal.

This is intentionally simple, fully deterministic, and produces one
RecommendationReason per contributing factor — exactly the properties
an ML-based strategy would trade away for accuracy. Swapping this
class for `MLRankingStrategy` later (same `FoodRankingStrategy`
interface) is the designed extension point; nothing else in the
pipeline needs to change.
"""
from app.services.nutrition_intelligence.dto import (
    FoodCandidate,
    FoodScoreBreakdown,
    ReasonType,
    RecommendationReason,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.ranking.ports import FoodRankingStrategy

# Component weights. Kept as named constants (not magic numbers
# scattered through the method) so they're the one place to retune,
# and so a future config-driven or ML strategy has an obvious
# baseline to compare against.
WEIGHT_NUTRIENT_MATCH = 0.5
WEIGHT_BIOAVAILABILITY = 0.2
WEIGHT_INTERACTION = 0.2
WEIGHT_PREFERENCE = 0.1


class RuleBasedRankingStrategy(FoodRankingStrategy):
    def score(
        self,
        candidate: FoodCandidate,
        context: UserNutritionContext,
        bioavailability_by_nutrient: dict,
        interactions_by_nutrient: dict,
    ) -> FoodScoreBreakdown:
        reasons: list[RecommendationReason] = []

        nutrient_match_score, nutrient_reasons = self._score_nutrient_match(candidate, context)
        reasons.extend(nutrient_reasons)

        bioavailability_score, bio_reasons = self._score_bioavailability(
            candidate, context, bioavailability_by_nutrient
        )
        reasons.extend(bio_reasons)

        interaction_score, interaction_reasons = self._score_interactions(
            candidate, context, interactions_by_nutrient
        )
        reasons.extend(interaction_reasons)

        preference_score, preference_reasons = self._score_preference(candidate, context)
        reasons.extend(preference_reasons)

        total = (
            nutrient_match_score * WEIGHT_NUTRIENT_MATCH
            + bioavailability_score * WEIGHT_BIOAVAILABILITY
            + interaction_score * WEIGHT_INTERACTION
            + preference_score * WEIGHT_PREFERENCE
        )

        return FoodScoreBreakdown(
            food_id=candidate.food_id,
            total_score=total,
            nutrient_match_score=nutrient_match_score,
            bioavailability_score=bioavailability_score,
            interaction_score=interaction_score,
            preference_score=preference_score,
            reasons=reasons,
        )

    @staticmethod
    def _score_nutrient_match(candidate: FoodCandidate, context: UserNutritionContext):
        if not context.nutrient_priorities:
            return 0.0, []

        score = 0.0
        reasons: list[RecommendationReason] = []
        for priority in context.nutrient_priorities:
            amount = candidate.nutrient_amounts.get(priority.nutrient_id)
            if amount is None or amount <= 0:
                continue

            if priority.direction == "increase":
                # Diminishing returns via a capped ratio rather than
                # unbounded linear score, so one mega-fortified food
                # doesn't dominate every ranking.
                contribution = min(amount, 100) / 100 * priority.weight
                score += contribution
                reasons.append(
                    RecommendationReason(
                        type=ReasonType.NUTRIENT_MATCH,
                        nutrient_id=priority.nutrient_id,
                        message=f"Good source of a nutrient you need more of ({amount:.1f} per 100g)",
                        score_contribution=contribution * WEIGHT_NUTRIENT_MATCH,
                    )
                )
            elif priority.direction == "limit":
                # High amounts of a nutrient the user should limit
                # reduce the score instead of adding to it.
                penalty = min(amount, 100) / 100 * priority.weight
                score -= penalty
                reasons.append(
                    RecommendationReason(
                        type=ReasonType.NUTRIENT_MATCH,
                        nutrient_id=priority.nutrient_id,
                        message=f"Contains a nutrient you're limiting ({amount:.1f} per 100g)",
                        score_contribution=-penalty * WEIGHT_NUTRIENT_MATCH,
                    )
                )
        return score, reasons

    @staticmethod
    def _score_bioavailability(candidate: FoodCandidate, context: UserNutritionContext, bio_by_nutrient: dict):
        score = 0.0
        reasons: list[RecommendationReason] = []
        for priority in context.nutrient_priorities:
            if priority.direction != "increase":
                continue
            if priority.nutrient_id not in candidate.nutrient_amounts:
                continue
            bio_pct = bio_by_nutrient.get(priority.nutrient_id)
            if bio_pct is None:
                continue
            contribution = (bio_pct / 100) * priority.weight
            score += contribution
            reasons.append(
                RecommendationReason(
                    type=ReasonType.BIOAVAILABILITY_BONUS,
                    nutrient_id=priority.nutrient_id,
                    message=f"This form is well-absorbed (~{bio_pct:.0f}% bioavailability)",
                    score_contribution=contribution * WEIGHT_BIOAVAILABILITY,
                )
            )
        return score, reasons

    @staticmethod
    def _score_interactions(candidate: FoodCandidate, context: UserNutritionContext, interactions_by_nutrient: dict):
        score = 0.0
        reasons: list[RecommendationReason] = []
        for priority in context.nutrient_priorities:
            if priority.nutrient_id not in candidate.nutrient_amounts:
                continue
            interactions = interactions_by_nutrient.get(priority.nutrient_id, [])
            for interaction in interactions:
                if interaction.interaction_type == "synergistic":
                    modifier = (interaction.absorption_modifier_percent or 0) / 100
                    score += modifier
                    reasons.append(
                        RecommendationReason(
                            type=ReasonType.INTERACTION_BONUS,
                            nutrient_id=priority.nutrient_id,
                            message=interaction.effect_description,
                            score_contribution=modifier * WEIGHT_INTERACTION,
                        )
                    )
                elif interaction.interaction_type == "antagonistic":
                    modifier = (interaction.absorption_modifier_percent or 0) / 100
                    score += modifier  # stored as a negative percentage already
                    reasons.append(
                        RecommendationReason(
                            type=ReasonType.INTERACTION_PENALTY,
                            nutrient_id=priority.nutrient_id,
                            message=interaction.effect_description,
                            score_contribution=modifier * WEIGHT_INTERACTION,
                        )
                    )
        return score, reasons

    @staticmethod
    def _score_preference(candidate: FoodCandidate, context: UserNutritionContext):
        if candidate.food_id in context.preferred_food_ids:
            return 1.0, [
                RecommendationReason(
                    type=ReasonType.PREFERENCE_MATCH,
                    message="One of your preferred foods",
                    score_contribution=1.0 * WEIGHT_PREFERENCE,
                )
            ]
        if candidate.food_id in context.disliked_food_ids:
            return -1.0, [
                RecommendationReason(
                    type=ReasonType.PREFERENCE_MATCH,
                    message="Marked as a disliked food",
                    score_contribution=-1.0 * WEIGHT_PREFERENCE,
                )
            ]
        return 0.0, []
