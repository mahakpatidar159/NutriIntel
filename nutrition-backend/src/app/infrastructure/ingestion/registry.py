"""
Single lookup point the ingestion API/CLI uses to resolve a dataset
name to its importer class. Adding a new dataset is a two-step
process: (1) implement its Extractor/Transformer/DatasetImporter
under infrastructure/ingestion/<name>/, (2) add one line here.
Nothing else in the application needs to change.
"""
from app.infrastructure.ingestion.base import DatasetImporter
from app.infrastructure.ingestion.ifct.importer import IfctImporter
from app.infrastructure.ingestion.nih.importer import NihOdsImporter
from app.infrastructure.ingestion.usda.importer import UsdaFoodDataCentralImporter
from app.infrastructure.ingestion.who.importer import WhoGuidelineImporter

DATASET_IMPORTERS: dict[str, type[DatasetImporter]] = {
    "usda_fdc": UsdaFoodDataCentralImporter,
    "ifct": IfctImporter,
    "who_guidelines": WhoGuidelineImporter,
    "nih_ods": NihOdsImporter,
}
