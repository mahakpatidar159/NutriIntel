from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary
from app.infrastructure.ingestion.loader import RepositoryBackedLoader
from app.infrastructure.ingestion.usda.extractor import UsdaFoodDataCentralExtractor
from app.infrastructure.ingestion.usda.transformer import UsdaFoodDataCentralTransformer


class UsdaFoodDataCentralImporter(DatasetImporter):
    dataset_name = "usda_fdc"

    def __init__(self, loader: RepositoryBackedLoader) -> None:
        self._extractor = UsdaFoodDataCentralExtractor()
        self._transformer = UsdaFoodDataCentralTransformer()
        self._loader = loader

    def run(self, file_path: str, batch_size: int = 1000) -> ImportSummary:
        summary = ImportSummary(dataset_name=self.dataset_name, errors=[])
        batch = []

        for raw_record in self._extractor.extract(file_path):
            summary.records_extracted += 1
            try:
                canonical = self._transformer.transform(raw_record)
                batch.append(canonical)
            except Exception as exc:  # noqa: BLE001 - captured for the summary report
                summary.records_failed += 1
                summary.errors.append(f"{raw_record.source_ref_id}: {exc}")
                continue

            if len(batch) >= batch_size:
                self._loader.load(batch)
                summary.records_loaded += len(batch)
                batch = []

        if batch:
            self._loader.load(batch)
            summary.records_loaded += len(batch)

        return summary
