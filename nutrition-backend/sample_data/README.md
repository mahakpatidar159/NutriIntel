# Sample ETL Files

Example CSV files matching the formats documented in `KNOWLEDGE_BASE.md`.
These are structurally valid examples for testing the import pipeline
against a real database — the actual reference values (thresholds, RDAs,
symptom lists) must come from the cited official source before use in
production; they are illustrative placeholders here, not verified
clinical data.

Import order: `knowledge_sources.csv` first (registers dataset versions),
then any of the dataset files, in any order, against an already-populated
`blood_biomarkers` / `nutrients` / `foods` catalog (from the foundation
phase's USDA import or manual seeding).


## Added in the runtime audit
- `biomarker_catalog.csv`: names/units for the 3 biomarkers already present in `reference_ranges.csv`; import via `POST /knowledge-ingestion/biomarker-catalog/import` BEFORE reference ranges / mappings.
- `knowledge_sources.csv`: two ICMR-NIN 2020 rows (RDA, upper limits) appended; publisher/version inferred from the dataset filename.
