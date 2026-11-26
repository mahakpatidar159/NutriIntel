"""
WHO Nutrition Guidelines importer skeleton.

WHO publishes RDA / Upper-Limit style guidance rather than a food
composition table, so this importer targets the
RecommendedDailyAllowance / UpperLimit / ReferenceRange models instead
of Food/FoodNutrient. It follows the same Extract -> Transform -> Load
shape as the food-composition importers, but with a WHO-specific
Loader variant (see loader design note below) since the target tables
differ from RepositoryBackedLoader's Food-centric one.
"""
from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary


class WhoGuidelineImporter(DatasetImporter):
    dataset_name = "who_guidelines"

    def run(self, file_path: str, batch_size: int = 1000) -> ImportSummary:
        raise NotImplementedError(
            "WHO extractor/transformer/loader not yet implemented — "
            "requires a reference-data Loader variant targeting "
            "ReferenceRange/RDA/UpperLimit rather than Food."
        )
