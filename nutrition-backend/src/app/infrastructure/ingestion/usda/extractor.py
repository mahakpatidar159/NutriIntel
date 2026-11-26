"""
USDA FoodData Central ships as a set of relational CSVs
(food.csv, food_nutrient.csv, nutrient.csv, food_portion.csv, ...).
This extractor targets the "full download" CSV layout and joins the
handful of files needed to produce one denormalized RawRecord per
food — the transformer then maps that into CanonicalFoodRecord.

Only the join/parsing logic lives here; no filtering or renaming of
domain concepts happens in this stage.
"""
import csv
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.infrastructure.ingestion.base import Extractor, RawRecord

SOURCE_NAME = "usda_fdc"


class UsdaFoodDataCentralExtractor(Extractor):
    def extract(self, file_path: str) -> Iterator[RawRecord]:
        """
        `file_path` is expected to be a directory containing the
        official USDA CSV export:
            food.csv, nutrient.csv, food_nutrient.csv, food_portion.csv
        """
        base = Path(file_path)
        nutrient_lookup = self._load_nutrient_lookup(base / "nutrient.csv")
        nutrients_by_food = self._load_food_nutrients(base / "food_nutrient.csv", nutrient_lookup)
        portions_by_food = self._load_food_portions(base / "food_portion.csv")

        with open(base / "food.csv", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                fdc_id = row["fdc_id"]
                yield RawRecord(
                    source=SOURCE_NAME,
                    source_ref_id=fdc_id,
                    payload={
                        "description": row.get("description", ""),
                        "food_category_id": row.get("food_category_id"),
                        "nutrients": nutrients_by_food.get(fdc_id, []),
                        "portions": portions_by_food.get(fdc_id, []),
                    },
                )

    @staticmethod
    def _load_nutrient_lookup(path: Path) -> dict[str, dict[str, str]]:
        lookup: dict[str, dict[str, str]] = {}
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                lookup[row["id"]] = {"name": row["name"], "unit_name": row["unit_name"]}
        return lookup

    @staticmethod
    def _load_food_nutrients(
        path: Path, nutrient_lookup: dict[str, dict[str, str]]
    ) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                nutrient_meta = nutrient_lookup.get(row["nutrient_id"])
                if nutrient_meta is None or not row.get("amount"):
                    continue
                grouped[row["fdc_id"]].append(
                    {
                        "name": nutrient_meta["name"],
                        "unit": nutrient_meta["unit_name"],
                        "amount_per_100g": float(row["amount"]),
                    }
                )
        return grouped

    @staticmethod
    def _load_food_portions(path: Path) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        if not path.exists():
            return grouped
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not row.get("gram_weight"):
                    continue
                grouped[row["fdc_id"]].append(
                    {
                        "description": row.get("portion_description") or row.get("modifier", "serving"),
                        "gram_weight": float(row["gram_weight"]),
                    }
                )
        return grouped
