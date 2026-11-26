from app.infrastructure.ingestion.base import (
    CanonicalFoodRecord,
    CanonicalNutrientAmount,
    CanonicalServingSize,
    RawRecord,
    Transformer,
)

# USDA nutrient names occasionally differ in casing/punctuation from
# the platform's canonical Nutrient dictionary (e.g. "Iron, Fe" vs
# "Iron"). New aliases are added here as they're discovered during
# ingestion QA — this is the one place USDA-specific naming quirks
# are resolved, keeping the rest of the pipeline source-agnostic.
USDA_NUTRIENT_ALIASES: dict[str, str] = {
    "Iron, Fe": "Iron",
    "Zinc, Zn": "Zinc",
    "Vitamin D (D2 + D3)": "Vitamin D",
    "Vitamin B-12": "Vitamin B12",
    "Vitamin C, total ascorbic acid": "Vitamin C",
}


class UsdaFoodDataCentralTransformer(Transformer):
    def transform(self, record: RawRecord) -> CanonicalFoodRecord:
        payload = record.payload

        nutrients = [
            CanonicalNutrientAmount(
                nutrient_name=USDA_NUTRIENT_ALIASES.get(n["name"], n["name"]),
                unit=n["unit"],
                amount_per_100g=n["amount_per_100g"],
            )
            for n in payload.get("nutrients", [])
        ]

        servings = [
            CanonicalServingSize(description=p["description"], gram_weight=p["gram_weight"])
            for p in payload.get("portions", [])
        ]

        return CanonicalFoodRecord(
            name=payload["description"].strip(),
            description=payload["description"].strip(),
            source=record.source,
            source_ref_id=record.source_ref_id,
            category_name=payload.get("food_category_id"),
            nutrients=nutrients,
            serving_sizes=servings,
        )
