# AI-Powered Personalized Nutrition Platform — Backend Architecture

Scope of this deliverable: **backend foundation and data architecture only.**
No frontend, no authentication, no mock data, no hardcoded nutrition values.
Every nutrition/biomarker figure in the system is expected to come from an
ingested dataset (USDA, IFCT, WHO, NIH) — the code only defines *how* that
data is stored, imported, and served.

---

## 1. Folder Structure

```
nutrition-backend/
├── pyproject.toml              # uv-managed deps (fastapi, sqlalchemy, alembic, pydantic...)
├── alembic.ini
├── README.md
├── .env.example
├── alembic/
│   ├── env.py                  # wires Alembic to app settings + Base.metadata
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py
├── src/app/
│   ├── main.py                 # FastAPI app factory, router mounting
│   ├── core/
│   │   ├── config.py           # Settings (pydantic-settings), single source of env vars
│   │   └── database.py         # engine, SessionLocal, Base, get_db() dependency
│   ├── domain/                 # <-- pure Python, zero framework/DB imports
│   │   ├── entities/           # (reserved) rich domain objects, if/when business
│   │   │                         rules outgrow simple ORM + service functions
│   │   ├── repositories/       # ABCs: FoodRepository, NutrientRepository,
│   │   │                         BiomarkerRepository, RDARepository, UpperLimitRepository
│   │   └── services/           # (reserved) pure domain policies with no I/O
│   ├── services/                # <-- application/service layer (orchestration)
│   │   ├── dto.py               # Pydantic response DTOs (API never sees ORM rows)
│   │   ├── food_service.py
│   │   └── biomarker_service.py
│   ├── infrastructure/          # <-- everything that talks to the outside world
│   │   ├── db/
│   │   │   ├── models/          # SQLAlchemy ORM models (1 file per aggregate)
│   │   │   │   ├── mixins.py    # UUIDPrimaryKeyMixin, TimestampMixin, SourceProvenanceMixin
│   │   │   │   ├── food.py      # Food, FoodCategory
│   │   │   │   ├── nutrient.py  # Nutrient, FoodNutrient, ServingSize
│   │   │   │   ├── biomarker.py # BloodBiomarker, ReferenceRange, RDA, UpperLimit
│   │   │   │   └── future.py    # User, MealPlan, MealPlanItem, ProgressRecord
│   │   │   └── repositories/    # Concrete SQLAlchemy implementations of domain ABCs
│   │   └── ingestion/           # Extensible ETL pipeline (see §7)
│   │       ├── base.py          # Extractor / Transformer / Loader / DatasetImporter contracts
│   │       ├── loader.py        # RepositoryBackedLoader — shared by every dataset
│   │       ├── registry.py      # dataset_name -> DatasetImporter lookup
│   │       ├── usda/            # extractor.py, transformer.py, importer.py (implemented)
│   │       ├── ifct/            # importer.py (skeleton, extension point)
│   │       ├── who/             # importer.py (skeleton, extension point)
│   │       └── nih/             # importer.py (skeleton, extension point)
│   └── api/
│       ├── deps.py              # composition root: Session -> Repos -> Services
│       └── v1/
│           ├── router.py        # aggregates all v1 routers
│           └── routers/
│               ├── foods.py
│               ├── nutrients.py
│               ├── biomarkers.py
│               ├── meal_plans.py     # 501 stubs — future feature
│               ├── progress.py       # 501 stubs — future feature
│               └── ingestion.py      # triggers importer runs
└── tests/
```

**Dependency direction (Clean Architecture rule):**
`api → services → domain ← infrastructure`. `domain/` never imports
`infrastructure/` or `fastapi`; `infrastructure/` implements `domain`'s
abstract interfaces. Routers depend on `services`, never on ORM models or
SQLAlchemy directly — that's why `services/dto.py` exists as the boundary.

---

## 2 & 3. Database Schema & SQLAlchemy Models

All 12 requested entities are modeled (full code in the delivered project):

| Table | Purpose | Status |
|---|---|---|
| `food_categories` | Self-referencing category tree | implemented |
| `foods` | Canonical food item, tagged with `source` + `source_ref_id` for idempotent ingestion | implemented |
| `nutrients` | Master nutrient dictionary (Iron, Vitamin D, Protein...) | implemented |
| `food_nutrients` | Amount of a nutrient per 100g of a food (association table) | implemented |
| `serving_sizes` | Human-readable portion → gram weight | implemented |
| `blood_biomarkers` | Catalog of measurable lab markers | implemented |
| `reference_ranges` | Demographic-scoped normal range per biomarker | implemented |
| `recommended_daily_allowances` | RDA per nutrient, scoped by gender/age/life-stage | implemented |
| `upper_limits` | Tolerable Upper Intake Level (UL) per nutrient | implemented |
| `users` | Placeholder identity row (**no auth**) | future stub |
| `meal_plans` / `meal_plan_items` | Generated plan + line items | future stub |
| `progress_records` | Time-series of tracked biomarker values | future stub |

Key modeling decisions:

- **UUID primary keys** (`UUIDPrimaryKeyMixin`) instead of serial integers —
  avoids collisions when independently-ingested datasets are merged, and
  doesn't leak row-count information.
- **`SourceProvenanceMixin`** (`source`, `source_ref_id`) on `foods` — a
  unique constraint on the pair is the mechanism that makes re-running an
  ingestion job an *upsert* instead of a duplicate insert.
- **"Per 100g" normalization** on `food_nutrients.amount_per_100g` — every
  source dataset reports amounts differently (per serving, per 100g, per
  cup); standardizing at write-time means the service layer never has to
  guess which unit basis a row uses.
- **Reference data is demographic-scoped, not global** — `reference_ranges`,
  `recommended_daily_allowances`, and `upper_limits` all carry
  `gender` + `age_min_years` + `age_max_years` (and `life_stage` for RDA,
  e.g. pregnancy) because a single number per nutrient/biomarker would be
  clinically wrong.
- **No business-rule columns are hardcoded** — e.g. there's no
  `is_deficient: bool` column anywhere. Deficiency status is *computed* by
  `BiomarkerService` from the stored thresholds at query time.

---

## 4. Entity-Relationship Diagram

```mermaid
erDiagram
    FOOD_CATEGORIES ||--o{ FOOD_CATEGORIES : "parent_category_id"
    FOOD_CATEGORIES ||--o{ FOODS : categorizes
    FOODS ||--o{ FOOD_NUTRIENTS : has
    FOODS ||--o{ SERVING_SIZES : has
    NUTRIENTS ||--o{ FOOD_NUTRIENTS : "quantified in"
    NUTRIENTS ||--o{ RECOMMENDED_DAILY_ALLOWANCES : "has RDA"
    NUTRIENTS ||--o{ UPPER_LIMITS : "has UL"
    NUTRIENTS ||--o{ BLOOD_BIOMARKERS : "related to"
    BLOOD_BIOMARKERS ||--o{ REFERENCE_RANGES : "has ranges"
    BLOOD_BIOMARKERS ||--o{ PROGRESS_RECORDS : "tracked as"
    USERS ||--o{ MEAL_PLANS : owns
    USERS ||--o{ PROGRESS_RECORDS : owns
    MEAL_PLANS ||--o{ MEAL_PLAN_ITEMS : contains
    FOODS ||--o{ MEAL_PLAN_ITEMS : "used in"

    FOOD_CATEGORIES {
        uuid id PK
        string name
        uuid parent_category_id FK
    }
    FOODS {
        uuid id PK
        string name
        uuid category_id FK
        string source
        string source_ref_id
        bool is_verified
    }
    NUTRIENTS {
        uuid id PK
        string name
        string unit
        string nutrient_type
    }
    FOOD_NUTRIENTS {
        uuid id PK
        uuid food_id FK
        uuid nutrient_id FK
        numeric amount_per_100g
        string source
    }
    SERVING_SIZES {
        uuid id PK
        uuid food_id FK
        string description
        numeric gram_weight
    }
    BLOOD_BIOMARKERS {
        uuid id PK
        string name
        string unit
        uuid related_nutrient_id FK
    }
    REFERENCE_RANGES {
        uuid id PK
        uuid biomarker_id FK
        string gender
        smallint age_min_years
        smallint age_max_years
        numeric low_threshold
        numeric high_threshold
    }
    RECOMMENDED_DAILY_ALLOWANCES {
        uuid id PK
        uuid nutrient_id FK
        string gender
        string life_stage
        numeric amount
    }
    UPPER_LIMITS {
        uuid id PK
        uuid nutrient_id FK
        string gender
        numeric amount
    }
    USERS {
        uuid id PK
        string email
    }
    MEAL_PLANS {
        uuid id PK
        uuid user_id FK
        date start_date
        string status
    }
    MEAL_PLAN_ITEMS {
        uuid id PK
        uuid meal_plan_id FK
        uuid food_id FK
        smallint day_number
        numeric quantity_grams
    }
    PROGRESS_RECORDS {
        uuid id PK
        uuid user_id FK
        uuid biomarker_id FK
        numeric value
        date recorded_at
    }
```

---

## 5. Repository Layer

Each aggregate has an **abstract interface in `domain/repositories/`** and a
**concrete SQLAlchemy implementation in `infrastructure/db/repositories/`**:

| Interface | Implementation | Key methods |
|---|---|---|
| `FoodRepository` | `SqlAlchemyFoodRepository` | `get_by_id`, `get_by_source_ref`, `search_by_name`, `list_by_category`, `add`, `update`, `delete` |
| `NutrientRepository` | `SqlAlchemyNutrientRepository` | `get_by_id`, `get_by_name`, `list_all`, `add` |
| `FoodNutrientRepository` | `SqlAlchemyFoodNutrientRepository` | `upsert` (ON CONFLICT DO UPDATE), `list_for_food` |
| `BiomarkerRepository` | `SqlAlchemyBiomarkerRepository` | `get_by_id`, `get_by_name`, `list_all`, `get_reference_range(biomarker_id, gender, age)` |
| `RDARepository` | `SqlAlchemyRDARepository` | `get_for_nutrient(nutrient_id, gender, age, life_stage)` |
| `UpperLimitRepository` | `SqlAlchemyUpperLimitRepository` | `get_for_nutrient(nutrient_id, gender, age)` |

Why this split matters here specifically: `get_by_source_ref` and
`upsert` exist *because* of the ingestion requirement — they're the exact
methods the pipeline needs to be idempotent, not generic CRUD filler.
Because services depend on the abstract interface, `FoodService` and
`BiomarkerService` can be unit-tested with a hand-written in-memory fake
instead of a real Postgres instance (verified in this build).

---

## 6. Service Layer

- **`FoodService`** — `get_food_detail`, `search_foods`,
  `list_foods_by_category`. Converts ORM rows to `FoodDetailDTO`/`FoodDTO`
  so the API layer never touches SQLAlchemy objects.
- **`BiomarkerService`** — `classify_value(biomarker_id, value, gender, age)`.
  Looks up the applicable `ReferenceRange` and returns one of
  `normal / borderline / low / severely_low / high`, computed against the
  stored thresholds. This is the platform's "interpretation, not diagnosis"
  boundary in code: it returns a classification label and the numbers that
  produced it, never a medical conclusion.

Both classes take repository interfaces as constructor arguments
(dependency injection) — `api/deps.py` is the only place that wires a real
`Session` into a real repository into a real service.

---

## 7. Ingestion Pipeline Architecture

Three-stage pattern, one shared final stage:

```
   Extractor            Transformer               Loader (shared)
 raw file/feed   ─▶   RawRecord   ─▶   CanonicalFoodRecord   ─▶   upsert via repos
(source-specific)    (source-specific)   (standard shape)      (source-agnostic)
```

- **`Extractor`** reads a source's native format (USDA: a directory of
  joined CSVs) and yields `RawRecord(source, source_ref_id, payload)` —
  untouched, just parsed.
- **`Transformer`** maps a `RawRecord` onto `CanonicalFoodRecord` — this is
  where source-specific quirks (nutrient name variants, units) get resolved
  via a small alias map (e.g. USDA's `"Iron, Fe"` → canonical `"Iron"`).
  Unrecognized nutrient names are *not* silently guessed; they're either
  added to the alias map or skipped and logged.
- **`Loader`** (`RepositoryBackedLoader`) takes canonical records and calls
  `FoodRepository.get_by_source_ref` / `add` / `update` and
  `FoodNutrientRepository.upsert`. This class is written once and reused by
  every dataset, because the *target* schema is the same regardless of
  where the data came from — only extraction and transformation differ.
- **`DatasetImporter`** (e.g. `UsdaFoodDataCentralImporter`) wires one
  Extractor + one Transformer + the shared Loader together and runs them in
  batches, returning an `ImportSummary` (extracted/loaded/failed counts).
- **`registry.py`** maps a dataset name string (`"usda_fdc"`, `"ifct"`,
  `"who_guidelines"`, `"nih_ods"`) to its `DatasetImporter` class. The
  `/api/v1/ingestion/{dataset_name}/import` endpoint reads this registry —
  it has zero dataset-specific code itself.

This was verified end-to-end in this build: a synthetic USDA-shaped CSV
fixture (food.csv / nutrient.csv / food_nutrient.csv / food_portion.csv)
was run through `UsdaFoodDataCentralExtractor` → `UsdaFoodDataCentralTransformer`
and produced a correctly normalized `CanonicalFoodRecord`, confirming the
join logic and alias-resolution work as designed.

---

## 8. How USDA CSV Files Become Database Rows

USDA FoodData Central's "full download" ships four relevant CSVs:
`food.csv`, `nutrient.csv`, `food_nutrient.csv`, `food_portion.csv`.

1. `UsdaFoodDataCentralExtractor` first loads `nutrient.csv` into an
   in-memory `{nutrient_id: {name, unit}}` lookup, and groups
   `food_nutrient.csv` and `food_portion.csv` rows by `fdc_id` — this
   avoids N+1 file scans while streaming `food.csv`.
2. It then streams `food.csv` row by row and yields one `RawRecord` per
   food, with `source_ref_id = fdc_id` and a `payload` containing the
   food's joined nutrient and portion rows.
3. `UsdaFoodDataCentralTransformer` converts each `RawRecord` into a
   `CanonicalFoodRecord`: nutrient names pass through `USDA_NUTRIENT_ALIASES`
   to align with the platform's canonical `Nutrient.name` values, and
   portions become `CanonicalServingSize` entries.
4. `RepositoryBackedLoader` looks up `Food` by `(source="usda_fdc",
   source_ref_id=fdc_id)`. If absent, it inserts; if present, it updates —
   so re-importing an updated USDA release safely refreshes existing rows
   instead of duplicating them. For each nutrient amount, it resolves the
   `Nutrient` row by canonical name and `FoodNutrientRepository.upsert`s the
   `(food_id, nutrient_id)` amount using `INSERT ... ON CONFLICT DO UPDATE`.

---

## 9. How Future Datasets Plug In

Adding IFCT, WHO, or NIH data requires **no changes to existing code** —
only new files following the established shape:

1. **Food-composition-style sources (like IFCT)**: implement an
   `Extractor` (parse IFCT's native XLSX/CSV into `RawRecord`s) and a
   `Transformer` (map IFCT's nutrient labels through a new alias map into
   `CanonicalFoodRecord`), then wire both into a `DatasetImporter` that
   reuses the existing `RepositoryBackedLoader` unchanged — see
   `infrastructure/ingestion/ifct/importer.py`, which is scaffolded with
   this exact seam and a `NotImplementedError` marking where real parsing
   goes once the source file layout is finalized.
2. **Guideline-style sources (WHO, NIH ODS)**: these populate
   `ReferenceRange` / `RecommendedDailyAllowance` / `UpperLimit` instead of
   `Food`/`FoodNutrient`. They follow the same Extract → Transform → Load
   shape, but need a second Loader variant targeting those tables (the
   interface stays `Loader.load(records)`; only what it upserts changes).
   Skeletons for both are in `infrastructure/ingestion/who/` and
   `infrastructure/ingestion/nih/`.
3. **Registration**: once implemented, add one line to
   `DATASET_IMPORTERS` in `registry.py`. The ingestion API endpoint,
   background-task execution, and summary reporting require zero changes.

This is the Open/Closed Principle applied directly to the ingestion layer:
open for extension (new importer classes), closed for modification (the
API route, the shared Loader, and every existing importer stay untouched).

---

## 10. REST API Structure (endpoints only)

```
GET    /health

GET    /api/v1/foods?q=&limit=&offset=              search foods by name
GET    /api/v1/foods/{food_id}                       food detail incl. nutrients
GET    /api/v1/foods/category/{category_id}          list foods in a category

GET    /api/v1/nutrients?limit=&offset=               list nutrient dictionary
GET    /api/v1/nutrients/{nutrient_id}                 nutrient detail

POST   /api/v1/biomarkers/{biomarker_id}/classify      classify a reported value
                                                         body: {value, gender, age_years}

GET    /api/v1/meal-plans                              [501 — future feature]
POST   /api/v1/meal-plans                               [501 — future feature]
GET    /api/v1/meal-plans/{meal_plan_id}                [501 — future feature]

GET    /api/v1/progress/{user_id}/trends                [501 — future feature]

GET    /api/v1/ingestion/datasets                       list registered importers
POST   /api/v1/ingestion/{dataset_name}/import           trigger an ingestion run
                                                          (internal/admin — no auth yet)
```

Not yet exposed on purpose (require capabilities out of this task's
scope): OCR/blood-report upload, the recommendation engine, and any
user-profile or authentication endpoints.

---

## 11. Architectural Decisions — Rationale

- **Clean Architecture + Repository Pattern**: chosen because the platform's
  core value (nutrition interpretation logic) must stay testable and stable
  even as the data sources and possibly the database itself evolve. Domain
  code depends on abstractions; infrastructure depends on domain — never
  the reverse.
- **Service layer, not "fat routers"**: every router in this codebase is a
  thin adapter — parse request, call a service method, map exceptions to
  HTTP status codes. No SQL or nutrition logic appears in `api/v1/routers/*`.
- **DTOs as the API boundary**: `services/dto.py` Pydantic models are the
  only shape routers return. This means SQLAlchemy relationship-loading
  quirks (lazy loading, session lifetime) never leak into HTTP responses.
- **UUID + provenance-first schema design**: driven directly by the
  multi-source ingestion requirement — every food-composition table can be
  safely re-imported, merged, or partially populated from an incomplete
  dataset without integrity problems.
- **Demographic-scoped reference data instead of flat lookup tables**:
  reflects that RDA/UL/reference ranges are genuinely different by
  age/gender/life-stage in the source guidelines (WHO, NIH) — flattening
  this would have been a correctness bug baked into the schema.
- **No hardcoded thresholds anywhere in code**: `BiomarkerService`'s only
  hardcoded value is the 5%-of-span "borderline" margin, explicitly called
  out in a comment as a placeholder policy constant that belongs in
  `Settings` once product defines the real clinical rule — everything
  else is a database lookup.
- **Future tables (`users`, `meal_plans`, `progress_records`) exist now,
  intentionally shallow**: this avoids an Alembic migration that adds
  foreign keys to a not-yet-existing `users` table later, while making
  zero claims about auth, ownership enforcement, or business rules for
  those features.

---

## 12. Module Responsibilities (summary table)

| Module | Responsibility | Must NOT contain |
|---|---|---|
| `api/v1/routers/*` | HTTP parsing, status-code mapping | business logic, SQL |
| `api/deps.py` | Wire Session → Repository → Service | route handlers |
| `services/*` | Orchestrate repositories, compute derived values (classification), map to DTOs | SQLAlchemy imports, HTTP concerns |
| `domain/repositories/*` | Define storage contracts as ABCs | any SQLAlchemy/DB import |
| `infrastructure/db/models/*` | ORM schema definition | query logic beyond relationships |
| `infrastructure/db/repositories/*` | Implement domain ABCs with SQLAlchemy | business/derived logic |
| `infrastructure/ingestion/*` | Extract/transform/load external datasets | serving HTTP requests |
| `core/config.py`, `core/database.py` | Environment + engine/session setup | anything domain-specific |

---

## 13. Project Roadmap

**Phase 0 — Foundation (this deliverable)**
Folder structure, schema, models, migrations, repository/service layers,
ingestion pipeline skeletons, REST API surface (foods/nutrients/biomarkers
implemented; meal-plans/progress stubbed).

**Phase 1 — Reference Data Population**
Implement IFCT extractor/transformer; implement a `ReferenceDataLoader`
variant and WHO/NIH importers for RDA/UL/ReferenceRange. Populate all four
sources against a real Postgres instance and validate row counts/spot
checks — no manual data entry.

**Phase 2 — User Profile & Auth**
Introduce real authentication (out of scope here by design) and flesh out
`User` beyond the placeholder; add profile fields (diet preference, medical
conditions, allergies) called out in the product spec.

**Phase 3 — Blood Report Ingestion**
OCR/PDF/image upload pipeline for lab reports, manual-entry fallback, and
persistence of extracted biomarker values feeding `BiomarkerService`.

**Phase 4 — Recommendation Engine**
Rule-based + nutritional-knowledge-base + ranking-model hybrid described in
the product spec, built on top of the Phase 0–1 data layer (food rankings
by nutrient concentration, bioavailability, interactions, safety limits).

**Phase 5 — Meal Plan Generation & Progress Tracking**
Implement the `meal_plans`/`meal_plan_items` and `progress_records`
business logic behind the already-scaffolded endpoints.

---

## 14. Recommended Development Order

1. Stand up Postgres, run `alembic upgrade head`, confirm schema.
2. Implement and run the USDA importer against the real dataset; verify
   `foods`/`nutrients`/`food_nutrients` population.
3. Implement WHO/NIH reference-data loader + importers; populate
   `reference_ranges` / `recommended_daily_allowances` / `upper_limits`.
4. Implement IFCT importer for Indian food coverage.
5. Write repository/service unit tests against the now-real data shape
   (fakes were used in this phase since no DB was provisioned here).
6. Build out `foods`/`nutrients`/`biomarkers` endpoints' integration tests
   with a test database.
7. Only then begin Phase 2 (auth) and Phase 3+ (OCR, recommendation engine,
   meal plans) — each depends on this foundation being data-correct first.
