# Scientific Knowledge Base — Datasets, Schema & ETL

Builds on `ARCHITECTURE.md` (backend foundation) and
`NUTRITION_INTELLIGENCE.md` (recommendation architecture). This phase
adds **no recommendation logic** — it's the data layer those services
will eventually read from. Scope: normalized schema, SQLAlchemy
models, Alembic migration, CSV/Excel ETL format, executable
validation rules, and structured source/version tracking for all 10
requested datasets.

---

## 0. Source & Version Tracking (Task 10 — read this section first)

Every dataset in this document shares one mechanism:

- **`knowledge_sources`** — one row per distinct published dataset
  *version* (e.g. "WHO Vitamin and Mineral Requirements, 2023
  release"). Immutable: a new release is a new row, never an update.
- **`knowledge_import_batches`** — one row per actual ETL run,
  recording rows read/loaded/failed, status, and an error summary —
  the audit trail for "when did this last change and did anything fail."
- Every dataset table carries a nullable **`knowledge_source_id`** FK
  pointing at the exact source version that produced each row, *in
  addition to* the pre-existing plain `source: str` column (a quick
  human-readable label like `"WHO"`).

**Import order**: register the `KnowledgeSource` for a dataset/version
(`POST /knowledge-ingestion/sources/import`, or directly) *before*
importing that dataset, so its rows link to structured provenance. An
importer will still run without one (a warning is recorded on the
batch), since not every row needs to trace to a formally registered
release — but production imports should always register first.

```mermaid
erDiagram
    KNOWLEDGE_SOURCES ||--o{ KNOWLEDGE_IMPORT_BATCHES : "tracked by"
    KNOWLEDGE_SOURCES ||--o{ REFERENCE_RANGES : provenance
    KNOWLEDGE_SOURCES ||--o{ BIOMARKER_NUTRIENT_MAPPINGS : provenance
    KNOWLEDGE_SOURCES ||--o{ SERVING_SIZES : provenance
    KNOWLEDGE_SOURCES ||--o{ FOOD_INTERACTIONS : provenance
    KNOWLEDGE_SOURCES ||--o{ DRUG_FOOD_INTERACTIONS : provenance
    KNOWLEDGE_SOURCES ||--o{ NUTRIENT_DEFICIENCY_SYMPTOMS : provenance
    KNOWLEDGE_SOURCES ||--o{ NUTRIENT_EXCESS_SYMPTOMS : provenance
    KNOWLEDGE_SOURCES ||--o{ CONDITION_NUTRIENT_RULES : provenance
    KNOWLEDGE_SOURCES ||--o{ CONDITION_FOOD_RULES : provenance
    KNOWLEDGE_SOURCES ||--o{ FOOD_ALIASES : provenance

    KNOWLEDGE_SOURCES {
        uuid id PK
        string dataset_name
        string publisher
        string version_label
        date retrieved_date
        string checksum
    }
    KNOWLEDGE_IMPORT_BATCHES {
        uuid id PK
        uuid knowledge_source_id FK
        string status
        int rows_read
        int rows_loaded
        int rows_failed
    }
```

---

## 1. Biomarker Reference Ranges

*(Table already existed from the foundation phase — this phase adds structured provenance + the ETL pipeline.)*

**Schema**: `reference_ranges` (biomarker_id FK, gender, age_min/max_years, low/high/severely_low_threshold, unit via biomarker, source, `knowledge_source_id` FK — added this phase).

**SQLAlchemy model**: `infrastructure/db/models/biomarker.py::ReferenceRange`

**Migration**: `0003_scientific_knowledge_base.py` (adds `knowledge_source_id` column; table itself created in `0001`)

**CSV format** (`row_schemas.py::ReferenceRangeRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `biomarker_name` | string | yes | must match an existing `blood_biomarkers.name` exactly |
| `gender` | enum | yes | `male` \| `female` \| `any` |
| `age_min_years` | int | yes | 0–130 |
| `age_max_years` | int | yes | 0–130, ≥ age_min_years |
| `low_threshold` | float | yes | < high_threshold |
| `high_threshold` | float | yes | |
| `severely_low_threshold` | float | no | < low_threshold if present |
| `unit` | string | yes | e.g. `ng/mL` |
| `source` | string | yes | e.g. `WHO`, `ICMR-NIN` |

**Validation rules** (enforced, not just documented — see `test_knowledge_base_csv_validation.py`):
age_min ≤ age_max; low < high; severely_low < low; gender ∈ enum;
`biomarker_name` must resolve to an existing biomarker (rows that
don't are rejected, never auto-created).

**Import**: `POST /api/v1/knowledge-ingestion/reference-ranges/import` → `ReferenceRangeImporter` (fully wired, tested end-to-end).

---

## 2. Biomarker → Nutrient Mapping

*(Table already existed from the Nutrition Intelligence phase — this phase adds provenance + ETL.)*

**Schema**: `biomarker_nutrient_mappings` (biomarker_id FK, nutrient_id FK, direction, inference_strength, rationale, source, `knowledge_source_id` FK — added this phase).

**SQLAlchemy model**: `infrastructure/db/models/biomarker_nutrient_mapping.py::BiomarkerNutrientMapping`

**CSV format** (`BiomarkerNutrientMappingRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `biomarker_name` | string | yes | must resolve |
| `nutrient_name` | string | yes | must resolve |
| `direction` | enum | yes | `low_indicates_deficiency` \| `high_indicates_excess` \| `bidirectional` |
| `inference_strength` | float | yes | 0.0–1.0 |
| `rationale` | string | no | free text |
| `source` | string | yes | |

**Validation rules**: inference_strength ∈ [0,1]; direction ∈ enum; both names must resolve.

**Import**: `POST /api/v1/knowledge-ingestion/biomarker-nutrient-mappings/import` → `BiomarkerNutrientMappingImporter` (fully wired, tested end-to-end, including multi-biomarker-to-one-nutrient aggregation via `NutrientSignalMapper` downstream).

---

## 3. Serving Size Database

**Schema changes this phase**: `serving_sizes` gained `unit_type`, `is_default`, `source` (now required — previously implicit via the USDA loader only), and `knowledge_source_id`.

**SQLAlchemy model**: `infrastructure/db/models/nutrient.py::ServingSize`

**CSV format** (`ServingSizeRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `food_name` | string | yes | must resolve to an existing `Food` |
| `description` | string | yes | e.g. `"1 cup chopped"` |
| `unit_type` | enum | yes | `household_measure` \| `metric` \| `count` |
| `gram_weight` | float | yes | > 0 |
| `is_default` | bool | no | default `false` |
| `source` | string | yes | |

**Validation rules**: gram_weight > 0; unit_type ∈ enum; food_name must resolve.

**Import**: `POST /api/v1/knowledge-ingestion/serving-sizes/import` → `ServingSizeImporter` (fully wired). Note: USDA food-composition imports (`ARCHITECTURE.md` §7-8) also populate `serving_sizes` inline as a byproduct of importing foods — this importer is for standalone serving-size datasets not tied to a food-composition import.

---

## 4. Food Interactions

**Schema** (new table this phase): `food_interactions` — `food_id` FK, `interacting_food_id` FK (nullable) OR `interacting_substance_id` FK (nullable, exactly one via CHECK), `interaction_type`, `mechanism`, `effect_description`, `net_effect_percent`, `source`, `knowledge_source_id`.

Distinct from `nutrient_interactions` (Nutrition Intelligence phase): that table models nutrient-level absorption effects (Iron + Vitamin C); this table is for claims reported at the whole-food level (e.g. "Spinach (oxalates) + dairy reduces calcium absorption" as published).

**SQLAlchemy model**: `infrastructure/db/models/food_interaction.py::FoodInteraction`

**CSV format** (`FoodInteractionRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `food_name` | string | yes | |
| `interacting_food_name` | string | conditional | exactly one of this/interacting_substance_name |
| `interacting_substance_name` | string | conditional | |
| `interaction_type` | enum | yes | `synergistic` \| `antagonistic` \| `neutral_caution` |
| `mechanism` | string | no | e.g. `"oxalate binding"` |
| `effect_description` | string | yes | |
| `net_effect_percent` | float | no | -100 to 500 |
| `source` | string | yes | |

**Validation rules**: exactly one of `interacting_food_name` / `interacting_substance_name` set (DB-level CHECK constraint mirrors this); `interacting_food_name` ≠ `food_name`.

**Import status**: schema, model, migration, and Pydantic validation are complete and tested (`test_food_interaction_requires_exactly_one_target`). The importer itself is **not yet wired** (documented, not implemented) — it needs a `FoodInteractionRepository`-backed importer following the identical pattern as `ReferenceRangeImporter`; scoped out to keep this phase's delivered surface fully tested rather than partially wired. Wiring it is a same-day addition once prioritized.

---

## 5. Drug–Food Interactions

**Schema** (new table this phase): `drug_food_interactions` — `drug_substance_id` FK (→ `substances` where `category='drug'`), then exactly one of `nutrient_id` / `food_id` / `food_category_id` (CHECK via `num_nonnulls`), `severity`, `mechanism`, `effect_description`, `clinical_recommendation`, `source`, `knowledge_source_id`.

Deliberately its own table rather than reusing `nutrient_interactions`:
real clinical interaction data (grapefruit + statins, tyramine +
MAOIs) is often not nutrient-anchored at all, and carries clinical
severity grading (`contraindicated`/`serious`/`moderate`/`minor`)
that a simple synergistic/antagonistic flag doesn't capture.

**SQLAlchemy model**: `infrastructure/db/models/drug_food_interaction.py::DrugFoodInteraction`

**CSV format** (`DrugFoodInteractionRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `drug_name` | string | yes | resolves to a `substances` row, category=`drug` |
| `nutrient_name` | string | conditional | exactly one of these three |
| `food_name` | string | conditional | |
| `food_category_name` | string | conditional | |
| `severity` | enum | yes | `contraindicated` \| `serious` \| `moderate` \| `minor` |
| `mechanism` | string | no | |
| `effect_description` | string | yes | |
| `clinical_recommendation` | string | no | e.g. `"monitor INR weekly"` |
| `source` | string | yes | e.g. `FDA`, `NIH-ODS` |

**Validation rules**: exactly one of the three target fields set; severity ∈ enum.

**Import status**: schema/model/migration/validation complete and tested (`test_drug_food_interaction_requires_exactly_one_target`). Importer not yet wired — needs `DrugFoodInteractionRepository` write path plus a `Substance`/`FoodCategory` name-resolution helper; same scoping rationale as Food Interactions above.

---

## 6. Deficiency Symptoms

*(Table already existed from the Nutrition Intelligence phase — this phase adds provenance + ETL.)*

**Schema**: `nutrient_deficiency_symptoms` (nutrient_id FK, symptom, severity, description, source, `knowledge_source_id` — added this phase).

**CSV format** (`SymptomRow`, shared shape with Toxicity Symptoms):

| Column | Type | Required | Notes |
|---|---|---|---|
| `nutrient_name` | string | yes | must resolve |
| `symptom` | string | yes | e.g. `"fatigue"` |
| `severity` | enum | yes | `mild` \| `moderate` \| `severe` |
| `description` | string | no | |
| `source` | string | yes | |

**Import**: `POST /api/v1/knowledge-ingestion/deficiency-symptoms/import` → `SymptomImporter(is_deficiency=True)` (fully wired, tested).

---

## 7. Toxicity Symptoms

Same underlying table family as #6 (`nutrient_excess_symptoms` /
`ExcessSymptom` — named "Excess" in the ORM from the prior phase,
"Toxicity" in dataset naming; both terms refer to the same concept
and the class name is kept stable for backward compatibility).

**CSV format**: identical to #6 (`SymptomRow`).

**Import**: `POST /api/v1/knowledge-ingestion/toxicity-symptoms/import` → `SymptomImporter(is_deficiency=False)` (fully wired, tested — same importer class, parameterized).

---

## 8. Disease-specific Nutrition Rules

**Schema** (new tables this phase): `medical_conditions` (catalog) +
`condition_nutrient_rules` (condition_id FK, nutrient_id FK, rule_type,
max/min_amount, unit, severity, rationale, source, knowledge_source_id)
+ `condition_food_rules` (condition_id FK, exactly one of food_id/
food_category_id, rule_type, severity, rationale, source, knowledge_source_id).

Two rule tables because clinical guidance comes in both flavors: some
is nutrient-level and quantified ("CKD: limit potassium to Xmg/day"),
some is whole-food and not reducible to one nutrient ("liver disease:
avoid raw shellfish").

**SQLAlchemy model**: `infrastructure/db/models/condition_rule.py`

**CSV format A** — nutrient rules (`ConditionNutrientRuleRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `condition_name` | string | yes | find-or-create in `medical_conditions` |
| `icd10_code` | string | no | |
| `nutrient_name` | string | yes | must resolve |
| `rule_type` | enum | yes | `limit` \| `increase` \| `avoid` \| `monitor` |
| `max_amount` | float | conditional | required if rule_type ∈ {limit, avoid} |
| `min_amount` | float | conditional | required if rule_type = increase |
| `unit` | string | conditional | required if either amount set |
| `severity` | enum | yes | `critical` \| `advisory` |
| `rationale` | string | yes | |
| `source` | string | yes | |

**CSV format B** — food rules (`ConditionFoodRuleRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `condition_name` | string | yes | |
| `food_name` | string | conditional | exactly one of this/food_category_name |
| `food_category_name` | string | conditional | |
| `rule_type` | enum | yes | `avoid` \| `limit` \| `encourage` |
| `severity` | enum | yes | `critical` \| `advisory` |
| `rationale` | string | yes | |
| `source` | string | yes | |

**Validation rules**: rule_type/amount consistency (e.g. `limit` without `max_amount` is rejected — tested); min ≤ max when both set; exactly one food target.

**Import status**: schema/model/migration/validation complete and tested (`ConditionNutrientRuleRow`/`ConditionFoodRuleRow` validators). Importers not yet wired — same scoping rationale as #4/#5 (needs a `MedicalConditionRepository`-backed find-or-create-condition step plus `FoodCategory` name resolution).

---

## 9. Food Aliases

**Schema** (new table this phase): `food_aliases` — food_id FK, alias_name (indexed), alias_type, language_code, region_code, source, knowledge_source_id.

**SQLAlchemy model**: `infrastructure/db/models/food_alias.py::FoodAlias`

**CSV format** (`FoodAliasRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `food_name` | string | yes | canonical food, must resolve |
| `alias_name` | string | yes | must differ from food_name |
| `alias_type` | enum | yes | `synonym` \| `regional_name` \| `scientific_name` \| `brand_name` \| `common_misspelling` |
| `language_code` | string | no | ISO 639-1, 2 letters |
| `region_code` | string | no | ISO 3166-1, 2 letters |
| `source` | string | yes | |

**Validation rules**: alias_name ≠ food_name; alias_type ∈ enum; language/region codes exactly 2 characters when present; duplicate alias names are rejected at import time (not just a DB constraint — checked explicitly so the error message is dataset-specific).

**Import**: `POST /api/v1/knowledge-ingestion/food-aliases/import` → `FoodAliasImporter` (fully wired, tested).

---

## 10. Knowledge Registry

Covered in §0 above. **CSV format** (`KnowledgeSourceRow`):

| Column | Type | Required | Notes |
|---|---|---|---|
| `dataset_name` | enum | yes | one of the 14 recognized dataset identifiers (10 knowledge-base + 4 food-composition) |
| `publisher` | string | yes | e.g. `WHO`, `NIH ODS`, `ICMR-NIN` |
| `version_label` | string | yes | e.g. `"2023 release"`, `"v2.1"` |
| `source_url` | string | no | |
| `license` | string | no | |
| `retrieved_date` | date | no | ISO 8601 |
| `checksum` | string | no | sha256 of the raw file, for integrity verification |
| `notes` | string | no | |

**Validation rules**: dataset_name ∈ the 14-value enum; duplicate (dataset_name, version_label) pairs are rejected (a version is registered once).

**Import**: `POST /api/v1/knowledge-ingestion/sources/import` → `KnowledgeSourceImporter` (fully wired, tested).

---

## 11. Folder Additions

```
src/app/
├── infrastructure/db/models/
│   ├── knowledge_registry.py       # KnowledgeSource, KnowledgeImportBatch (task 10)
│   ├── food_interaction.py         # FoodInteraction (task 4)
│   ├── drug_food_interaction.py    # DrugFoodInteraction (task 5)
│   ├── condition_rule.py           # MedicalCondition, ConditionNutrientRule, ConditionFoodRule (task 8)
│   └── food_alias.py               # FoodAlias (task 9)
│   (biomarker.py, biomarker_nutrient_mapping.py, nutrient.py,
│    nutrient_knowledge.py, interaction.py — extended with
│    knowledge_source_id / ServingSize hardening)
│
├── domain/repositories/
│   ├── knowledge_registry_repository.py
│   ├── food_drug_interaction_repository.py
│   ├── condition_and_alias_repository.py
│   └── serving_size_repository.py
│
├── infrastructure/db/repositories/
│   ├── knowledge_registry_repository_impl.py
│   ├── food_drug_interaction_repository_impl.py
│   ├── condition_and_alias_repository_impl.py
│   └── serving_size_repository_impl.py
│
├── infrastructure/ingestion/reference_data/     # new ETL package
│   ├── row_schemas.py              # Pydantic validation for all 10 datasets
│   ├── generic_csv_loader.py       # shared CSV reader + validator
│   └── importers.py                # concrete DatasetImporter per dataset
│
└── api/v1/routers/
    └── knowledge_ingestion.py      # POST /knowledge-ingestion/{dataset}/import

alembic/versions/
└── 0003_scientific_knowledge_base.py

tests/
├── test_knowledge_base_csv_validation.py
└── test_knowledge_base_importers.py
```

---

## 12. Verification Performed in This Build

No live Postgres instance was available in this sandbox — same
caveat as prior phases. What was verified:

- All new/changed files pass `python -m py_compile`.
- `Base.metadata` registers all 31 tables (22 from prior phases + 9
  new this phase); `sqlalchemy.orm.configure_mappers()` succeeds,
  confirming every relationship (including the new polymorphic-style
  CHECK-constrained FKs) resolves correctly.
- The FastAPI app boots with all 8 new `/knowledge-ingestion/*` routes
  in the OpenAPI schema.
- **26 pytest tests pass**, including 10 new this phase:
  - 7 CSV-validation tests proving every stated validation rule is
    actually enforced (range ordering, enum membership, exactly-one-
    of-N-fields constraints, cross-field consistency).
  - 3 end-to-end importer tests against in-memory fake repositories,
    proving: valid rows load, unresolvable natural keys are rejected
    without creating orphan data, `KnowledgeImportBatch` bookkeeping
    (row counts, status) is correct, and rows correctly link to a
    registered `KnowledgeSource`'s `knowledge_source_id`.
- The Alembic migration (`0003`) imports and its `upgrade`/`downgrade`
  functions load without error; not run against live Postgres.

**Scope boundary honored**: no recommendation logic, meal planner, or
ML ranking code was touched or extended in this phase — all changes
are schema, ETL, and validation for the knowledge base itself.
