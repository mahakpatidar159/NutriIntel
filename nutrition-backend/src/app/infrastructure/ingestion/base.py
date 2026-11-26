"""
Ingestion pipeline contract.

Every dataset (USDA, IFCT, WHO, NIH, and any future source) implements
`DatasetImporter`. The pipeline is intentionally three separate,
independently-testable stages so a new dataset only needs new
Extract/Transform logic — Load is shared:

    Extractor   -> reads raw files (CSV/JSON/XLSX) into raw dict rows
    Transformer -> maps raw rows onto the canonical domain shape
                   (Food, Nutrient, FoodNutrient, ...)
    Loader      -> upserts canonical rows via the repository layer
                   (idempotent, keyed on source + source_ref_id)

Adding a new dataset means writing one new subclass per stage under
infrastructure/ingestion/<dataset_name>/ and registering it in
`DATASET_IMPORTERS` (see registry.py) — no other code changes.
"""
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RawRecord:
    """One unparsed row/entry from a source file, tagged with enough
    metadata for the transformer and for audit logging."""
    source: str
    source_ref_id: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class CanonicalFoodRecord:
    """Transformer output: a fully-normalized food + its nutrients,
    ready for the loader. Nutrient names are already resolved/aligned
    to the platform's canonical Nutrient dictionary by this point."""
    name: str
    description: str | None
    source: str
    source_ref_id: str
    category_name: str | None
    nutrients: list["CanonicalNutrientAmount"]
    serving_sizes: list["CanonicalServingSize"]


@dataclass(frozen=True)
class CanonicalNutrientAmount:
    nutrient_name: str
    unit: str
    amount_per_100g: float


@dataclass(frozen=True)
class CanonicalServingSize:
    description: str
    gram_weight: float


class Extractor(ABC):
    """Reads a raw source file/feed and yields untouched records."""

    @abstractmethod
    def extract(self, file_path: str) -> Iterator[RawRecord]: ...


class Transformer(ABC):
    """Maps RawRecord -> CanonicalFoodRecord. Source-specific field
    names, units, and nutrient-label variants are resolved here so
    downstream code never has to special-case a dataset."""

    @abstractmethod
    def transform(self, record: RawRecord) -> CanonicalFoodRecord: ...


class Loader(ABC):
    """Persists CanonicalFoodRecord batches via the repository layer.
    A single shared implementation (see loader.py) is reused by every
    dataset since the target schema is identical."""

    @abstractmethod
    def load(self, records: list[CanonicalFoodRecord]) -> None: ...


class DatasetImporter(ABC):
    """Coordinates one full Extract -> Transform -> Load run for a
    single dataset. Concrete importers wire together one Extractor,
    one Transformer, and the shared Loader."""

    dataset_name: str

    @abstractmethod
    def run(self, file_path: str, batch_size: int = 1000) -> "ImportSummary": ...


@dataclass
class ImportSummary:
    dataset_name: str
    records_extracted: int = 0
    records_loaded: int = 0
    records_failed: int = 0
    errors: list[str] | None = None
