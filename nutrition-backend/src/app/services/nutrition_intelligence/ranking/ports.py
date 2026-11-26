"""
Task 5 (architecture) + "design so ML can replace the ranking engine
later".

Two abstractions define the whole extensibility story:

  SafetyFilter        — hard pass/fail gates (allergies, religious
                         restrictions, pregnancy safety, medical
                         contraindications, upper-limit safety).
                         These are NEVER delegated to a model: safety
                         exclusions must stay deterministic and
                         auditable regardless of which ranking
                         strategy is active.

  FoodRankingStrategy  — soft scoring of whatever survives the safety
                         filters. This is the one piece meant to be
                         swapped for an ML model later: today it's
                         `RuleBasedRankingStrategy` (see
                         rule_based_strategy.py); tomorrow it could be
                         `MLRankingStrategy` implementing the exact
                         same interface, taking the exact same plain
                         data (no repository/session access — see
                         signature), so `FoodRankingEngine` and every
                         caller above it needs zero changes (Liskov
                         Substitution + Dependency Inversion).
"""
from abc import ABC, abstractmethod

from app.services.nutrition_intelligence.dto import (
    FoodCandidate,
    FoodScoreBreakdown,
    InteractionDTO,
    RecommendationReason,
    UserNutritionContext,
)


class SafetyFilter(ABC):
    """One hard-exclusion rule. `FoodRankingEngine` runs every
    registered filter against every candidate before scoring."""

    @abstractmethod
    def check(
        self, candidate: FoodCandidate, context: UserNutritionContext
    ) -> RecommendationReason | None:
        """Returns None if the candidate passes. Returns a
        RecommendationReason (type=SAFETY_EXCLUSION or
        UPPER_LIMIT_CAUTION) if it should be excluded."""
        ...


class FoodRankingStrategy(ABC):
    """
    Pure scoring function: plain input data in, a score breakdown
    out. No repository or session access in the signature — this is
    what makes it swappable for an ML model without touching the
    engine, the safety filters, the explainability engine, or the
    confidence scorer.
    """

    @abstractmethod
    def score(
        self,
        candidate: FoodCandidate,
        context: UserNutritionContext,
        bioavailability_by_nutrient: dict,  # UUID -> float percent
        interactions_by_nutrient: dict,  # UUID -> list[InteractionDTO]
    ) -> FoodScoreBreakdown:
        ...
