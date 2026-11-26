"""
Food Alias importer for the real-world wide shape: one row per food,
with separate columns per alias category (English alias, Hindi name,
a free-text "Regional/Common Names" field listing several more,
each tagged with a parenthetical language, e.g. "Vankaya (Telugu)").

Explodes each row into one FoodAlias per name found, reusing the
existing FoodAliasRepository unchanged — only the extraction shape
differs from the flat one-row-per-alias CSV format the original
FoodAliasImporter (see importers.py) expects.
"""
import re

import openpyxl

from app.domain.repositories.condition_and_alias_repository import FoodAliasRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.infrastructure.db.models.food_alias import FoodAlias
from app.infrastructure.ingestion.base import ImportSummary
from app.infrastructure.ingestion.reference_data.importers import _KnowledgeTrackedImporter

# ISO 639-1 codes for the language names this source spells out in
# parentheses (e.g. "Vankaya (Telugu)"). Adding a new regional
# language later is a one-line addition here, not a schema change.
LANGUAGE_NAME_TO_CODE = {
    "telugu": "te", "tamil": "ta", "kannada": "kn", "marathi": "mr",
    "bengali": "bn", "hindi": "hi", "gujarati": "gu", "malayalam": "ml",
    "punjabi": "pa", "odia": "or", "urdu": "ur", "english": "en",
}


class WideFoodAliasImporter(_KnowledgeTrackedImporter):
    """Dataset #9: Food Aliases (wide, per-language columns + a
    free-text regional-names field)."""

    dataset_name = "food_aliases"

    def __init__(
        self,
        food_repo: FoodRepository,
        alias_repo: FoodAliasRepository,
        source_repo: KnowledgeSourceRepository,
        batch_repo: KnowledgeImportBatchRepository,
    ) -> None:
        super().__init__(source_repo, batch_repo)
        self._food_repo = food_repo
        self._alias_repo = alias_repo

    def run(
        self,
        file_path: str,
        batch_size: int = 1000,
        version_label: str = "unspecified",
        sheet_name: str = "food_aliases",
        source_label: str = "internal",
    ) -> ImportSummary:
        batch, warning = self._start_batch(self.dataset_name, version_label)
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        worksheet = workbook[sheet_name]
        rows_iter = worksheet.iter_rows(values_only=True)
        next(rows_iter)  # header

        summary = ImportSummary(dataset_name=self.dataset_name, records_extracted=0, errors=[warning] if warning else [])

        for values in rows_iter:
            if values is None or all(v is None for v in values):
                continue
            standard_name, english_alias, hindi_name, regional_names = (list(values) + [None] * 4)[:4]
            if not standard_name:
                continue

            food, problem = self._resolve_food(str(standard_name).strip())
            if food is None:
                summary.records_failed += 1
                summary.errors.append(problem)
                continue

            for alias_name, language_code in self._extract_aliases(english_alias, hindi_name, regional_names):
                summary.records_extracted += 1
                if alias_name.strip().lower() == food.name.strip().lower():
                    summary.records_failed += 1
                    continue
                existing = self._alias_repo.get_by_alias_name(alias_name)
                if existing is not None:
                    summary.records_failed += 1
                    summary.errors.append(f"alias '{alias_name}' already registered")
                    continue
                self._alias_repo.add(
                    FoodAlias(
                        food_id=food.id,
                        alias_name=alias_name,
                        alias_type="regional_name",
                        language_code=language_code,
                        region_code=None,
                        source=source_label,
                        knowledge_source_id=batch.knowledge_source_id,
                    )
                )
                summary.records_loaded += 1

        self._finish_batch(batch, summary)
        return summary

    def _resolve_food(self, standard_name: str):
        """Exact name first. Failing that, accept a food only when EXACTLY ONE
        food name starts with the standard name as a whole word (e.g.
        'Bajra' -> 'Bajra (Pennisetum typhoideum)', since IFCT appends the
        botanical name). Zero or several matches stay explicit failures:
        'Brinjal' matches 22 IFCT varieties, and choosing one would be a
        silent guess. Returns (food, None) or (None, error_message)."""
        food = self._food_repo.get_by_name(standard_name)
        if food is not None:
            return food, None
        pattern = re.compile(rf"^{re.escape(standard_name)}(?![A-Za-z])", re.IGNORECASE)
        matches = [f for f in self._food_repo.search_by_name(standard_name, limit=1000) if pattern.match(f.name)]
        if len(matches) == 1:
            return matches[0], None
        if not matches:
            return None, f"unknown food '{standard_name}'"
        return None, (
            f"ambiguous food '{standard_name}': {len(matches)} foods start with this name "
            f"(e.g. '{matches[0].name}'); needs an explicit alias->food-group decision"
        )

    @staticmethod
    def _extract_aliases(english_alias, hindi_name, regional_names) -> list[tuple[str, str | None]]:
        results: list[tuple[str, str | None]] = []

        if english_alias:
            # "Eggplant / Aubergine" -> two separate English aliases
            for part in str(english_alias).split("/"):
                name = part.strip()
                if name:
                    results.append((name, "en"))

        if hindi_name:
            name = str(hindi_name).strip()
            if name:
                results.append((name, "hi"))

        if regional_names:
            # "Vankaya (Telugu), Kathirikai (Tamil), ..." — comma-separated,
            # each with a parenthetical language name.
            for entry in str(regional_names).split(","):
                match = re.match(r"\s*(.+?)\s*\(([^)]+)\)\s*$", entry)
                if not match:
                    continue
                name, language_name = match.group(1).strip(), match.group(2).strip().lower()
                if name:
                    results.append((name, LANGUAGE_NAME_TO_CODE.get(language_name)))

        return results
