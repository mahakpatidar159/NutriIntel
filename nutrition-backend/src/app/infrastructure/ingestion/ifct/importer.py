"""
Indian Food Composition Table (IFCT / ICMR-NIN derived) importer.

Wires IfctExcelExtractor + IfctTransformer into the shared
RepositoryBackedLoader, exactly like UsdaFoodDataCentralImporter does
for its source — the DatasetImporter/Extractor/Transformer/Loader
contract from the foundation phase required no changes to support a
structurally different (wide-format Excel vs. relational CSV) source.
"""
from app.infrastructure.ingestion.base import DatasetImporter, ImportSummary
from app.infrastructure.ingestion.ifct.extractor import IfctExcelExtractor
from app.infrastructure.ingestion.ifct.transformer import IfctTransformer
from app.infrastructure.ingestion.loader import RepositoryBackedLoader


class IfctImporter(DatasetImporter):
    dataset_name = "ifct"

    def __init__(self, loader: RepositoryBackedLoader, sheet_name: str = "Master Database") -> None:
        self._extractor = IfctExcelExtractor(sheet_name=sheet_name)
        self._transformer = IfctTransformer()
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
