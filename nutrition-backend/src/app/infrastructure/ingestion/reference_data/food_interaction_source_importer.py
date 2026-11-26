"""
Importer for the real-world "food interaction" source shape observed
in practice: one row per interaction, columns roughly
(Nutrient, Interacting Food/Nutrient, Interaction Type, Effect,
Recommendation, Evidence Level, Source).

Each row is routed to one of two existing tables based on what the
"Interacting Food/Nutrient" text actually describes:

  - If it names another nutrient (resolves against the Nutrient
    Catalog) or a non-drug substance (tea tannins, phytates,
    oxalates, ...) -> `nutrient_interactions` (absorption-modifying
    effect between two dietary components).
  - If it names a medication (detected via keyword heuristics —
    "warfarin", "medication", "antagonist" alongside drug-like
    phrasing) -> `drug_food_interactions` (a clinical drug-nutrient
    interaction, which carries severity grading that plain
    synergistic/antagonistic doesn't capture).

This routing decision is structural (which table correctly represents
the claim), not a scientific judgment — the interaction's actual
mechanism, direction, and recommendation text all come verbatim from
the source row.
"""
import re

from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.food_drug_interaction_repository import DrugFoodInteractionRepository
from app.domain.repositories.interaction_repository import InteractionRepository
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.substance_repository import SubstanceRepository
from app.infrastructure.db.models.drug_food_interaction import DrugFoodInteraction
from app.infrastructure.db.models.interaction import NutrientInteraction
from app.infrastructure.ingestion.base import ImportSummary
from app.infrastructure.ingestion.reference_data.importers import _KnowledgeTrackedImporter

COLUMN_MAPPING = {
    "Nutrient": "nutrient",
    "Interacting Food/Nutrient": "counterpart",
    "Interaction Type": "interaction_type",
    "Effect": "effect",
    "Recommendation": "recommendation",
    "Evidence Level": "evidence_level",
    "Source": "source",
}

DRUG_KEYWORDS = ("warfarin", "medication", "antagonist medications", "inhibitor (of drug effect)")
BEVERAGE_KEYWORDS = ("tea", "coffee", "juice", "alcohol", "milk")

# This source's "Nutrient"/"Interacting Food/Nutrient" columns
# occasionally use a common name that differs from the platform's
# Nutrient Catalog entry (seeded with WHO/ICMR-style names). Naming
# correspondence only — no amounts or thresholds live here.
NUTRIENT_NAME_ALIASES = {
    "Folate": "Vitamin B9",
    "Folic Acid": "Vitamin B9",
    "Thiamine": "Vitamin B1",
    "Riboflavin": "Vitamin B2",
    "Niacin": "Vitamin B3",
    "Ascorbic Acid": "Vitamin C",
}

INTERACTION_TYPE_MAP = {
    "enhancer": "synergistic",
    "inhibitor": "antagonistic",
}

EVIDENCE_TO_SEVERITY = {
    "strong": "serious",
    "moderate": "moderate",
    "weak": "minor",
}


def _strip_parenthetical(text: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", text).strip()


def _resolve_nutrient_name(text: str) -> str:
    stripped = _strip_parenthetical(text)
    return NUTRIENT_NAME_ALIASES.get(stripped, stripped)


def _classify_interaction_type(raw_type: str) -> str:
    lowered = raw_type.strip().lower()
    for keyword, mapped in INTERACTION_TYPE_MAP.items():
        if lowered.startswith(keyword):
            return mapped
    return "neutral_caution"


def _is_drug_reference(raw_type: str, counterpart_text: str) -> bool:
    combined = f"{raw_type} {counterpart_text}".lower()
    return any(keyword in combined for keyword in DRUG_KEYWORDS)


def _guess_substance_category(counterpart_text: str) -> str:
    lowered = counterpart_text.lower()
    if any(keyword in lowered for keyword in BEVERAGE_KEYWORDS):
        return "beverage_compound"
    return "food_compound"


def _severity_from_evidence(evidence_text: str | None) -> str:
    if not evidence_text:
        return "moderate"
    lowered = evidence_text.strip().lower()
    for keyword, severity in EVIDENCE_TO_SEVERITY.items():
        if lowered.startswith(keyword):
            return severity
    return "moderate"


class FoodInteractionSourceImporter(_KnowledgeTrackedImporter):
    """Reads the real-world food/nutrient interaction sheet shape and
    routes each row into `nutrient_interactions` or
    `drug_food_interactions` as appropriate."""

    dataset_name = "food_interactions"

    def __init__(
        self,
        nutrient_repo: NutrientRepository,
        substance_repo: SubstanceRepository,
        interaction_repo: InteractionRepository,
        drug_food_repo: DrugFoodInteractionRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._nutrient_repo = nutrient_repo
        self._substance_repo = substance_repo
        self._interaction_repo = interaction_repo
        self._drug_food_repo = drug_food_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "food_interaction",
    ) -> ImportSummary:
        from app.infrastructure.ingestion.reference_data.generic_csv_loader import ReferenceDataExcelReader
        from pydantic import BaseModel, Field

        class _RawInteractionRow(BaseModel):
            nutrient: str = Field(min_length=1)
            counterpart: str = Field(min_length=1)
            interaction_type: str = Field(min_length=1)
            effect: str = Field(min_length=1)
            recommendation: str | None = None
            evidence_level: str | None = None
            source: str = Field(min_length=1, max_length=255)

        batch, warning = self._start_batch(self.dataset_name, version_label)
        reader = ReferenceDataExcelReader()
        rows, row_errors = reader.read_and_validate(
            file_path, sheet_name, _RawInteractionRow, column_mapping=COLUMN_MAPPING
        )

        summary = ImportSummary(
            dataset_name=self.dataset_name,
            records_extracted=len(rows) + len(row_errors),
            records_failed=len(row_errors),
            errors=[str(e) for e in row_errors] + ([warning] if warning else []),
        )

        for row in rows:
            subject_name = _resolve_nutrient_name(row.nutrient)
            subject_nutrient = self._nutrient_repo.get_by_name(subject_name)
            if subject_nutrient is None:
                summary.records_failed += 1
                summary.errors.append(f"unknown subject nutrient '{subject_name}' (from '{row.nutrient}')")
                continue

            if _is_drug_reference(row.interaction_type, row.counterpart):
                drug_name = _strip_parenthetical(row.counterpart)
                drug_substance = self._substance_repo.get_or_create(drug_name, category="drug")
                self._drug_food_repo.add(
                    DrugFoodInteraction(
                        drug_substance_id=drug_substance.id,
                        nutrient_id=subject_nutrient.id,
                        severity=_severity_from_evidence(row.evidence_level),
                        mechanism=None,
                        effect_description=row.effect,
                        clinical_recommendation=row.recommendation,
                        source=row.source,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
                summary.records_loaded += 1
                continue

            counterpart_name = _resolve_nutrient_name(row.counterpart)
            counterpart_nutrient = self._nutrient_repo.get_by_name(counterpart_name)
            interaction_type = _classify_interaction_type(row.interaction_type)

            if counterpart_nutrient is not None:
                self._interaction_repo.add(
                    NutrientInteraction(
                        nutrient_id=subject_nutrient.id,
                        related_nutrient_id=counterpart_nutrient.id,
                        related_substance_id=None,
                        interaction_type=interaction_type,
                        absorption_modifier_percent=None,  # not quantified in this source
                        effect_description=row.effect,
                        source=row.source,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
            else:
                substance = self._substance_repo.get_or_create(
                    counterpart_name, category=_guess_substance_category(counterpart_name)
                )
                self._interaction_repo.add(
                    NutrientInteraction(
                        nutrient_id=subject_nutrient.id,
                        related_nutrient_id=None,
                        related_substance_id=substance.id,
                        interaction_type=interaction_type,
                        absorption_modifier_percent=None,
                        effect_description=row.effect,
                        source=row.source,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
            summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary
