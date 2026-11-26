# Nutrition Intelligence Layer — Architecture

Builds on the backend foundation (`ARCHITECTURE.md`). Scope: biomarker
interpretation, biomarker→nutrient mapping, nutrient knowledge base,
food/drug interactions, food ranking, explainability, and confidence
scoring. **No UI, no authentication, no meal planning, no ML model** —
everything is designed so a real ML ranking model can be substituted
later without touching anything else in this layer.

---

## 1. Folder Additions

```
src/app/
├── infrastructure/db/models/
│   ├── biomarker_nutrient_mapping.py   # BiomarkerNutrientMapping (task 2)
│   ├── nutrient_knowledge.py           # DeficiencySymptom, ExcessSymptom,
│   │                                     BioavailabilityProfile,
│   │                                     ScientificReference, NutrientReference (task 3)
│   ├── interaction.py                  # Substance, NutrientInteraction (task 4)
│   └── dietary_tag.py                  # DietaryTag, FoodDietaryTag (safety-filter data for task 5)
│
├── domain/repositories/
│   ├── biomarker_nutrient_mapping_repository.py
│   ├── nutrient_knowledge_repository.py   # NutrientSymptomRepository,
│   │                                        BioavailabilityRepository,
│   │                                        ScientificReferenceRepository
│   ├── interaction_repository.py
│   └── dietary_tag_repository.py
│
├── infrastructure/db/repositories/
│   ├── biomarker_nutrient_mapping_repository_impl.py
│   ├── nutrient_knowledge_repository_impl.py
│   ├── interaction_repository_impl.py
│   ├── dietary_tag_repository_impl.py
│   └── food_nutrient_lookup_impl.py    # SqlAlchemyFoodNutrientLookup (top-food-source query)
│
├── services/nutrition_intelligence/
│   ├── dto.py                          # all NI Pydantic DTOs + context/value objects
│   ├── biomarker_interpreter.py        # Task 1
│   ├── nutrient_signal_mapper.py       # Task 2 (applies the mapping)
│   ├── nutrient_knowledge_service.py   # Task 3
│   ├── interaction_service.py          # Task 4
│   ├── candidate_assembler.py          # builds FoodCandidate DTOs for ranking
│   ├── explainability.py               # Task 6
│   ├── confidence.py                   # Task 7
│   ├── recommendation_service.py       # top-level workflow orchestrator
│   └── ranking/                        # Task 5
│       ├── ports.py                    # SafetyFilter, FoodRankingStrategy (ABCs — the ML seam)
│       ├── safety_filters.py           # Allergen/Religious/Lifestyle/Pregnancy/Medical/UL filters
│       ├── rule_based_strategy.py      # RuleBasedRankingStrategy (default, swappable)
│       └── engine.py                   # FoodRankingEngine orchestrator
│
├── api/deps.py                         # extended: composition root for all NI services
└── api/v1/routers/
    ├── biomarker_interpretation.py     # POST /biomarker-interpretation
    ├── nutrient_knowledge.py           # GET /nutrients/{id}/profile
    ├── interactions.py                 # GET /interactions/nutrients/{id}
    └── recommendations.py              # POST /recommendations/from-biomarkers, /from-priorities

alembic/versions/
└── 0002_nutrition_intelligence_layer.py

tests/
├── test_nutrient_signal_mapper.py
└── test_food_ranking_engine.py
```

---

## 2. Database Schema Additions

| Table | Purpose |
|---|---|
| `biomarker_nutrient_mappings` | Biomarker ↔ Nutrient, many-to-many, with `direction` + `inference_strength` |
| `nutrient_deficiency_symptoms` | Symptoms of deficiency per nutrient, with severity |
| `nutrient_excess_symptoms` | Symptoms of excess per nutrient, with severity |
| `nutrient_bioavailability_profiles` | Absorption % per nutrient, optionally scoped by chemical form / food category |
| `scientific_references` | Citable sources (journal, guideline, review) |
| `nutrient_references` | Join: which references back which nutrient's profile |
| `substances` | Non-nutrient interacting agents: tea tannins, caffeine, supplements, named drugs |
| `nutrient_interactions` | Nutrient↔Nutrient or Nutrient↔Substance interaction, with a DB-level CHECK enforcing exactly one target |
| `dietary_tags` | Generic catalog: allergens, religious, lifestyle, medical contraindication, pregnancy safety |
| `food_dietary_tags` | Food ↔ Tag, with `presence` (`contains` / `free_of` / `certified`) |

**Deliberately not new tables:** RDA, Upper Limit, and food-source
amounts already exist (`recommended_daily_allowances`, `upper_limits`,
`food_nutrients` from the foundation phase) — the Nutrient Knowledge
Base service composes those rather than duplicating them.

**Deliberately not persisted:** the user's allergy/pregnancy/medical/
preference profile. Modeled as a runtime `UserNutritionContext` input
object (see `services/nutrition_intelligence/dto.py`) because user
profile persistence belongs to the auth/profile phase — this is the
seam that phase will plug values into.

---

## 3. Mermaid ER Diagram (additions only)

```mermaid
erDiagram
    BLOOD_BIOMARKERS ||--o{ BIOMARKER_NUTRIENT_MAPPINGS : maps
    NUTRIENTS ||--o{ BIOMARKER_NUTRIENT_MAPPINGS : "mapped from"
    NUTRIENTS ||--o{ NUTRIENT_DEFICIENCY_SYMPTOMS : has
    NUTRIENTS ||--o{ NUTRIENT_EXCESS_SYMPTOMS : has
    NUTRIENTS ||--o{ NUTRIENT_BIOAVAILABILITY_PROFILES : has
    FOOD_CATEGORIES ||--o{ NUTRIENT_BIOAVAILABILITY_PROFILES : "scopes (optional)"
    NUTRIENTS ||--o{ NUTRIENT_REFERENCES : cites
    SCIENTIFIC_REFERENCES ||--o{ NUTRIENT_REFERENCES : "cited by"
    NUTRIENTS ||--o{ NUTRIENT_INTERACTIONS : "subject of"
    NUTRIENTS ||--o{ NUTRIENT_INTERACTIONS : "related (optional)"
    SUBSTANCES ||--o{ NUTRIENT_INTERACTIONS : "related (optional)"
    FOODS ||--o{ FOOD_DIETARY_TAGS : tagged
    DIETARY_TAGS ||--o{ FOOD_DIETARY_TAGS : "applied as"

    BIOMARKER_NUTRIENT_MAPPINGS {
        uuid id PK
        uuid biomarker_id FK
        uuid nutrient_id FK
        string direction
        numeric inference_strength
    }
    NUTRIENT_DEFICIENCY_SYMPTOMS {
        uuid id PK
        uuid nutrient_id FK
        string symptom
        string severity
    }
    NUTRIENT_EXCESS_SYMPTOMS {
        uuid id PK
        uuid nutrient_id FK
        string symptom
        string severity
    }
    NUTRIENT_BIOAVAILABILITY_PROFILES {
        uuid id PK
        uuid nutrient_id FK
        uuid food_category_id FK
        string chemical_form
        numeric bioavailability_percent
    }
    SCIENTIFIC_REFERENCES {
        uuid id PK
        text citation
        string source_type
    }
    NUTRIENT_REFERENCES {
        uuid id PK
        uuid nutrient_id FK
        uuid reference_id FK
    }
    SUBSTANCES {
        uuid id PK
        string name
        string category
    }
    NUTRIENT_INTERACTIONS {
        uuid id PK
        uuid nutrient_id FK
        uuid related_nutrient_id FK
        uuid related_substance_id FK
        string interaction_type
        numeric absorption_modifier_percent
    }
    DIETARY_TAGS {
        uuid id PK
        string name
        string category
    }
    FOOD_DIETARY_TAGS {
        uuid id PK
        uuid food_id FK
        uuid tag_id FK
        string presence
    }
```

*(Combine with `ARCHITECTURE.md` §4 for the complete schema — `foods`, `nutrients`, `blood_biomarkers`, `recommended_daily_allowances`, `upper_limits` are defined there and referenced here by FK.)*

---

## 4. Repository Interfaces Added

| Interface | Implementation | Key methods |
|---|---|---|
| `BiomarkerNutrientMappingRepository` | `SqlAlchemyBiomarkerNutrientMappingRepository` | `get_nutrients_for_biomarker`, `get_biomarkers_for_nutrient` |
| `NutrientSymptomRepository` | `SqlAlchemyNutrientSymptomRepository` | `get_deficiency_symptoms`, `get_excess_symptoms` |
| `BioavailabilityRepository` | `SqlAlchemyBioavailabilityRepository` | `get_profiles_for_nutrient`, `get_best_match(nutrient_id, food_category_id)` |
| `ScientificReferenceRepository` | `SqlAlchemyScientificReferenceRepository` | `get_references_for_nutrient` |
| `InteractionRepository` | `SqlAlchemyInteractionRepository` | `get_interactions_for_nutrient`, `get_interaction_between` |
| `DietaryTagRepository` | `SqlAlchemyDietaryTagRepository` | `get_tags_for_food`, `get_tags_for_foods` (batch) |
| `FoodNutrientLookup` (query port) | `SqlAlchemyFoodNutrientLookup` | `top_foods_for_nutrient` |

All follow the same pattern established in the foundation phase: ABC
in `domain/repositories/`, SQLAlchemy implementation in
`infrastructure/db/repositories/`, injected into services via
`api/deps.py`.

---

## 5. Service Architecture

```
BiomarkerInterpreter          (Task 1 — wraps existing BiomarkerService, batch + filter)
        │
        ▼
NutrientSignalMapper          (Task 2 — aggregates biomarker evidence into NutrientSignal[])
        │
        ▼
NutritionRecommendationService (orchestrator)
        │
        ├── CandidateAssembler        — builds FoodCandidate[] from Food/FoodNutrient/DietaryTag repos
        ├── FoodRankingEngine         — Task 5
        │      ├── SafetyFilter[]     — Allergen, Religious, Lifestyle, Pregnancy, Medical, UpperLimit
        │      └── FoodRankingStrategy — RuleBasedRankingStrategy (swap point for ML)
        ├── ExplainabilityEngine      — Task 6
        └── ConfidenceScorer          — Task 7

NutrientKnowledgeService        (Task 3 — independent read model, not part of the ranking call path)
InteractionService               (Task 4 — independent read model, also used inside ranking)
```

**SOLID mapping:**
- *SRP*: each class above has exactly one reason to change (interpretation logic, mapping logic, filter logic, scoring logic, explanation formatting, confidence math).
- *OCP*: new safety filters or a new ranking strategy are added, not edited into, existing classes.
- *LSP*: any `FoodRankingStrategy` (rule-based or future ML) is interchangeable behind `FoodRankingEngine`.
- *ISP*: `FoodNutrientLookup` is a narrow query-only port so `TopFoodSourceFinder` doesn't depend on the full read/write `FoodNutrientRepository`.
- *DIP*: `FoodRankingEngine` and `NutritionRecommendationService` depend only on abstractions (`SafetyFilter`, `FoodRankingStrategy`, repository interfaces), wired to concrete implementations solely in `api/deps.py`.

---

## 6. Task-by-Task Design Notes

**1. Biomarker Interpreter** — `BiomarkerInterpreter` batches calls to
the existing `BiomarkerService.classify_value` (built in the
foundation phase) rather than reimplementing classification, keeping
exactly one place that decides Normal/Borderline/Low/Severely Low.
Output is always a range-comparison label plus the numbers behind it
— never a named condition.

**2. Biomarker → Nutrient mapping** — `BiomarkerNutrientMapping` is a
full association entity (not a bare join table) carrying `direction`
and `inference_strength`, because the same "LOW ferritin" fact means
something different in strength than "LOW albumin" for iron/protein
status respectively. `NutrientSignalMapper` resolves both mapping
directions (one biomarker → many nutrients, one nutrient → many
biomarkers) and aggregates multiple biomarkers pointing at the same
nutrient by taking the strongest contributing signal (verified in
`test_nutrient_signal_mapper.py`: Ferritin + Hemoglobin both low →
one aggregated Iron deficiency signal).

**3. Nutrient Knowledge Base** — `NutrientKnowledgeService.get_profile`
assembles RDA (existing table), UL (existing table), deficiency/excess
symptoms (new), bioavailability profiles (new), top food sources
(derived from existing `food_nutrients`, not duplicated), and
scientific references (new) into one `NutrientProfileDTO`.

**4. Food/Drug Interactions** — `NutrientInteraction` uses two
nullable FKs (`related_nutrient_id`, `related_substance_id`) with a
Postgres CHECK constraint requiring exactly one to be set, so one
table and one repository method (`get_interactions_for_nutrient`)
serve both food-food synergies (Iron + Vitamin C) and drug-food
interactions (Vitamin K + Warfarin) without parallel schemas.

**5. Food Ranking architecture** — see §7 (workflow) below; the
two-stage hard-filter/soft-score split is the core design decision,
documented in `ranking/ports.py`.

**6. Explainability Engine** — deliberately separated from scoring:
the ranking strategy emits raw `RecommendationReason` objects as a
byproduct of computing each score component; `ExplainabilityEngine`
curates them (drops near-zero-impact noise, sorts by |impact|, caps
to `max_reasons`) into what's actually shown. This split means an ML
strategy that produces different-shaped reasons (e.g. per-feature
importances) still flows through the same curation step.

**7. Confidence Score architecture** — `ConfidenceScorer` is
structural, not a model's self-reported certainty: it measures how
much supporting data actually existed (fraction of nutrient
priorities with amount data, strength of the underlying biomarker
signal, availability of bioavailability/interaction data) so a
recommendation backed by thin data is visibly less trustworthy than
one backed by complete data, regardless of which ranking strategy
produced the score itself.

---

## 7. Recommendation Workflow

```mermaid
sequenceDiagram
    participant Client
    participant API as recommendations router
    participant Orchestrator as NutritionRecommendationService
    participant Interp as BiomarkerInterpreter
    participant Mapper as NutrientSignalMapper
    participant Assembler as CandidateAssembler
    participant Engine as FoodRankingEngine
    participant Filters as SafetyFilter[]
    participant Strategy as FoodRankingStrategy
    participant Explain as ExplainabilityEngine
    participant Confidence as ConfidenceScorer

    Client->>API: POST /recommendations/from-biomarkers
    API->>Orchestrator: recommend_from_biomarkers(readings, context)
    Orchestrator->>Interp: interpret_batch(readings)
    Interp-->>Orchestrator: classifications (Normal/Borderline/Low/Severely Low)
    Orchestrator->>Mapper: map_to_nutrient_signals(abnormal)
    Mapper-->>Orchestrator: NutrientSignal[] (deficiency/excess + strength)
    Orchestrator->>Assembler: assemble_by_ids(candidate_food_ids)
    Assembler-->>Orchestrator: FoodCandidate[] (nutrients + dietary tags)
    Orchestrator->>Engine: rank(candidates, context, bioavailability, interactions)
    loop each candidate
        Engine->>Filters: check(candidate, context)
        alt hard safety violation
            Filters-->>Engine: SAFETY_EXCLUSION reason
        else passes (maybe with caution)
            Filters-->>Engine: None / UPPER_LIMIT_CAUTION
            Engine->>Strategy: score(candidate, context, bioavailability, interactions)
            Strategy-->>Engine: FoodScoreBreakdown plus reasons
        end
    end
    Engine-->>Orchestrator: RankedCandidate[] (sorted, excluded last)
    loop each surviving candidate (top N)
        Orchestrator->>Explain: explain(reasons, cautions)
        Explain-->>Orchestrator: curated RecommendationReason[]
        Orchestrator->>Confidence: score(candidate, context, signals, data)
        Confidence-->>Orchestrator: ConfidenceBreakdown
    end
    Orchestrator-->>API: FoodRecommendation[] (score plus reasons plus confidence)
    API-->>Client: 200 OK
```

**Two entry points**, both ending in the same ranking pipeline:
- `POST /recommendations/from-biomarkers` — starts from raw lab
  readings; nutrient priorities are derived automatically via the
  interpreter + mapper.
- `POST /recommendations/from-priorities` — starts from an explicit
  `UserNutritionContext` (already-known nutrient priorities), for
  re-ranking after a preference change without re-interpreting labs.

---

## 8. Designing for a Future ML Ranking Engine

The entire "swap rule-based for ML" story lives in one interface:

```python
class FoodRankingStrategy(ABC):
    def score(self, candidate, context, bioavailability_by_nutrient, interactions_by_nutrient) -> FoodScoreBreakdown: ...
```

To introduce ML later:
1. Implement `MLRankingStrategy(FoodRankingStrategy)` — internally
   call a model, but still return a `FoodScoreBreakdown` (the model
   can emit its own reasons, or a thin adapter can translate
   feature-importances into `RecommendationReason` objects).
2. Change one line in `api/deps.py`:
   `ranking_strategy=RuleBasedRankingStrategy()` becomes `MLRankingStrategy()`.
3. Nothing else changes: `FoodRankingEngine`, every `SafetyFilter`,
   `ExplainabilityEngine`, `ConfidenceScorer`, and
   `NutritionRecommendationService` are all strategy-agnostic by
   construction (Dependency Inversion + Liskov Substitution).

Safety filters are explicitly **excluded** from this swap — allergy,
religious, pregnancy, and medical exclusions stay deterministic and
rule-based permanently, regardless of what ranks the survivors,
because those are correctness/safety constraints, not preference
optimization.

---

## 9. Verification Performed in This Build

No live database was available in this sandbox, so verification
focused on what's testable without one:

- All new/changed files pass `python -m py_compile`.
- `Base.metadata` registers all 10 new tables alongside the 12 from
  the foundation phase (22 total) — confirmed via a live import.
- The FastAPI app boots and all new routes
  (`/biomarker-interpretation`, `/nutrients/{id}/profile`,
  `/interactions/nutrients/{id}`, `/recommendations/from-biomarkers`,
  `/recommendations/from-priorities`) appear in the OpenAPI schema.
- 16 pytest tests pass, including:
  - Full ranking-engine pipeline against in-memory `FoodCandidate`
    data (allergen exclusion, religious-certification exclusion,
    bioavailability/interaction score boosts, explainability
    capping/sorting, confidence reflecting data completeness).
  - Multi-biomarker to single-nutrient-signal aggregation (Ferritin +
    Hemoglobin both low leads to one Iron deficiency signal at the
    strongest contributing weight).
- The Alembic migration (`0002_nutrition_intelligence_layer.py`)
  imports and its `upgrade`/`downgrade` functions load without error;
  it has not been run against a live Postgres instance in this
  sandbox — same caveat as the foundation-phase migration.
