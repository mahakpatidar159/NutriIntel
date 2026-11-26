from app.infrastructure.ingestion.base import (
    CanonicalFoodRecord,
    CanonicalNutrientAmount,
    RawRecord,
    Transformer,
)


class IfctTransformer(Transformer):
    """
    Unlike USDA (which needs an alias map because its nutrient labels
    like 'Iron, Fe' differ from the platform's canonical names), this
    source's nutrient column headers ('Iron', 'Vitamin C', ...) were
    authored to match the platform's Nutrient Catalog dataset (see
    nutrient_catalog_importer.py) exactly — both come from the same
    spreadsheet. So no alias resolution is needed here; a column name
    that doesn't resolve against the Nutrient Catalog at load time is
    a genuine data issue (missing catalog entry), not a naming quirk,
    and is reported as such by RepositoryBackedLoader rather than
    silently guessed.
    """

    def transform(self, record: RawRecord) -> CanonicalFoodRecord:
        payload = record.payload
        nutrients = [
            CanonicalNutrientAmount(
                nutrient_name=n["name"],
                unit="",  # unit comes from the Nutrient Catalog row, not repeated per food
                amount_per_100g=n["amount_per_100g"],
            )
            for n in payload["nutrients"]
        ]

        return CanonicalFoodRecord(
            name=payload["food_name"],
            description=payload["food_name"],
            source=record.source,
            source_ref_id=record.source_ref_id,
            category_name=payload.get("food_group"),
            nutrients=nutrients,
            serving_sizes=[],  # IFCT serving sizes come from the dedicated Serving Size dataset, not this file
        )
