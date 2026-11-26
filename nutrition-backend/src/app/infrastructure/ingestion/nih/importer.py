"""
NIH Office of Dietary Supplements importer skeleton.

NIH ODS fact sheets are the primary source for RDA and Upper Limit
(UL) values per nutrient/demographic. Like the WHO importer, this
targets RecommendedDailyAllowance and UpperLimit rather than Food.
"""
from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary


class NihOdsImporter(DatasetImporter):
    dataset_name = "nih_ods"

    def run(self, file_path: str, batch_size: int = 1000) -> ImportSummary:
        raise NotImplementedError(
            "NIH ODS extractor/transformer/loader not yet implemented."
        )
