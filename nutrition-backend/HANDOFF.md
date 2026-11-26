> **Superseded for current status by `../HANDOFF.md`** (living handoff, includes the session-1 runtime audit). This file remains the original phase-by-phase build log.

# PROJECT HANDOFF — AI-Powered Personalized Nutrition Recommendation Platform

Paste this entire document as your first message (or attach as a file) to the
new model session, along with the `nutrition-backend.zip` project archive.

---

## 1. What this project is

A backend-only (no UI) FastAPI platform that:
- Interprets blood biomarker values against reference ranges (Normal/Borderline/Low/Severely Low — **never diagnoses**)
- Maps abnormal biomarkers to nutrient deficiency/excess signals
- Ranks foods as recommendations using a data-driven, explainable, confidence-scored engine
- Is built on a scientific knowledge base (RDA, UL, interactions, symptoms, etc.) imported via ETL from real datasets, not hardcoded

## 2. Tech stack (fixed — do not change)

- FastAPI, Python 3.12
- PostgreSQL + SQLAlchemy 2.0 (declarative, `Mapped[...]` style)
- Alembic for migrations
- Pydantic v2 for validation/DTOs
- uv as package manager
- Pytest for testing
- Clean Architecture + Repository Pattern (strict layering — see §4)

## 3. Non-negotiable rules given by the project owner (apply to every future phase)

- Do not redesign the existing architecture.
- Do not rewrite existing modules unless strictly necessary (and justify it when you do).
- Integrate new work with the current codebase — don't build parallel/duplicate systems.
- Follow the existing coding style and Clean Architecture layering exactly.
- **Never hardcode scientific values** (RDA numbers, thresholds, clinical facts). Everything nutrition-related must come from the database, populated via ETL from real sources. (Taxonomy/naming-correspondence, e.g. "Thiamine = Vitamin B1", is fine to hardcode — that's not a scientific value, it's a synonym mapping.)
- All recommendation logic must be data-driven from the knowledge base — no shortcuts.
- Every recommendation must be explainable and traceable to its source (see the existing Explainability Engine + provenance/`knowledge_source_id` system).
- Add tests for every new feature. Use in-memory fake repositories for unit tests (no live DB available in most sandboxes — see §8).
- Authentication now exists (Phase 7, §6g) — `get_current_user`/`require_admin` in `api/deps.py`. It is **not yet applied to any endpoint outside `GET /auth/me`** — wiring it onto other routers (starting with the admin ingestion endpoints, Phase 8) is deliberate, incremental future work, not an oversight.
- No frontend, ever, in this project.
- **Do not fabricate/mock nutrition or clinical data.** If real source data is ambiguous or missing, document the gap — do not guess.
- Work **phase by phase**, not all at once. After each phase: implement code, update models/migrations if needed, add tests, verify the app boots, and summarize (files created/modified, tests added, remaining work) before proceeding.

## 4. Architecture layout (must be preserved exactly)

```
src/app/
├── main.py                  # FastAPI app entrypoint
├── core/                    # config.py (Settings), database.py (engine/session/Base)
├── domain/
│   ├── entities/            # (reserved, currently empty)
│   ├── repositories/        # ABSTRACT interfaces only — zero SQLAlchemy imports
│   └── services/            # (reserved, currently empty)
├── services/                 # application/service layer — orchestration + DTOs
│   ├── dto.py, food_service.py, biomarker_service.py
│   └── nutrition_intelligence/   # the Nutrition Intelligence Layer (see §6)
├── infrastructure/
│   ├── db/
│   │   ├── models/           # SQLAlchemy ORM models, one file per aggregate
│   │   └── repositories/     # CONCRETE SqlAlchemy implementations of domain ABCs
│   └── ingestion/            # ETL pipelines (see §7)
│       ├── base.py           # Extractor/Transformer/Loader/DatasetImporter contracts
│       ├── loader.py         # RepositoryBackedLoader (shared food-composition loader)
│       ├── registry.py       # dataset_name -> DatasetImporter lookup
│       ├── usda/, ifct/      # food-composition importers
│       └── reference_data/   # knowledge-base dataset importers (the 10+ datasets)
└── api/
    ├── deps.py                # composition root — wires Session -> Repos -> Services
    └── v1/routers/            # thin routers, no business logic
```

**Dependency direction**: `api → services → domain ← infrastructure`. Domain never imports infrastructure or FastAPI. Routers never touch SQLAlchemy directly — only DTOs from `services/`.

**Established patterns to keep following**:
- Every repository: abstract interface in `domain/repositories/`, `SqlAlchemy*` implementation in `infrastructure/db/repositories/`, wired via `api/deps.py`.
- Every ETL dataset: a Pydantic row-validation schema in `row_schemas.py` (or a dedicated file for wide-format sources), a reader (`ReferenceDataCsvReader` / `ReferenceDataExcelReader`), an importer implementing `DatasetImporter`, wired via `deps.py` + a router endpoint in `knowledge_ingestion.py`.
- Every dataset table carries a `source: str` (short label) **and** a nullable `knowledge_source_id` FK to `knowledge_sources` (structured provenance — dataset name, publisher, version, retrieved date, checksum). `knowledge_import_batches` tracks each ETL run's row counts/status.

## 5. What's fully built and verified (do not rebuild)

### Backend foundation (Phase 0)
12 core tables: `foods`, `food_categories`, `nutrients`, `food_nutrients`, `serving_sizes`, `blood_biomarkers`, `reference_ranges`, `recommended_daily_allowances`, `upper_limits`, `users` (placeholder), `meal_plans`/`meal_plan_items` (future stub), `progress_records` (future stub). USDA food-composition importer (Extractor/Transformer/Loader pattern) fully working.

### Nutrition Intelligence Layer
- `BiomarkerInterpreter` — classifies readings (wraps `BiomarkerService`)
- `NutrientSignalMapper` — aggregates biomarker evidence into nutrient deficiency/excess signals via `BiomarkerNutrientMapping` (many-to-many, with `direction` + `inference_strength`)
- `NutrientKnowledgeService` — assembles full nutrient profile (RDA/UL/symptoms/bioavailability/top food sources/references)
- `InteractionService` — nutrient/substance interaction lookups
- **Food Ranking Engine**: `SafetyFilter[]` (allergen/religious/lifestyle/pregnancy/medical/UL — always deterministic, never ML) + pluggable `FoodRankingStrategy` (currently `RuleBasedRankingStrategy`; designed so an `MLRankingStrategy` can be swapped in later via one line in `deps.py`, no other changes needed)
- `ExplainabilityEngine` — curates raw scoring reasons into a capped, impact-sorted list
- `ConfidenceScorer` — structural confidence based on data completeness, not a model's self-reported certainty
- `NutritionRecommendationService` — top-level orchestrator tying it all together
- New tables: `biomarker_nutrient_mappings`, `nutrient_deficiency_symptoms`, `nutrient_excess_symptoms`, `nutrient_bioavailability_profiles`, `scientific_references`+`nutrient_references`, `substances`, `nutrient_interactions`, `dietary_tags`+`food_dietary_tags`

### Scientific Knowledge Base (10 datasets — architecture phase)
Schema + models + migrations + Pydantic validation for all 10: Biomarker Reference Ranges, Biomarker→Nutrient Mapping, Serving Sizes, Food Interactions, Drug-Food Interactions, Deficiency Symptoms, Toxicity Symptoms, Disease-Specific Nutrition Rules, Food Aliases, Knowledge Registry. New tables: `knowledge_sources`, `knowledge_import_batches`, `food_interactions`, `drug_food_interactions`, `medical_conditions`+`condition_nutrient_rules`+`condition_food_rules`, `food_aliases`.

**Total: 31 database tables**, all registered on `Base.metadata`, `configure_mappers()` passes (all relationships resolve).

## 6. Phase 1 (Knowledge Base ETL completion) — IN PROGRESS, this is where you resume

The project owner uploaded two real files this session:
- `ICMR_NIN_2020_Nutrient_Guidelines_Comprehensive_v5.xlsx` (11 sheets: EAR, RDA, UL, balanced diets, key micronutrients)
- `Prsonal_Recommendationf.xlsx` (8 sheets: food, food_aliases, food_interaction, Master Database, nutrients, serving size, toxicity_symptomps, Deficiency_Symptomps)

Both are copied into the project at `sample_data/real_datasets/`:
- `nutrition_master_dataset.xlsx` (was `Prsonal_Recommendationf.xlsx`)
- `icmr_nin_2020_guidelines.xlsx` (was `ICMR_NIN...xlsx`)

### Built and verified against the REAL data this session (all via in-memory fake repos — no live DB in sandbox):

| Component | File(s) | Result against real data |
|---|---|---|
| Excel reading support | `infrastructure/ingestion/reference_data/generic_csv_loader.py` (rewrote — now `ReferenceDataCsvReader` + `ReferenceDataExcelReader`, both funnel through `_validate_rows`, both support `column_mapping` param) | n/a (infra) |
| Nutrient Catalog importer | `nutrient_catalog_importer.py` | 30/30 nutrients loaded |
| IFCT food-composition importer | `infrastructure/ingestion/ifct/extractor.py` + `transformer.py` (replaced stub) + existing `importer.py` (rewritten) | **528/528 foods, 12,741 nutrient facts, 19 food categories** correctly resolved |
| ICMR demographic label parser | `icmr_demographic_parser.py` | 33/33 real labels parsed correctly (handles "Adult Men >18y", "Pregnant woman (2nd Trimester)", "Lactation 0-6m", "Boys 10-12y", split-column "Infants"/"0-6 m", etc.) |
| ICMR RDA importer | `icmr_rda_ul_importer.py` (`IcmrRdaImporter`) | 328 rows loaded across all demographics/activity levels |
| ICMR Upper Limit importer | `icmr_rda_ul_importer.py` (`IcmrUpperLimitImporter`) | 130 rows loaded (dedupes activity-level-identical rows) |
| Food Interaction importer (real shape) | `food_interaction_source_importer.py` | 12/12 rows — 11 → `nutrient_interactions`, 1 correctly auto-routed to `drug_food_interactions` (Vitamin K + Warfarin, severity inferred from evidence text) |
| Wide-format Deficiency Symptom importer | `wide_symptom_importer.py` (`WideDeficiencySymptomImporter`) | 72/72 loaded (explodes Mild/Moderate/Severe columns into 3 rows) |
| Wide-format Toxicity Symptom importer | `wide_symptom_importer.py` (`WideToxicitySymptomImporter`) | 24/24 loaded (single ungraded column, severity defaults to "moderate", documented as a source limitation not a guess) |
| Wide-format Food Alias importer | `wide_food_alias_importer.py` | **0/31 loaded — see gap below** |

### New repositories added this session (small, additive gaps found while wiring real data)
- `FoodCategoryRepository` (`domain/repositories/food_category_repository.py` + impl) — **fixes a real pre-existing bug**: `RepositoryBackedLoader` was silently dropping `category_name` for every food ever imported (including the original USDA importer from Phase 0). Now wired via optional constructor param, backward compatible.
- `SubstanceRepository` (`domain/repositories/substance_repository.py` + impl) — resolves/creates non-nutrient interacting agents (Tea, Phytates, Warfarin, etc.) by name.
- Added `add()`/write methods to: `RDARepository`, `UpperLimitRepository`, `InteractionRepository`, `BiomarkerNutrientMappingRepository`, `NutrientSymptomRepository` — these previously only had read methods (no importer had ever targeted them).

### Schema changes this session — `alembic/versions/0004_phase1_etl_completion.py`
- `nutrient_deficiency_symptoms.symptom` and `nutrient_excess_symptoms.symptom`: VARCHAR(200)→VARCHAR(500) (real NIH-ODS text is longer than assumed)
- `nutrient_interactions.source` and `drug_food_interactions.source`: VARCHAR(50)→VARCHAR(255) (real citations are long, e.g. "NIH Office of Dietary Supplements — Iron: Fact Sheet for Health Professionals")
- `recommended_daily_allowances.activity_level` (new, nullable VARCHAR(20)) — ICMR genuinely varies RDA by Sedentary/Moderate/Heavy; this dimension didn't exist before
- `upper_limits.life_stage` (new, nullable VARCHAR(50)) — ICMR has distinct UL for pregnancy/lactation, mirrors RDA's existing field
- `recommended_daily_allowances.knowledge_source_id` and `upper_limits.knowledge_source_id` (new, nullable FK) — these two tables predate the Knowledge Registry system and never got retrofitted

**Total tables now: 31** (unchanged count — this migration only alters/adds columns, no new tables).

### Known, honestly-documented gaps (do NOT silently "fix" these by guessing — surface to the project owner or ask before deciding)

1. **Food Aliases can't currently link (0/31 loaded)**: the `food_aliases` sheet uses colloquial names ("Brinjal", "Bengal gram"); the `Master Database` sheet (which seeded `foods`) uses formal names ("Amaranth seed, black (Amaranthus cruentus)"). **Zero exact string matches, no shared food code between the two files.** Fuzzy matching was deliberately NOT built — that risks silently wrong links to food data. Needs either a shared Food Code column added to one of the source files, or a manually reviewed name-mapping table.
2. **Serving sizes**: the `serving size` sheet's weight column is free text — `"150 g cooked (~50 g raw rice)"`, `"30-40 g raw flour"`. Not a clean float. No importer was built for this; a naive regex parser was deliberately avoided (ambiguous which number is "the" answer). Needs source cleanup or an explicit, reviewed parsing convention.
3. **Drug-Food Interactions** and **Disease-Specific Nutrition Rules** (2 of the original 10 KB datasets): schema/model/migration/Pydantic validation exist and are tested with synthetic fixtures, but no real source data has been provided for either, so no importer is wired against real data. (Note: one drug-food row *did* get populated as a side effect of the Food Interaction importer's routing logic — the Warfarin row. That's real, tested data, not synthetic.)
4. **Nothing in this entire project has been run against a live PostgreSQL instance.** No DB is available in this sandbox. All ETL verification above used hand-written in-memory fake repositories implementing the same abstract interfaces the real `SqlAlchemy*` repositories implement. The migrations (0001-0004) compile and their `upgrade()`/`downgrade()` functions import cleanly, but have never executed against real Postgres. **This should be the first thing verified in the new session if a Postgres instance becomes available** (`alembic upgrade head`, then run the importers via the actual API endpoints against `sample_data/real_datasets/*.xlsx`).

### Phase 1 TODO list — CLOSED this session
- Pytest tests written for all of last session's new ETL code: `tests/test_reference_data_readers.py`, `tests/test_icmr_importers.py`, `tests/test_wide_format_importers.py`, `tests/test_ifct_ingestion.py`, `tests/test_repositories_and_pipeline.py` (the last one is the consolidated Nutrient Catalog → RDA → UL → Deficiency → Toxicity end-to-end pipeline test). All use in-memory fakes, same pattern as before.
- **IMPORTANT CAVEAT**: the sandbox that wrote these tests had **no network access and none of the project's real dependencies installed** (no pydantic/sqlalchemy/fastapi/alembic/pytest — only openpyxl/pandas happened to be present). These tests are only verified via `python -m py_compile` (syntax), **never actually executed**. Unlike every prior session's fake-repo tests (which were run and passed), these are unverified against the real stack. **Run `PYTHONPATH=src python -m pytest tests/ -q` as the very first thing in the next session** — there's a real chance a fake-repo constructor signature or fixture shape needs a small fix once actually executed.
- Router/`api/deps.py` wiring still hasn't been exercised via an actual HTTP request (unchanged from before).
- **Found and fixed a real pre-existing bug** while wiring Phase 2 (below): `api/deps.py`'s `get_food_interaction_source_importer` referenced `SqlAlchemyDrugFoodInteractionRepository` without importing it — a guaranteed `NameError` the moment that endpoint was ever hit. Fixed by adding the import. This was never caught because no HTTP request has ever been made against this endpoint (see previous bullet) — another reason live/HTTP verification is overdue.

## 6b. Phase 2 — Blood Report Processing (built + statically re-reviewed this session — see §8 caveat: STILL NEVER EXECUTED)

Scope interpreted as: accept a **structured** blood report submission (named biomarker readings — no OCR/document parsing; that would be a separate concern if ever added), resolve each line item against the existing `BloodBiomarker` catalog, validate it, persist the report (including failed entries, so nothing silently vanishes), and reuse the **existing** Nutrition Intelligence Layer (`BiomarkerInterpreter` + `NutrientSignalMapper`) to classify/map only what resolved cleanly — no interpretation logic was duplicated.

**New files:**
- `infrastructure/db/models/blood_report.py` — `BloodReport` (header: user_id, report_date, source_label, notes) + `BloodReportEntry` (raw_biomarker_name, raw_value, raw_unit, nullable biomarker_id, status enum, error_message), cascade relationship, same pattern as `MealPlan`/`MealPlanItem`
- `domain/repositories/blood_report_repository.py` + `infrastructure/db/repositories/blood_report_repository_impl.py`
- `services/blood_report_dto.py` — `RawBiomarkerEntryDTO`, `BloodReportEntryResultDTO`, `BloodReportProcessingResultDTO`
- `services/blood_report_service.py` — `BloodReportProcessingService.process_report(...)` and `.get_report(...)`
- `api/v1/routers/blood_reports.py` — `POST /blood-reports`, `GET /blood-reports/{id}?gender=&age_years=`
- `alembic/versions/0005_blood_report_processing.py` — adds `blood_reports` + `blood_report_entries` (**total tables: 33**)
- `tests/test_blood_report_service.py`

**Design decisions worth knowing:**
- **Name resolution**: exact match via `BiomarkerRepository.get_by_name`, then a case-insensitive fallback scan. No fuzzy matching — consistent with this project's stance on the food-alias gap (§6 item 1). An unresolved name is stored as `status="unresolved_name"` with the raw name preserved, never dropped or guessed.
- **Unit validation**: reported unit must match the catalog's unit for that biomarker exactly (case-insensitive). **No automatic unit conversion is performed** — a wrong guessed conversion factor (e.g. mmol/mol vs. % for HbA1c) would be worse than surfacing the mismatch. Mismatched entries are stored as `status="unit_mismatch"` and excluded from classification.
- **Classification is never persisted**, matching the existing `BiomarkerService`/`POST /biomarkers/{id}/classify` design — it's demographic-dependent (gender/age), so `GET /blood-reports/{id}` requires `gender`/`age_years` query params and recomputes on demand from the stored resolved entries.
- **Deliberately NOT linked to `progress_records` yet** (Phase 6, not started, no repository exists for it). Wiring that link is Phase 6's job as an additive migration, matching how this project already extended RDA/UL with `knowledge_source_id` after the fact rather than building ahead of an unstarted phase.

### Second-pass review this session (the project owner asked for full test-suite + integration verification; the sandbox still had no network/deps to actually do that — see §8 — so instead a much deeper *static* trace was done, and it found real bugs)

**Bugs found and fixed:**
1. **Migration 0005 didn't follow this project's established enum convention.** Every prior migration (0001-0003) declares `sa.Enum(...)` as a module-level constant, calls `enum.create(bind, checkfirst=True)` explicitly in `upgrade()`, and `enum.drop(bind, checkfirst=True)` in `downgrade()`. My original 0005 instead inlined the `Enum` inside the column definition and used raw `op.execute("DROP TYPE IF EXISTS ...")`. Functionally it likely would have worked, but it violated the "follow existing coding style exactly" rule and would have been the only migration in the project doing it differently. **Fixed**: rewrote 0005 to use the same `MODULE_CONSTANT.create(bind, checkfirst=True)` / `.drop(bind, checkfirst=True)` pattern as 0001-0003.
2. **`BloodReportProcessingService` broke the composition-root convention.** Every other service that needs `BiomarkerInterpreter` (see `get_recommendation_service` in `deps.py`) receives an already-built `BiomarkerInterpreter` from `deps.py`. My service instead accepted a raw `BiomarkerService` and built `BiomarkerInterpreter(biomarker_service)` internally — not a logic duplication, but a real deviation from how this codebase composes services. **Fixed**: `BloodReportProcessingService.__init__` now takes `biomarker_interpreter: BiomarkerInterpreter` directly; `deps.py`'s `get_blood_report_service` builds it and passes it in, mirroring `get_recommendation_service` exactly. `tests/test_blood_report_service.py` updated to match.
3. **Two test fakes in `test_blood_report_service.py` were missing abstract methods** and would have raised `TypeError: Can't instantiate abstract class ... with abstract method ...` the instant the test module ran: `FakeBiomarkerRepo` was missing `add_reference_range` (required by `BiomarkerRepository`), and `FakeMappingRepo` was missing `add` (required by `BiomarkerNutrientMappingRepository`). **Fixed**: both methods added with minimal correct implementations.

**How these were found** (worth keeping as a technique for future sessions without a live Python environment): three purpose-built static checks, since real execution wasn't possible —
- Manual column-by-column trace of the model against the migration.
- Manual trace of the established enum-handling pattern across all prior migrations, compared line-by-line against the new one.
- A small AST-based script scanning every function body in `src/` for names loaded but never imported/assigned/parameter-bound at any enclosing scope (would have caught the earlier `SqlAlchemyDrugFoodInteractionRepository` missing-import bug — validated by deliberately reintroducing that bug and confirming the script flagged it, then restoring the fix). Result on the current tree: **0 issues**.
- A second AST-based script cross-referencing every `Fake*Repo` class in `tests/` against its parent ABC's `@abstractmethod` set, flagging any fake missing a required method. Found the two bugs above; **0 issues** after fixing them.

**What is still genuinely NOT verified (this matters — read before calling Phase 2 "production-ready"):**
- **Nothing has been executed.** Not `pytest`, not `alembic upgrade head` against a real Postgres, not a single HTTP request against a running server. This sandbox still has no network access and none of `pydantic`/`sqlalchemy`/`fastapi`/`alembic`/`pytest` installed (only `openpyxl`/`pandas`) — confirmed again this session; `pip install` still fails with no matching distribution.
- The static checks above catch a real, useful class of bugs (missing imports, ABC contract violations, migration/model column drift) but **cannot** catch: actual SQL execution errors, FastAPI request/response validation edge cases, SQLAlchemy relationship/session behavior, or logic errors in code paths the checks don't specifically model.
- **Phase 2 cannot be honestly called "production-ready" without at least one real `pytest` run and one real `alembic upgrade head` against Postgres.** That should be the very first thing done in an environment that has them.

**Still open for Phase 2:**
- Not run against a live server or Postgres (same sandbox limitation as everything else — see §8).
- No test exists yet for the actual HTTP layer (`blood_reports.py` router) — only the service layer has fake-repo tests.

## 6c. Phase 3 — Recommendation Engine (reviewed + gap-tested this session — see §8 caveat: STILL NEVER EXECUTED)

**Scope, per the project owner's explicit instruction**: reuse the existing Nutrition Intelligence Layer (`BiomarkerInterpreter`, `NutrientSignalMapper`, `CandidateAssembler`, `FoodRankingEngine`, safety filters, `ExplainabilityEngine`, `ConfidenceScorer`, `NutritionRecommendationService`) — do not redesign or duplicate any of it.

**What was found on inspection: this layer was already fully built and already fully wired.** `NutritionRecommendationService` (the orchestrator), both API endpoints (`POST /recommendations/from-biomarkers`, `POST /recommendations/from-priorities`), and `get_recommendation_service` in `deps.py` all existed before this session and, on a full line-by-line trace of every constructor call, every method signature, every model/DTO field referenced — **no bugs were found and no source file needed to change.** This is a different outcome than Phase 2's review (which found 3 real bugs) — worth noting because it means the Nutrition Intelligence Layer was built more carefully originally than Phase 2's Blood Report Processing was, not that this review was less thorough (the same trace-every-signature method was used, plus the same AST-based static scripts).

**What the trace covered** (all in `services/nutrition_intelligence/`): `dto.py`, `ranking/ports.py`, `ranking/engine.py`, `ranking/safety_filters.py` (all 5: Allergen, Religious, Lifestyle, Pregnancy, Medical, plus UpperLimit), `ranking/rule_based_strategy.py`, `confidence.py`, `explainability.py`, `candidate_assembler.py`, `interaction_service.py`, `recommendation_service.py` — each checked against the domain repository ABCs and ORM models it depends on (`Food`, `FoodNutrient`, `DietaryTag`/`FoodDietaryTag`, `NutrientInteraction`, `NutrientBioavailabilityProfile`).

**The real gap found: test coverage, not logic.** Before this session, `tests/test_food_ranking_engine.py` covered the ranking engine + 2 of 5 safety filters (Allergen, Religious) + explainability + confidence, and `tests/test_nutrient_signal_mapper.py` covered the mapper — but **`NutritionRecommendationService` itself (the actual orchestrator the API calls) had zero tests**, and 3 of 5 safety filters (Lifestyle, Medical, UpperLimit) and `CandidateAssembler` had zero tests. Closed this session:

- `tests/test_recommendation_service.py` — orchestrator-level tests using the **real** `BiomarkerInterpreter`/`NutrientSignalMapper`/`FoodRankingEngine`/real safety filters/`RuleBasedRankingStrategy`/`ExplainabilityEngine`/`ConfidenceScorer` wired against fake repositories (deliberate choice — mocking every collaborator would only prove the orchestrator calls mocks, not that the real pieces compose correctly together). Covers: full biomarker→recommendation pipeline, normal-reading edge case, allergen exclusion end-to-end, the explicit-priorities entry point, `top_n`, and bioavailability/interaction data flowing into both score and confidence.
- `tests/test_safety_filters_extended.py` — `LifestyleRestrictionFilter`, `MedicalContraindicationFilter`, `UpperLimitSafetyFilter` (caution vs. exclusion distinction, direction filtering, missing-data handling).
- `tests/test_candidate_assembler.py` — `assemble_by_ids` (full shape, missing food_id handled gracefully, empty nutrient/tag defaults) and `assemble_by_category`.

**Static verification performed** (same method as Phase 2, re-run after every change):
- Full `python -m py_compile` across `src/`, `tests/`, `alembic/` — clean.
- AST-based undefined-name scan across all of `src/` — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` (every `Fake*Repo` checked against its parent ABC's `@abstractmethod` set) — 0 issues, including the 8 new fake repo classes added this session.
- Manual signature trace: every constructor call and method call in the 3 new test files checked against the actual class/ABC definitions it targets (not assumed from memory).

**Known runtime assumptions this static review cannot confirm:**
- Pydantic v2's actual coercion behavior for the DTOs (e.g. `float` fields receiving `Decimal` from SQLAlchemy `Numeric` columns) is assumed consistent with Phase 2's documented assumption, not independently re-verified — same class of risk.
- `RuleBasedRankingStrategy`'s arithmetic (weighted sums, the diminishing-returns cap) was traced by hand for the specific numeric examples used in the new tests, not verified by executing them — a hand-arithmetic error is possible even though the trace was careful.
- FastAPI's actual request/response validation for `RecommendFromBiomarkersRequest`/`RecommendWithPrioritiesRequest` (e.g. whether `UserNutritionContext | None` with nested lists deserializes exactly as assumed) is unverified — no HTTP layer test exists for `recommendations.py` yet.

**Remaining work for Phase 3:**
- No HTTP-layer test exists for `api/v1/routers/recommendations.py` (same situation as `blood_reports.py` in Phase 2) — only the service layer has tests.
- Nothing in this phase has been executed — not even once. First real run should cover: `pytest tests/test_recommendation_service.py tests/test_safety_filters_extended.py tests/test_candidate_assembler.py -v`, then the full suite, then a real HTTP request against both `/recommendations` endpoints.
- **This phase cannot be called production-ready until that happens.**

## 6d. Phase 4 — Serving Size Calculator (built this session — see §8 caveat: STILL NEVER EXECUTED)

**Scope, per the project owner's explicit instruction**: convert nutrient-based recommendations into practical household serving sizes, reusing the recommendation engine/IFCT database/serving_sizes dataset — do not duplicate recommendation logic, do not redesign anything in `nutrition_intelligence/`.

**Integration point identified before writing code**: `NutritionRecommendationService` returns `list[FoodRecommendation]` (food_id, name, score, reasons, confidence) — deliberately no gram amounts or absolute nutrient targets. That gap (score → real-world quantity) was unaddressed territory, not an existing feature to duplicate. The new code sits strictly downstream: it consumes `FoodRecommendation` and `NutrientPriority` (the ranking engine's own DTOs, imported directly, never re-declared) and produces servings. **Zero files in `services/nutrition_intelligence/` were touched.**

**New package**: `services/serving_size/`
- `dto.py` — `NutrientContributionDTO`, `HouseholdMeasureDTO`, `ServingSizeBreakdown` (satisfies requirement 8's explainability shape: food / nutrient contribution / required quantity / household measure / calculation summary)
- `calculator.py` — `ServingSizeCalculator`: the atomic per-(food, nutrient) operation — fetches composition via the existing `FoodNutrientRepository` (same repo `CandidateAssembler` already uses — same IFCT-backed data), computes grams needed, **caps by Upper Limit via the existing `UpperLimitRepository`** (same repo `UpperLimitSafetyFilter` already uses, reused for a different non-duplicate purpose — capping a quantity rather than filtering a candidate), then rounds to a real `ServingSize` row via the existing `ServingSizeRepository` (built in an earlier phase, never previously used by any code path — this is its first consumer)
- `service.py` — `ServingSizeService`: the orchestrator. Takes `list[FoodRecommendation]` + `list[NutrientPriority]` straight from the recommendation engine's output shape, resolves each "increase"-direction priority's absolute target via the existing `RDARepository`, and calls the calculator once per (recommended food, priority) pair

**New API**: `POST /serving-sizes/calculate` (`api/v1/routers/serving_sizes.py`) — request body takes `recommendations: list[FoodRecommendation]` and `nutrient_priorities: list[NutrientPriority]` verbatim (the client is expected to pass through whatever `/recommendations/*` just returned), plus `gender`/`age_years`.

**Design decisions worth knowing:**
- **"limit"-direction priorities are silently skipped**, not sized. Computing "how much of X to eat to approach a limit" isn't a meaningful operation this calculator should own — that territory (excluding/flagging foods that risk a limit) already belongs to `UpperLimitSafetyFilter`/`MedicalContraindicationFilter` in the ranking engine. Sizing only ever answers "how much to reach a target you want more of."
- **A food that doesn't actually contain the target nutrient produces no breakdown** (`calculate_for_food` returns `None`, silently filtered out by the service) — never a fabricated quantity.
- **No RDA on file for a nutrient/demographic → that priority is skipped entirely**, not defaulted to some assumed value — consistent with this project's established "never guess" stance (mirrors Phase 2's unit-mismatch handling).
- **Rounding policy** (round to nearest 1/4 unit below 1 unit, nearest 1/2 unit at or above 1, floor of 1/4 unit, fallback to nearest 5g when no household measure exists) is a documented UX-practicality constant, explicitly labeled as such in the code — same category as `BiomarkerService`'s borderline-margin constant, not presented as a nutrition-science fact.
- **This is the first module in the codebase to use `logging`** (module-level `logger = logging.getLogger(__name__)`, `debug`/`warning` at the UL-cap and RDA-missing decision points). App-wide structured logging configuration is explicitly Phase 10's job (§7 item 10) — not built here, just standard per-module logger calls that Phase 10's config will pick up.

**Database changes: none.** `serving_sizes`, `food_nutrients`, `recommended_daily_allowances`, `upper_limits` all already existed from earlier phases — this phase is pure orchestration over existing data, no migration needed.

**Files modified** (both purely additive — new import + new wiring block, nothing existing changed): `api/deps.py` (added `get_serving_size_service`), `api/v1/router.py` (registered `serving_sizes.router`).

**Tests added:**
- `tests/test_serving_size_calculator.py` — 8 tests: basic math, household-measure rounding (hand-verified arithmetic in the test docstrings/comments), minimum-practical-quantity floor, UL capping (both binding and non-binding cases), missing-composition → `None`, zero-amount-per-100g → `None` (never treated as infinite density), default-serving selection among multiple rows
- `tests/test_serving_size_service.py` — 6 tests: multi-food sizing, "limit" priorities ignored, missing-RDA skip, food-without-nutrient skip, empty-priorities → empty list, multiple simultaneous priorities against a shared food

**Static verification performed** (same method as Phases 2-3):
- Full `python -m py_compile` across `src/`, `tests/`, `alembic/` — clean.
- AST-based undefined-name scan across all of `src/` — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` (9 new/reused fake repo classes checked against their ABCs) — 0 issues.
- Every arithmetic example in the new calculator tests was hand-computed and documented inline (e.g. `250/50 = 5.0 exactly`, `0.1g / 50g = 0.002 → floors to 0.25`) rather than just asserting "> 0" — this is a stronger static check than Phases 2-3's tests used, specifically because serving-size math is the one part of this phase most likely to have an off-by-rounding bug that a vague assertion would miss.
- Confirmed via direct trace that no file under `services/nutrition_intelligence/` was modified (`git`-equivalent: only files listed above were touched).

**Known runtime assumptions (unverified — same caveat as every prior phase):**
- Nutrient unit consistency assumption: `ServingSizeCalculator` assumes `RecommendedDailyAllowance.unit`, `UpperLimit.unit`, and `FoodNutrient`'s implicit unit (inherited from `Nutrient.unit`) are always the same for a given `nutrient_id` — true by construction if the ETL importers all resolved to one canonical `Nutrient.unit` per nutrient name (which §6's ETL work established), but never independently re-verified at runtime by this calculator (no unit-mismatch guard was added here, unlike Phase 2's explicit blood-report unit check, because there's no external/user-supplied unit at this layer to mismatch against — everything here comes from the same seeded catalog).
- Pydantic's `Decimal`→`float` coercion for `ServingSize.gram_weight`, `RecommendedDailyAllowance.amount`, `UpperLimit.amount` (all `Numeric` columns) — same assumption class as Phases 2-3, not independently re-verified.
- FastAPI's actual (de)serialization of the nested `list[FoodRecommendation]`/`list[NutrientPriority]` request body — no HTTP-layer test exists for `serving_sizes.py` yet, same gap as `blood_reports.py` and `recommendations.py`.

**Remaining work for Phase 4:**
- No HTTP-layer test for `api/v1/routers/serving_sizes.py`.
- Nothing executed — first real run should include `pytest tests/test_serving_size_calculator.py tests/test_serving_size_service.py -v`, then a real `POST /serving-sizes/calculate` request chained after a real `/recommendations/*` call, to prove the two layers' DTOs actually round-trip through JSON correctly.
- **Not production-ready** until that happens — same standing rule as every phase so far.

## 6e. Phase 5 — Meal Planner (built this session — see §8 caveat: STILL NEVER EXECUTED)

**Scope, per the project owner's explicit instruction**: generate daily/weekly meal plans across 5 slots (breakfast, morning snack, lunch, evening snack, dinner) by composing the Recommendation Engine and Serving Size Calculator's output — reuse disease rules, food interactions, dietary tags, allergies, and user preferences already in the knowledge base — do not redesign or modify either engine.

**Two real findings from the required pre-implementation inspection, both handled without touching Phase 3/4 code:**

1. **`ConditionNutrientRule`/`ConditionFoodRule` (the "disease rules" dataset) were never actually consulted by any existing code path.** The model file's own docstring claims the recommendation layer "already applies nutrient-level rules via `ConditionNutrientRule`... the same way it already applies RDA/UL" — that claim is **inaccurate**: `grep`-ing the whole `services/`/`api/` tree for `ConditionNutrientRule`/`ConditionFoodRule`/`MedicalCondition` found nothing outside the repository layer itself. `MedicalContraindicationFilter` (the ranking engine's actual disease-safety mechanism) only checks `DietaryTag` rows, a completely separate, coarser mechanism. Since the project owner's Phase 5 requirements explicitly listed disease-specific rules as something the Meal Planner must respect, and nothing else applies them, **the Meal Planner is now the first and only consumer of `MedicalConditionRepository`** — applied as a post-filter over `ServingSizeBreakdown`s the caller passes in, never inside the ranking engine itself. If a future session wires `ConditionNutrientRule`/`ConditionFoodRule` into `MedicalContraindicationFilter` directly, this Meal Planner logic would become partially redundant with it — worth checking for at that point, but not a problem today since nothing else does this yet.
2. **Two disconnected "medical condition" identifier spaces now coexist.** `UserNutritionContext.medical_conditions` (used by the ranking engine) is matched against lowercase `DietaryTag.name` values (e.g. `"ckd"`). `MealPlannerService`'s `medical_conditions` parameter is matched against `MedicalCondition.name` in the condition catalog (e.g. `"Chronic Kidney Disease"`) — a different table, different casing, different granularity. This was **not created by this session** — both mechanisms already existed independently; Phase 5 is just the first place both get used side-by-side (a caller building a full pipeline has to supply the "same" condition twice, in two different vocabularies). Documented in the request DTO's field description; **not silently reconciled** — reconciling them (e.g. adding a `MedicalCondition.dietary_tag_name` mapping column) would be a schema change outside this phase's scope and wasn't requested.

**New package**: `services/meal_planner/`
- `dto.py` — `MealPlanItemDTO`, `MealPlanExclusionDTO`, `MealPlanDTO`. Reuses `RecommendationReason` (from `nutrition_intelligence.dto`) and `HouseholdMeasureDTO`/`NutrientContributionDTO` (from `serving_size.dto`) directly, never re-declared.
- `meal_planner_service.py` — `MealPlannerService.generate_meal_plan(...)`. Two internal stages: `_apply_disease_rules` (the one genuinely new piece of logic — see finding 1 above) and `_schedule`/`_assign_to_slots` (pure scheduling: no nutrient math, no re-ranking — everything numeric comes from the `ServingSizeBreakdown`s passed in).

**Scheduling algorithm** (requirements 3, 5, 6), in plain terms: candidates are sorted by the recommendation engine's own `score` (never recomputed); each day picks up to 5 distinct-food candidates (requirement 6 — duplicates within a day are skipped); the day's chosen foods are sorted by computed serving size (`rounded_grams`, from Phase 4) and mapped largest→smallest onto `["lunch","dinner","breakfast","morning_snack","evening_snack"]`, so main meals get filled before snacks when there's a candidate shortage (requirement 5); the starting rotation point advances by one candidate per day so a short candidate list still produces day-to-day variety across a week rather than repeating identically.

**A real bug was found and fixed by hand-tracing the multi-day test before running anything**: the first rotation formula (`offset = (day_number - 1) * len(MEAL_SLOTS) % len(ranked)`) repeats identically every day whenever the candidate count evenly divides 5 (e.g. exactly 5 candidates → `offset` was always 0). Fixed to `offset = (day_number - 1) % len(ranked)`, which guarantees a different starting point every day as long as there's more than one candidate. A regression test (`test_generate_meal_plan_rotates_assignments_across_days_for_variety`) locks this in. This is the same class of value as Phase 2/3's bug-hunting — found by deliberately hand-computing what the code would do rather than trusting it looked right.

**New repository**: `domain/repositories/meal_plan_repository.py` (`MealPlanRepository` ABC) + `infrastructure/db/repositories/meal_plan_repository_impl.py` (`SqlAlchemyMealPlanRepository`) — same cascade-persistence pattern as `BloodReportRepository` (Phase 2), built against the **already-existing** `MealPlan`/`MealPlanItem` models in `infrastructure/db/models/future.py`.

**API**: `api/v1/routers/meal_plans.py` — this file previously held three `501 Not Implemented` stub endpoints (explicitly placeholder scaffolding from an earlier phase, meant to be filled in here — replacing it is not "modifying existing logic," it's completing planned placeholder work). Now implements:
- `POST /meal-plans` — generates and persists a plan; request body takes `recommendations: list[FoodRecommendation]` and `serving_breakdowns: list[ServingSizeBreakdown]` verbatim, exactly mirroring how `serving_sizes.py` (Phase 4) takes `recommendations` verbatim from `recommendations.py` (Phase 3) — the same "pass the previous endpoint's response straight into the next" contract pattern, now three endpoints deep.
- `GET /meal-plans/{id}` — returns persisted fields only (food/day/slot/quantity); does **not** re-attach `reasons`/`nutrient_contribution`/`household_measure`, since those are explainability data from the generating call, not columns on `meal_plan_items`, and re-deriving them would mean re-running the recommendation/serving-size pipeline for a plan that already exists. Documented in the endpoint's docstring so this isn't mistaken for an oversight.
- `GET /meal-plans?user_id=` — list.

**Database changes: none.** `MealPlan`/`MealPlanItem` (in `future.py`) already existed with exactly the columns needed — `meal_time` is a free `String(30)`, so the five slot names (`morning_snack`, `evening_snack`, etc.) fit without any migration or enum change.

**Files modified**: `api/deps.py` (added `get_meal_plan_repository`/`get_meal_planner_service`, purely additive), `api/v1/routers/meal_plans.py` (replaced the intentional 501-stub placeholder with real logic — this is the one "modification" this phase made, and it's the file the placeholder was explicitly left in future.py's docstring for). `api/v1/router.py` was **not** modified — `meal_plans.router` was already registered from the placeholder phase.

**Tests added**: `tests/test_meal_planner_service.py` — 10 tests: full 5-slot fill, main-meal-first prioritization under candidate scarcity, within-day duplicate avoidance across two breakdowns for the same food, multi-day span, the rotation-variety regression test above, disease food-rule exclusion (both `food_id`-targeted and `food_category_id`-targeted, exercising the check-constraint's either/or), disease nutrient-rule exclusion, unknown-condition-name graceful handling (no crash), empty-candidates edge case, and verbatim reuse of `RecommendationReason` objects (proving explanations aren't regenerated).

**Static verification performed** (same method as Phases 2-4):
- Full `python -m py_compile` across `src/`, `tests/` — clean.
- AST-based undefined-name scan across all of `src/` — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` (3 new fake repo classes checked) — 0 issues.
- Every scheduling-algorithm test's expected output was hand-traced step by step against the actual sort/rotation/zip logic (documented inline in this section) — this is what caught the rotation bug above; a shallower "assert len > 0" style test would have missed it entirely.
- Direct grep-based confirmation that no file under `services/nutrition_intelligence/` or `services/serving_size/` was modified.

**Known runtime assumptions (unverified — same caveat as every prior phase):**
- FastAPI's JSON serialization of the plain-`dict` response from `GET /meal-plans/{id}` (UUID/date fields) — assumed to work via FastAPI's standard `jsonable_encoder`, which applies to all responses regardless of whether a `response_model` is declared, but not independently re-verified by executing a request.
- Pydantic's `Decimal`→`float` coercion for `MealPlanItem.quantity_grams` (a `Numeric` column) — same assumption class as every prior phase.
- The two-identifier-space issue (finding 2 above) means a real end-to-end call chain (recommendations → serving sizes → meal plan, all for the same person with a real medical condition) has never been traced with actual matching condition values — only unit-level fakes.

**Remaining work for Phase 5:**
- No HTTP-layer test for `meal_plans.py`.
- Nothing executed — first real run should be `pytest tests/test_meal_planner_service.py -v`, then a real three-endpoint chain: `/recommendations/*` → `/serving-sizes/calculate` → `/meal-plans`, to prove the DTOs actually round-trip through JSON across all three services.
- The two-identifier-space inconsistency (finding 2) is worth a deliberate decision at some point — not blocking, but will confuse anyone building a client against this API without reading this note.
- **Not production-ready** — same standing rule as every phase so far.

## 6f. Phase 6 — Progress Tracking (built this session — see §8 caveat: STILL NEVER EXECUTED)

**Scope, per HANDOFF item 6**: chart a user's biomarker values over time, against an explicit `user_id` parameter (not session-inferred — Auth is Phase 7). Kept deliberately simple: a `ProgressRecord` is one (user, biomarker, value, date) point, recorded directly via the API. **No automatic derivation from Blood Report Processing (Phase 2) was built this phase** — the project owner's Phase 6 note only asked for tracking against an explicit `user_id`, and wiring blood-report submission to also write `ProgressRecord`s would mean modifying `blood_report_service.py` (an existing, working module) without being asked — left as a clearly-flagged option for a future phase/decision rather than assumed.

**New package**: `services/progress_tracking/`
- `dto.py` — `ProgressRecordDTO` (raw row), `ProgressTrendPointDTO` (one classified point), `BiomarkerTrendDTO` (a biomarker's full point history + computed `trend_direction`).
- `service.py` — `ProgressTrackingService`, two responsibilities:
  1. `record_value` — validates the biomarker exists and the value is non-negative (same shape as `BloodReportProcessingService._resolve_entry`'s validation, but for one point, not a batch), persists it.
  2. `get_trends` — re-fetches a user's history, classifies **every point** via the **existing** `BiomarkerService.classify_value` (never re-implemented), groups by biomarker, and computes a `trend_direction` (`improving`/`worsening`/`stable`/`insufficient_data`).

**The one new piece of logic**: `trend_direction`. Defined via a `deviation` measure — how far a value sits outside its own reference range, expressed as a fraction of the range's width (0 inside the normal band, growing the further outside it a value is) — computed purely from thresholds `BiomarkerService` already looks up per point. Comparing the first and last point's deviation gives the direction. This introduces **no new hardcoded scientific value**: it's arithmetic over already-sourced RDA/reference-range data, the same category of derived/UX constant as `BiomarkerService`'s own borderline-margin calculation (documented as such in `service.py`).

**Never-guess handling, consistent with every prior phase**: if `BiomarkerService` can't find a reference range for a point's (biomarker, gender, age) combination, that point is skipped rather than given a fabricated status; if *every* point for a biomarker is skipped this way, that biomarker is simply absent from the trend list rather than reported with a guessed direction.

**New repository**: `domain/repositories/progress_record_repository.py` (`ProgressRecordRepository` ABC — `add`, `list_for_user(user_id, biomarker_id=None)` returning chronological/oldest-first order) + `infrastructure/db/repositories/progress_record_repository_impl.py` (`SqlAlchemyProgressRecordRepository`) — same shallow add/list shape as `MealPlanRepository`, built against the **already-existing** `ProgressRecord` model in `infrastructure/db/models/future.py`.

**API**: `api/v1/routers/progress.py` — this file previously held one `501 Not Implemented` stub endpoint (explicit placeholder scaffolding, same situation `meal_plans.py` was in for Phase 5 — replacing it is completing planned placeholder work, not modifying existing logic). Now implements:
- `POST /progress` — records one data point. Deliberately does **not** schema-constrain `value` to `ge=0` at the Pydantic level (unlike, e.g., `serving_sizes.py`'s `age_years`) — the negative-value rejection happens in `ProgressTrackingService.record_value` (raising `InvalidProgressValueError`, mapped to a 422), so the same check path is exercised whether the service is called directly (as the tests do) or through this endpoint, rather than the schema silently doing the job and leaving that branch of the service dead code.
- `GET /progress/{user_id}/trends` — fills in the pre-existing stub's exact signature, adding required `gender`/`age_years` query params (classification is demographic-dependent and is computed fresh on every call, never persisted — same reasoning as `GET /blood-reports/{id}`) and an optional `biomarker_id` filter.

**Database changes: none.** `progress_records` already existed with exactly the columns needed (`user_id`, `biomarker_id`, `value`, `recorded_at`).

**Files modified**: `api/deps.py` (added `get_progress_record_repository`/`get_progress_tracking_service`, purely additive), `api/v1/routers/progress.py` (replaced the intentional 501-stub placeholder with real logic — the one "modification" this phase made). `api/v1/router.py` was **not** modified — `progress.router` was already registered from the placeholder phase.

**Tests added**: `tests/test_progress_tracking_service.py` — 13 tests: record-and-persist, negative-value rejection (without a biomarker lookup happening first), unknown-biomarker rejection, empty-history → empty list, per-point status via the real `BiomarkerService`, improving/worsening/stable trend directions (each with the deviation arithmetic hand-computed in the test's own comment, e.g. `(20-10)/180 = 0.0556` → `(20-15)/180 = 0.0278` → improving), single-point → `insufficient_data`, a biomarker with no reference range on file is silently excluded from results, multi-biomarker grouping, the `biomarker_id` filter, and per-user isolation (one user's records never leak into another's trends).

**Static verification performed** (same method as Phases 2-5):
- Full `python -m py_compile` across `src/`, `tests/` — clean.
- AST-based undefined-name scan across all of `src/` (recreated this session at `/home/claude/check_undefined.py`, per HANDOFF §8) — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` (recreated at `/home/claude/check_abc_fakes.py`; 2 new fake repo classes checked: `FakeBiomarkerRepo`, `FakeProgressRecordRepo`) — 0 issues.
- Every deviation/trend-direction example in the new tests was hand-computed and documented inline before writing the assertion — same rigor as Phase 4's serving-size arithmetic and Phase 5's rotation-formula trace, since this is the one part of Phase 6 most likely to hide an off-by-comparison bug.
- Direct `find -newer` diff confirming the only files touched this phase are the 8 listed above — nothing under `nutrition_intelligence/`, `meal_planner/`, or `serving_size/` was modified.
- **A real design fix made during self-review, before considering the phase done**: the first draft of `RecordProgressValueRequest` used a Pydantic `Field(ge=0)` constraint on `value`, which would have silently done the negative-value rejection at the schema layer and made `ProgressTrackingService`'s own `InvalidProgressValueError` path unreachable from the actual API (only exercised by direct-service tests) — also inconsistent with `blood_report_dto.py`'s precedent of leaving that check to the service layer. Removed the constraint so the service's check is the one true validation path, reachable and tested the same way through the endpoint as through direct service calls.

**Known runtime assumptions (unverified — same caveat as every prior phase):**
- FastAPI's JSON serialization of `date`/`UUID` fields in the DTO responses — assumed to work via the standard `jsonable_encoder`, not independently re-verified by executing a request.
- Pydantic's `Decimal`→`float` coercion for `ProgressRecord.value` (a `Numeric` column) — same assumption class as every prior phase.
- `sqlalchemy`/`pydantic`/`fastapi`/`pytest` are still not installed in this sandbox (confirmed again this session — `pip install` and direct `pypi.org`/`files.pythonhosted.org` fetches both return 403 through the egress proxy, so this is a sandbox network policy, not a transient outage) — `configure_mappers()` could not be re-run this session; `future.py`'s model classes were confirmed unchanged via AST parse instead (all four classes present, same as HANDOFF §5 lists), which is weaker than an actual relationship-resolution check.

**Remaining work for Phase 6:**
- No HTTP-layer test for `api/v1/routers/progress.py`.
- Nothing executed — first real run should be `pytest tests/test_progress_tracking_service.py -v`, then a real `POST /progress` → `GET /progress/{user_id}/trends` round trip.
- Whether/how to derive `ProgressRecord`s automatically from `POST /blood-reports` submissions is an open product decision, not resolved here — flagged, not silently assumed either way.
- **Not production-ready** — same standing rule as every phase so far.

## 6g. Phase 7 — Authentication and User Management (built this session — see §8 caveat, but read the runtime-verification note below: part of this phase genuinely was executed)

**Scope**: real user registration, login (JWT-style access tokens), and a `get_current_user` dependency other routers can depend on — completing the `users` table's placeholder status from Phase 0 (see `future.py`'s docstring, updated this phase). Per HANDOFF item 8, a `require_admin` dependency is also built now so Phase 8 has it ready — but **not applied to any existing router this phase**; wiring it into the ingestion endpoints stays Phase 8's job, not assumed here.

**Zero new dependencies added.** `passlib`/`python-jose`/`PyJWT` (the usual choices for this kind of feature) and even Pydantic's `EmailStr` (needs the separate `email-validator` package) were all deliberately avoided — every one of them would be a new `pyproject.toml` dependency this sandbox cannot verify is installable (no network; `pip install`/direct `pypi.org` fetches still return 403, confirmed again this session). Instead:
- Password hashing uses `hashlib.pbkdf2_hmac` (stdlib) — the same primitive Django uses by default — with a random per-password salt and the iteration count encoded into the stored hash string, so raising `Settings.PASSWORD_HASH_ITERATIONS` later never invalidates existing hashes.
- Access tokens are a minimal hand-rolled HS256 JWT encoder/decoder, also stdlib-only (`hmac`/`hashlib`/`base64`/`json`). This *is* the standard HS256 JWT spec (base64url header.payload.signature, HMAC-SHA256, constant-time signature comparison via `hmac.compare_digest`, `exp` claim checked on decode) implemented directly rather than through a library wrapper — not a custom/non-standard scheme.
- Email format validation uses a plain `Field(pattern=...)` regex, the same style already used for `gender` elsewhere in this API (`serving_sizes.py`, `blood_reports.py`), instead of `EmailStr`.

**A genuine runtime-verification exception to this session's usual caveat**: unlike every other module in this project, `app.core.security` (the module holding both of the above) has *zero* imports outside the Python standard library — no sqlalchemy, pydantic, or fastapi anywhere in its call graph. That meant it could actually be executed in this sandbox, and it was: a battery of checks (correct-password acceptance, wrong-password rejection, two hashes of the same password differing due to random salt, malformed-hash-fails-closed, token round-trip, tampered-payload rejection, wrong-secret rejection, expired-token rejection, malformed-token rejection) was run directly via `python3` before `tests/test_security.py` was even written, and every check passed. This is genuine runtime verification of that one module — not static analysis — and is called out specifically so it isn't confused with the "static verification only" status of everything built in Phases 1-6 and of the rest of Phase 7 (the `AuthService`/repository/router layers, which still depend on sqlalchemy/pydantic/fastapi and could not be executed).

**Model change**: `User` in `infrastructure/db/models/future.py` gains `password_hash` (`String(255)`, non-nullable), `is_active` (`Boolean`, default `True`), `is_admin` (`Boolean`, default `False`). This is the one "modification" of an existing model this phase made — justified the same way Phase 5/6 justified replacing their placeholder stubs: the module's own docstring already earmarked `User` as "identity only... until the dedicated feature arrives," and this is that feature arriving. `User` was **not** moved out of `future.py` into its own file — that would be a pure rename with no behavioral change, which the standing "avoid non-essential rewrites" instruction argues against; the module docstring was updated instead to explain why it's still there.

**New migration**: `alembic/versions/0006_authentication.py` — adds the three columns above via `op.add_column`. `password_hash` is added with a temporary `server_default=""` (then the default is dropped), `is_active`/`is_admin` with `server_default=sa.true()`/`sa.false()`, so the migration is safe to run even if `users` already has rows. Documented assumption: since no registration path existed anywhere in this codebase before this phase, `users` should have zero real rows in any deployment to date — if that's wrong, the empty-string `password_hash` placeholder would need a real backfill, which this migration does not attempt to guess.

**New repository**: `domain/repositories/user_repository.py` (`UserRepository` ABC — `get_by_id`, `get_by_email`, `add`) + `infrastructure/db/repositories/user_repository_impl.py` (`SqlAlchemyUserRepository`) — same shallow shape as `MealPlanRepository`/`ProgressRecordRepository`.

**New package**: `services/auth/`
- `dto.py` — `UserDTO` (deliberately has no `password_hash` field — nothing outside `AuthService`/`UserRepository` should ever see it, hashed or not), `TokenDTO`.
- `service.py` — `AuthService`: `register` (case-insensitive duplicate-email check, hashes via `core/security.py`, never re-implements hashing), `login` (same generic `InvalidCredentialsError` for "no such email" and "wrong password" — this can't be used to enumerate registered emails), `get_current_user` (decodes a token via `core/security.py`, resolves the `sub` claim back to a `UserDTO`, checking `is_active` on every call — not just at login time, so deactivating a user invalidates their outstanding tokens' *usability* immediately, even though the token itself would still decode successfully until it expires).

**New API**: `api/v1/routers/auth.py` (new file — unlike `meal_plans.py`/`progress.py`, there was no pre-existing 501 stub to replace, since no auth router existed at all before this phase):
- `POST /auth/register` → 201 + `UserDTO`. Returns the created user, not a token — registering and starting a session are kept as two distinct calls.
- `POST /auth/login` → `TokenDTO`. 401 for both bad email and bad password (see above).
- `GET /auth/me` → `UserDTO`, behind the new `get_current_user` dependency — the round-trip proof that a token issued by `/auth/login` resolves back to the right user, and the first real consumer of the dependency Phase 8 will reuse.

**`api/deps.py` additions** (all purely additive): `get_auth_service`, `get_current_user` (the FastAPI dependency — converts `AuthService`'s domain exceptions to a 401 with a `WWW-Authenticate: Bearer` header), and `require_admin` (checks `current_user.is_admin`, raises 403 — built now, applied nowhere yet). `api/v1/router.py` gained one import + one `include_router` line for the new `auth` router.

**`core/config.py` additions**: `JWT_SECRET_KEY` (documented as unsafe-default-for-dev-only, must be overridden via env in real deployment), `JWT_ALGORITHM` (`"HS256"` — the only algorithm `core/security.py` implements), `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60), `PASSWORD_HASH_ITERATIONS` (default 260,000). `.env.example` updated to match.

**Tests added**:
- `tests/test_security.py` — 13 tests covering the stdlib-only primitives (correct/wrong password, random-salt uniqueness, iteration count round-trips through the hash string, malformed-hash fails closed, token round-trip, tampered-payload rejection, wrong-secret rejection, expired-token rejection, no-`exp`-claim-is-fine, malformed-token rejection, unsupported-algorithm rejection on both encode and decode). These pin the exact behaviors that were manually executed this session (see the runtime-verification note above) — the test file itself could not be run through `pytest` (not installed), only the underlying functions were, via a standalone script.
- `tests/test_auth_service.py` — 13 tests: register-and-persist-with-hash, case-insensitive duplicate-email rejection, login issues a well-formed token, wrong-password rejection, unknown-email rejection with the *same* error message as wrong-password (asserted verbatim), case-insensitive login, deactivated-user rejection at login, `get_current_user` round-trips a real login token back to the same user, rejects a token signed with a different secret, rejects a malformed token, raises `UserNotFoundError` if the user was deleted after the token was issued, raises `InactiveUserError` if deactivated after the token was issued.

**Static verification performed** (same method as Phases 2-6, plus the runtime exception noted above):
- Full `python -m py_compile` across `src/`, `tests/`, `alembic/` — clean.
- AST-based undefined-name scan across every new/modified file individually — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` (the new `FakeUserRepo` checked against `UserRepository`) — 0 issues.
- `find -newer` diff confirming the only files touched this phase are the 14 listed above (deps.py, router.py, config.py, .env.example, future.py, the new migration, the new user repository pair, core/security.py, the new services/auth/ package, and the two new test files) — nothing under `nutrition_intelligence/`, `meal_planner/`, `serving_size/`, or `progress_tracking/service.py` was modified.
- **A real design fix made during self-review, before considering the phase done**: the first draft of `LoginRequest`/`RegisterRequest` used Pydantic's `EmailStr`, which silently requires the separate `email-validator` package — exactly the kind of unverifiable new dependency this phase was otherwise avoiding. Swapped for the existing `Field(pattern=...)` convention before finishing.

**Known runtime assumptions (unverified — same caveat as every prior phase, *except* `core/security.py`, which was genuinely executed — see above):**
- FastAPI's JSON serialization of the `UserDTO`/`TokenDTO` responses, and its parsing of the `Authorization: Bearer <token>` header into `HTTPAuthorizationCredentials` — assumed to work via FastAPI's standard security-scheme machinery, not independently re-verified by executing a request.
- `sqlalchemy`'s handling of the new `Boolean` columns' Python-side `default=` values (i.e., that `is_active`/`is_admin` are actually populated on the in-memory `User` instance immediately after `add()`+`flush()`, not only after a real round-trip to Postgres) — same assumption class as every prior phase's `Decimal`→`float` coercion note.
- `sqlalchemy`/`pydantic`/`fastapi`/`pytest` are still not installed in this sandbox (confirmed again this session) — `configure_mappers()` could not be re-run; `future.py`'s `User` class was confirmed to still parse and contain the three new columns via AST inspection instead, which is weaker than an actual relationship-resolution check.

**Remaining work for Phase 7:**
- No HTTP-layer test for `api/v1/routers/auth.py`.
- Nothing executed at the FastAPI/SQLAlchemy layer — first real run should be `pytest tests/test_auth_service.py tests/test_security.py -v` (the latter will finally exercise `core/security.py` *through* pytest, not just the standalone script this session used), then a real `POST /auth/register` → `POST /auth/login` → `GET /auth/me` round trip, then the real Alembic migration (`alembic upgrade head`) against a live Postgres instance to confirm `0006` applies cleanly on top of `0005`.
- `require_admin` exists but is applied nowhere — Phase 8 is where it lands on the ingestion endpoints.
- No refresh-token flow, no password-reset flow, no email-verification flow — none were requested for this phase and none were assumed; access tokens simply expire after `ACCESS_TOKEN_EXPIRE_MINUTES` and the client re-logs-in.
- **Not production-ready** — same standing rule as every phase so far; `JWT_SECRET_KEY`'s dev-only default must be overridden before any real deployment.

## 6h. Phase 8 — Admin APIs for dataset management (built this session — see §8 caveat: STILL NEVER EXECUTED)

**Scope**: apply Phase 7's `require_admin` dependency (built but unused since Phase 7) to every existing admin-facing endpoint, closing the "do not ship these fully open" gap flagged since Phase 0. This phase deliberately adds **no new endpoints and no new business logic** — it is purely an authorization change to the two routers that already existed for this purpose.

**Integration point identified**: both `api/v1/routers/ingestion.py` (food-composition dataset imports) and `api/v1/routers/knowledge_ingestion.py` (Scientific Knowledge Base imports) were already explicitly documented as "internal/admin use... authentication to be added when the auth module is built" — this is that module arriving. No other router needed this treatment: every other router in the project (`foods.py`, `blood_reports.py`, `meal_plans.py`, `progress.py`, `auth.py` itself, etc.) is the consumer-facing surface and was never flagged as admin-only.

**The change, in both files**: added `dependencies=[Depends(require_admin)]` to the `router = APIRouter(...)` constructor call, rather than adding `current_user: UserDTO = Depends(require_admin)` as a parameter to every individual endpoint function. This was a deliberate choice over the alternative:
- **Router-level** (chosen): one line per file, applies uniformly to every current *and future* endpoint added to that router, with no way to accidentally add a new import/export endpoint later and forget to gate it.
- **Per-endpoint**: would have touched all 16 endpoint signatures across the two files for the same effect, and left the door open for a future endpoint to be added without the dependency by oversight.

Both are standard FastAPI patterns; router-level is the correct one here because *every* endpoint in both files is meant to be admin-only — there's no mixed public/admin split within either router that would call for per-endpoint granularity.

**No other business logic was touched.** No importer, loader, repository, or service class was modified — the only change is that FastAPI now runs `require_admin` (which runs `get_current_user`, which runs `AuthService.get_current_user`) before any handler in these two files executes. An unauthenticated request now gets a 401 from `get_current_user`'s missing/invalid-bearer-token handling (or FastAPI's own 403 for a wholly missing `Authorization` header, since `HTTPBearer(auto_error=True)`); an authenticated non-admin user gets a 403 from `require_admin` itself.

**Files modified**: `api/v1/routers/ingestion.py` and `api/v1/routers/knowledge_ingestion.py` — in each: one new import (`require_admin` from `api.deps`; `ingestion.py` additionally now imports `get_db` from `core.database` directly rather than via a stale reference, and `require_admin` from `api.deps` — see the file for the exact two-line import block), the `dependencies=[Depends(require_admin)]` addition to the router constructor, and a docstring update replacing "authentication to be added when the auth module is built" / "no auth yet" with a note that both are now gated. **No other line in either file changed** — every endpoint function body, every importer wiring, every existing docstring on individual endpoints is untouched.

**`api/deps.py`, `api/v1/router.py`: not modified this phase.** `require_admin` already existed from Phase 7; no new provider or registration was needed.

**Tests added**:
- `tests/test_require_admin.py` — 2 tests directly exercising `require_admin` itself (returns the user unchanged for an admin, raises `HTTPException(403)` for a non-admin). This dependency was built in Phase 7 but never directly tested there (Phase 7's tests covered `AuthService` and `core/security.py` only) — worth closing now that Phase 8 makes it load-bearing on real endpoints.
- A new AST-based static checker, `/home/claude/check_admin_gated.py` (per HANDOFF §8, scratch verification scripts live outside the repo): parses a router file's `router = APIRouter(...)` call and confirms `dependencies=[Depends(require_admin), ...]` is present. Run against both modified files (confirmed `require_admin` present in each) and, as a negative-control sanity check, against `foods.py` (correctly reported as *not* gated — proving the checker actually discriminates rather than trivially passing everything).

**Static verification performed** (same method as Phases 2-7):
- Full `python -m py_compile` across `src/`, `tests/`, `alembic/` — clean.
- AST-based undefined-name scan on both modified router files and the new test file — 0 issues.
- AST-based ABC-completeness scan across all of `tests/` — 0 issues (no new fake repos this phase; nothing to check beyond re-confirming the existing ones still pass).
- The new admin-gating checker (above), including its negative-control run.
- `find -newer` diff confirming the only files touched this phase are the 3 listed above (the two routers plus the one new test file) — nothing under `services/`, `domain/`, `infrastructure/db/repositories/`, or any prior phase's router was modified.

**Known runtime assumptions (unverified — same caveat as every prior phase):**
- FastAPI's `dependencies=[...]` router-constructor kwarg actually executing for every route registered on that router (including ones a future phase might add) — this is documented, standard FastAPI behavior, but not independently re-verified by executing a request in this sandbox.
- The interaction between `HTTPBearer(auto_error=True)`'s own 403-for-missing-header behavior and `get_current_user`'s explicit 401-for-invalid-token behavior — i.e., that a real client seeing "403 vs 401" from this API can tell "you sent nothing" apart from "what you sent didn't work," which matters for a client's retry/re-auth logic — was reasoned through, not observed in an actual response.
- `sqlalchemy`/`pydantic`/`fastapi`/`pytest` are still not installed in this sandbox (confirmed again this session) — same standing limitation as every phase since Phase 2.

**Remaining work for Phase 8:**
- No HTTP-layer test proving an actual request to `POST /ingestion/{dataset}/import` without a token gets rejected — the closest available check is the static AST confirmation above, plus direct unit tests of `require_admin` itself; the full FastAPI dependency-resolution chain (`HTTPBearer` → `get_current_user` → `require_admin` → the route handler) has never been exercised end-to-end.
- No mechanism yet to promote a user to `is_admin=True` — `User.is_admin` defaults to `False` and nothing in this codebase ever sets it to `True` (not even a one-off script or admin-only endpoint). Whoever deploys this needs to flip that column by hand (direct SQL/psql) for at least one operator account before these endpoints become usable by anyone. Flagged, not silently assumed away.
- Per the roadmap, this appears to be the last of the eight originally-listed phases — worth a explicit check-in with the project owner on what (if anything) comes next, rather than assuming further scope.
- **Not production-ready** — same standing rule as every phase so far.



Work **one phase at a time**, confirming with the project owner before moving to the next:

1. ~~Finish remaining Knowledge Base ETL components~~ — done, see §6
2. ~~Blood Report Processing module~~ — built and statically re-reviewed this session (found/fixed 3 real bugs), see §6b. **Still not executed (no pytest/alembic/live-server run) — that must happen before this is truly "done," not just reviewed.**
3. ~~Complete the Recommendation Engine~~ — reviewed + gap-tested this session (no source logic changed — see §6c). **Still not executed — same caveat as Phase 2.**
4. ~~Serving Size Calculator~~ — built this session, see §6d. **Still not executed — same caveat as Phases 2-3.**
5. ~~Meal Planner~~ — built this session, see §6e. **Still not executed — same caveat as Phases 2-4.**
6. ~~Progress Tracking~~ — built this session, see §6f. **Still not executed — same caveat as Phases 2-5.**
7. ~~Authentication and User Management~~ — built this session, see §6g. **Still not executed at the FastAPI/SQLAlchemy layer — same caveat as Phases 2-6 — though `core/security.py`'s password-hashing/JWT primitives specifically WERE genuinely executed this session, see §6g.**
8. ~~Admin APIs for dataset management~~ — `require_admin` now wired onto `ingestion.py` and `knowledge_ingestion.py` at the router level, see §6h. **Still not executed — same caveat as every phase since Phase 2.** This was the last of the originally-listed eight phases — check in with the project owner on next steps.
9. Complete remaining REST APIs (treat as a gap-filling/consistency pass: pagination, error envelopes, OpenAPI polish — not a big new feature surface)
10. Comprehensive testing, documentation, and deployment configuration (Dockerfile, docker-compose, CI config, structured logging, health/readiness checks)

## 8. Sandbox / environment notes for whoever continues this

- No live PostgreSQL is available in a typical Claude sandbox — verify logic with in-memory fake repositories implementing the domain ABCs (see any `test_*.py` file for the established pattern), and note clearly in your summary that live-DB execution is unverified.
- `openpyxl` is a required dependency for Excel ETL (added to `pyproject.toml` this session) — `pip install openpyxl --break-system-packages` in sandbox environments that need it installed manually.
- Run `find src -name "*.py" -exec python -m py_compile {} \;` after every change, and `PYTHONPATH=src python -m pytest tests/ -q` before considering any phase done.
- Also run `PYTHONPATH=src python -c "from app.infrastructure.db import models; from sqlalchemy.orm import configure_mappers; configure_mappers()"` after any model change — this catches relationship-resolution errors that plain imports miss.
- The real uploaded files live at `sample_data/real_datasets/nutrition_master_dataset.xlsx` and `sample_data/real_datasets/icmr_nin_2020_guidelines.xlsx` inside the project archive — use these directly for further ETL verification rather than asking the project owner to re-upload.
- **This session's sandbox additionally had no network access and none of pydantic/sqlalchemy/fastapi/alembic/pytest installed** (only openpyxl/pandas). Everything written across Phases 1-3 is verified via `python -m py_compile` plus manual/AST-based static review only — never actually executed. If the next sandbox also lacks network/deps, say so up front rather than reporting tests as passing; if it has them, running the full suite is the top-priority first step.
- **Standing instruction from the project owner (given explicitly, applies to all future phases)**: never claim code has been executed if it hasn't; keep developing under this constraint rather than stopping to wait for a real environment; always distinguish "statically verified" from "runtime verified" in every phase report; never claim production-readiness until real execution has happened. Two static techniques proved genuinely useful and are worth reusing every phase: (1) an AST script scanning every function body in `src/` for names used but never imported/assigned at any enclosing scope — catches missing-import `NameError`s; (2) an AST script cross-referencing every `Fake*Repo` test class against its parent ABC's `@abstractmethod` set — catches `TypeError: Can't instantiate abstract class ...`. Both live only in this session's scratch space (`/home/claude/check_undefined.py`, `/home/claude/check_abc_fakes.py`), not in the repo — recreate them each session if useful (they're short, see this HANDOFF's history for the technique).

## 9. File manifest (current state)

~129 Python files under `src/`, ~9,450 lines total. Full project structure is in the accompanying `nutrition-backend.zip`. Top-level docs already in the repo (read these for full historical context/rationale — they're thorough):
- `ARCHITECTURE.md` — backend foundation design (Phase 0)
- `NUTRITION_INTELLIGENCE.md` — Nutrition Intelligence Layer design
- `KNOWLEDGE_BASE.md` — Scientific Knowledge Base design (10 datasets, pre-real-data)
- **This file should be added as `HANDOFF.md`** or similar so the next session has it in-repo too.

---

*End of handoff context. The project owner's own words for the overarching instruction set were: "Do not redesign the architecture. Do not rewrite existing modules unless necessary. Integrate everything with the current codebase. Follow the existing coding style and Clean Architecture. Never hardcode scientific values. Keep all recommendation logic data-driven using the knowledge base. Every recommendation must be explainable and traceable to its source. Add tests for every new feature." — treat these as standing instructions for all remaining phases.*
