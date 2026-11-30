"""
Composition root for the API layer. This is the only place that
knows both the abstract interfaces (domain) and their concrete
SQLAlchemy implementations (infrastructure) — routers depend only on
the service classes returned here, via FastAPI's `Depends`.
"""
from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.infrastructure.db.repositories.food_repository_impl import SqlAlchemyFoodRepository
from app.infrastructure.db.repositories.nutrient_repository_impl import (
    SqlAlchemyFoodNutrientRepository,
    SqlAlchemyNutrientRepository,
)
from app.infrastructure.db.repositories.reference_data_repository_impl import (
    SqlAlchemyBiomarkerRepository,
    SqlAlchemyRDARepository,
    SqlAlchemyUpperLimitRepository,
)
from app.services.biomarker_service import BiomarkerService
from app.services.food_service import FoodService

# --- Nutrition Intelligence Layer ---
from app.infrastructure.db.repositories.biomarker_nutrient_mapping_repository_impl import (
    SqlAlchemyBiomarkerNutrientMappingRepository,
)
from app.infrastructure.db.repositories.dietary_tag_repository_impl import SqlAlchemyDietaryTagRepository
from app.infrastructure.db.repositories.food_nutrient_lookup_impl import SqlAlchemyFoodNutrientLookup
from app.services.nutrition_intelligence.auto_candidates import AutoCandidateSelector
from app.services.report_extraction_service import ReportExtractionService
from app.infrastructure.db.repositories.interaction_repository_impl import SqlAlchemyInteractionRepository
from app.infrastructure.db.repositories.nutrient_knowledge_repository_impl import (
    SqlAlchemyBioavailabilityRepository,
    SqlAlchemyNutrientSymptomRepository,
    SqlAlchemyScientificReferenceRepository,
)
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.candidate_assembler import CandidateAssembler
from app.services.nutrition_intelligence.confidence import ConfidenceScorer
from app.services.nutrition_intelligence.explainability import ExplainabilityEngine
from app.services.nutrition_intelligence.interaction_service import InteractionService
from app.services.nutrition_intelligence.nutrient_knowledge_service import (
    NutrientKnowledgeService,
    TopFoodSourceFinder,
)
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper
from app.services.nutrition_intelligence.ranking.engine import FoodRankingEngine
from app.services.nutrition_intelligence.ranking.rule_based_strategy import RuleBasedRankingStrategy
from app.services.nutrition_intelligence.ranking.safety_filters import (
    AllergenSafetyFilter,
    LifestyleRestrictionFilter,
    MedicalContraindicationFilter,
    PregnancySafetyFilter,
    ReligiousRestrictionFilter,
)
from app.services.nutrition_intelligence.recommendation_service import NutritionRecommendationService

# --- Scientific Knowledge Base (ETL importers) ---
from app.infrastructure.db.repositories.condition_and_alias_repository_impl import SqlAlchemyFoodAliasRepository
from app.infrastructure.db.repositories.knowledge_registry_repository_impl import (
    SqlAlchemyKnowledgeImportBatchRepository,
    SqlAlchemyKnowledgeSourceRepository,
)
from app.infrastructure.db.repositories.serving_size_repository_impl import SqlAlchemyServingSizeRepository
from app.infrastructure.ingestion.dietary_tags.seeder import DietaryTagSeeder
from app.infrastructure.ingestion.reference_data.importers import (
    BiomarkerCatalogImporter,
    BiomarkerNutrientMappingImporter,
    FoodAliasImporter,
    KnowledgeSourceImporter,
    ReferenceRangeImporter,
    ServingSizeImporter,
    SymptomImporter,
)


def get_food_service(db: Session = Depends(get_db)) -> Generator[FoodService, None, None]:
    food_repo = SqlAlchemyFoodRepository(db)
    food_nutrient_repo = SqlAlchemyFoodNutrientRepository(db)
    yield FoodService(food_repo, food_nutrient_repo)


def get_biomarker_service(db: Session = Depends(get_db)) -> Generator[BiomarkerService, None, None]:
    biomarker_repo = SqlAlchemyBiomarkerRepository(db)
    yield BiomarkerService(biomarker_repo)


def get_nutrient_repository(db: Session = Depends(get_db)) -> Generator[SqlAlchemyNutrientRepository, None, None]:
    yield SqlAlchemyNutrientRepository(db)


# --- Nutrition Intelligence Layer composition ---

def get_nutrient_knowledge_service(
    db: Session = Depends(get_db),
) -> Generator[NutrientKnowledgeService, None, None]:
    food_nutrient_lookup = SqlAlchemyFoodNutrientLookup(db)
    yield NutrientKnowledgeService(
        nutrient_repo=SqlAlchemyNutrientRepository(db),
        rda_repo=SqlAlchemyRDARepository(db),
        ul_repo=SqlAlchemyUpperLimitRepository(db),
        symptom_repo=SqlAlchemyNutrientSymptomRepository(db),
        bioavailability_repo=SqlAlchemyBioavailabilityRepository(db),
        reference_repo=SqlAlchemyScientificReferenceRepository(db),
        food_repo=SqlAlchemyFoodRepository(db),
        top_food_source_finder=TopFoodSourceFinder(food_nutrient_lookup),
    )


def get_interaction_service(db: Session = Depends(get_db)) -> Generator[InteractionService, None, None]:
    yield InteractionService(SqlAlchemyInteractionRepository(db))


def get_nutrient_signal_mapper(db: Session = Depends(get_db)) -> Generator[NutrientSignalMapper, None, None]:
    yield NutrientSignalMapper(SqlAlchemyBiomarkerNutrientMappingRepository(db))


def get_recommendation_service(
    db: Session = Depends(get_db),
) -> Generator[NutritionRecommendationService, None, None]:
    biomarker_interpreter = BiomarkerInterpreter(BiomarkerService(SqlAlchemyBiomarkerRepository(db)))
    signal_mapper = NutrientSignalMapper(SqlAlchemyBiomarkerNutrientMappingRepository(db))
    candidate_assembler = CandidateAssembler(
        food_repo=SqlAlchemyFoodRepository(db),
        food_nutrient_repo=SqlAlchemyFoodNutrientRepository(db),
        dietary_tag_repo=SqlAlchemyDietaryTagRepository(db),
    )

    # Safety filters are fixed at composition time; the one exception
    # (UpperLimitSafetyFilter) is built per-request inside the service
    # because its thresholds depend on the caller's gender/age — see
    # NutritionRecommendationService._recommend.
    ranking_engine = FoodRankingEngine(
        safety_filters=[
            AllergenSafetyFilter(),
            ReligiousRestrictionFilter(),
            LifestyleRestrictionFilter(),
            PregnancySafetyFilter(),
            MedicalContraindicationFilter(),
        ],
        # Swap this single line for an MLRankingStrategy() later —
        # nothing else in this function or in NutritionRecommendationService
        # needs to change.
        ranking_strategy=RuleBasedRankingStrategy(),
    )

    yield NutritionRecommendationService(
        biomarker_interpreter=biomarker_interpreter,
        nutrient_signal_mapper=signal_mapper,
        candidate_assembler=candidate_assembler,
        ranking_engine=ranking_engine,
        explainability_engine=ExplainabilityEngine(),
        confidence_scorer=ConfidenceScorer(),
        bioavailability_repo=SqlAlchemyBioavailabilityRepository(db),
        interaction_repo=SqlAlchemyInteractionRepository(db),
        upper_limit_repo=SqlAlchemyUpperLimitRepository(db),
        auto_candidate_selector=AutoCandidateSelector(SqlAlchemyFoodNutrientLookup(db)),
    )


# --- Scientific Knowledge Base ETL composition ---
# Each importer gets its own dependency provider (rather than forcing
# them through the food-composition ingestion endpoint's single-Loader
# pattern) because these importers need different repository
# combinations per dataset — see api/v1/routers/knowledge_ingestion.py.

def get_knowledge_source_importer(db: Session = Depends(get_db)) -> Generator[KnowledgeSourceImporter, None, None]:
    yield KnowledgeSourceImporter(SqlAlchemyKnowledgeSourceRepository(db))


def get_biomarker_catalog_importer(db: Session = Depends(get_db)) -> Generator[BiomarkerCatalogImporter, None, None]:
    yield BiomarkerCatalogImporter(
        SqlAlchemyBiomarkerRepository(db),
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_import_batch_repository(
    db: Session = Depends(get_db),
) -> Generator[SqlAlchemyKnowledgeImportBatchRepository, None, None]:
    yield SqlAlchemyKnowledgeImportBatchRepository(db)


def get_dietary_tag_seeder(db: Session = Depends(get_db)) -> Generator[DietaryTagSeeder, None, None]:
    yield DietaryTagSeeder(db)


def get_report_extraction_service(db: Session = Depends(get_db)) -> Generator[ReportExtractionService, None, None]:
    yield ReportExtractionService(SqlAlchemyBiomarkerRepository(db))


def get_reference_range_importer(db: Session = Depends(get_db)) -> Generator[ReferenceRangeImporter, None, None]:
    yield ReferenceRangeImporter(
        SqlAlchemyBiomarkerRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_biomarker_nutrient_mapping_importer(
    db: Session = Depends(get_db),
) -> Generator[BiomarkerNutrientMappingImporter, None, None]:
    yield BiomarkerNutrientMappingImporter(
        SqlAlchemyBiomarkerRepository(db),
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyBiomarkerNutrientMappingRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_deficiency_symptom_importer(db: Session = Depends(get_db)) -> Generator[SymptomImporter, None, None]:
    yield SymptomImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyNutrientSymptomRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
        is_deficiency=True,
    )


def get_toxicity_symptom_importer(db: Session = Depends(get_db)) -> Generator[SymptomImporter, None, None]:
    yield SymptomImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyNutrientSymptomRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
        is_deficiency=False,
    )


def get_serving_size_importer(db: Session = Depends(get_db)) -> Generator[ServingSizeImporter, None, None]:
    yield ServingSizeImporter(
        SqlAlchemyFoodRepository(db),
        SqlAlchemyServingSizeRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_food_alias_importer(db: Session = Depends(get_db)) -> Generator[FoodAliasImporter, None, None]:
    yield FoodAliasImporter(
        SqlAlchemyFoodRepository(db),
        SqlAlchemyFoodAliasRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


# --- Phase 1 additions: nutrient catalog, IFCT foods, ICMR RDA/UL,
# real-shape food interactions, and wide-format symptom/alias imports ---
from app.infrastructure.db.repositories.food_category_repository_impl import SqlAlchemyFoodCategoryRepository
from app.infrastructure.db.repositories.food_drug_interaction_repository_impl import (
    SqlAlchemyDrugFoodInteractionRepository,
)
from app.infrastructure.db.repositories.substance_repository_impl import SqlAlchemySubstanceRepository
from app.infrastructure.ingestion.reference_data.food_interaction_source_importer import (
    FoodInteractionSourceImporter,
)
from app.infrastructure.ingestion.reference_data.icmr_rda_ul_importer import (
    IcmrRdaImporter,
    IcmrUpperLimitImporter,
)
from app.infrastructure.ingestion.reference_data.nutrient_catalog_importer import NutrientCatalogImporter
from app.infrastructure.ingestion.reference_data.wide_food_alias_importer import WideFoodAliasImporter
from app.infrastructure.ingestion.reference_data.wide_symptom_importer import (
    WideDeficiencySymptomImporter,
    WideToxicitySymptomImporter,
)


def get_nutrient_catalog_importer(db: Session = Depends(get_db)) -> Generator[NutrientCatalogImporter, None, None]:
    yield NutrientCatalogImporter(SqlAlchemyNutrientRepository(db))


def get_icmr_rda_importer(db: Session = Depends(get_db)) -> Generator[IcmrRdaImporter, None, None]:
    yield IcmrRdaImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyRDARepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_icmr_upper_limit_importer(db: Session = Depends(get_db)) -> Generator[IcmrUpperLimitImporter, None, None]:
    yield IcmrUpperLimitImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyUpperLimitRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_food_interaction_source_importer(
    db: Session = Depends(get_db),
) -> Generator[FoodInteractionSourceImporter, None, None]:
    yield FoodInteractionSourceImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemySubstanceRepository(db),
        SqlAlchemyInteractionRepository(db),
        SqlAlchemyDrugFoodInteractionRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_wide_deficiency_symptom_importer(
    db: Session = Depends(get_db),
) -> Generator[WideDeficiencySymptomImporter, None, None]:
    yield WideDeficiencySymptomImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyNutrientSymptomRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_wide_toxicity_symptom_importer(
    db: Session = Depends(get_db),
) -> Generator[WideToxicitySymptomImporter, None, None]:
    yield WideToxicitySymptomImporter(
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyNutrientSymptomRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_wide_food_alias_importer(db: Session = Depends(get_db)) -> Generator[WideFoodAliasImporter, None, None]:
    yield WideFoodAliasImporter(
        SqlAlchemyFoodRepository(db),
        SqlAlchemyFoodAliasRepository(db),
        SqlAlchemyKnowledgeSourceRepository(db),
        SqlAlchemyKnowledgeImportBatchRepository(db),
    )


def get_ifct_loader(db: Session = Depends(get_db)):
    from app.infrastructure.ingestion.loader import RepositoryBackedLoader

    yield RepositoryBackedLoader(
        SqlAlchemyFoodRepository(db),
        SqlAlchemyNutrientRepository(db),
        SqlAlchemyFoodNutrientRepository(db),
        SqlAlchemyFoodCategoryRepository(db),
    )


# --- Phase 2: Blood Report Processing ---
from app.infrastructure.db.repositories.blood_report_repository_impl import (
    SqlAlchemyBloodReportRepository,
)
from app.services.blood_report_service import BloodReportProcessingService


def get_blood_report_service(
    db: Session = Depends(get_db),
) -> Generator[BloodReportProcessingService, None, None]:
    biomarker_repo = SqlAlchemyBiomarkerRepository(db)
    yield BloodReportProcessingService(
        biomarker_repo=biomarker_repo,
        blood_report_repo=SqlAlchemyBloodReportRepository(db),
        biomarker_interpreter=BiomarkerInterpreter(BiomarkerService(biomarker_repo)),
        signal_mapper=NutrientSignalMapper(SqlAlchemyBiomarkerNutrientMappingRepository(db)),
    )


# --- Phase 4: Serving Size Calculator ---
from app.services.serving_size.calculator import ServingSizeCalculator
from app.services.serving_size.service import ServingSizeService


def get_serving_size_service(
    db: Session = Depends(get_db),
) -> Generator[ServingSizeService, None, None]:
    calculator = ServingSizeCalculator(
        food_nutrient_repo=SqlAlchemyFoodNutrientRepository(db),
        nutrient_repo=SqlAlchemyNutrientRepository(db),
        serving_size_repo=SqlAlchemyServingSizeRepository(db),
        upper_limit_repo=SqlAlchemyUpperLimitRepository(db),
    )
    yield ServingSizeService(calculator=calculator, rda_repo=SqlAlchemyRDARepository(db))


# --- Phase 5: Meal Planner ---
from app.infrastructure.db.repositories.condition_and_alias_repository_impl import (
    SqlAlchemyMedicalConditionRepository,
)
from app.infrastructure.db.repositories.meal_plan_repository_impl import SqlAlchemyMealPlanRepository
from app.services.meal_planner.meal_planner_service import MealPlannerService


def get_meal_plan_repository(
    db: Session = Depends(get_db),
) -> Generator[SqlAlchemyMealPlanRepository, None, None]:
    yield SqlAlchemyMealPlanRepository(db)


def get_meal_planner_service(
    db: Session = Depends(get_db),
) -> Generator[MealPlannerService, None, None]:
    yield MealPlannerService(
        medical_condition_repo=SqlAlchemyMedicalConditionRepository(db),
        food_repo=SqlAlchemyFoodRepository(db),
        meal_plan_repo=SqlAlchemyMealPlanRepository(db),
    )


# --- Phase 6: Progress Tracking ---
from app.infrastructure.db.repositories.progress_record_repository_impl import (
    SqlAlchemyProgressRecordRepository,
)
from app.services.progress_tracking.service import ProgressTrackingService


def get_progress_record_repository(
    db: Session = Depends(get_db),
) -> Generator[SqlAlchemyProgressRecordRepository, None, None]:
    yield SqlAlchemyProgressRecordRepository(db)


def get_progress_tracking_service(
    db: Session = Depends(get_db),
) -> Generator[ProgressTrackingService, None, None]:
    biomarker_repo = SqlAlchemyBiomarkerRepository(db)
    yield ProgressTrackingService(
        progress_repo=SqlAlchemyProgressRecordRepository(db),
        biomarker_repo=biomarker_repo,
        biomarker_service=BiomarkerService(biomarker_repo),
    )


# --- Phase 7: Authentication and User Management ---
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.infrastructure.db.repositories.user_repository_impl import SqlAlchemyUserRepository
from app.services.auth.dto import UserDTO
from app.services.auth.service import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
    UserNotFoundError,
)

# `auto_error=True` means FastAPI itself returns 403 for a missing
# Authorization header before get_current_user is even called; the
# explicit 401s below cover a header that's present but invalid.
_bearer_scheme = HTTPBearer(auto_error=True)


def get_auth_service(db: Session = Depends(get_db)) -> Generator[AuthService, None, None]:
    settings = get_settings()
    yield AuthService(
        user_repo=SqlAlchemyUserRepository(db),
        jwt_secret_key=settings.JWT_SECRET_KEY,
        jwt_algorithm=settings.JWT_ALGORITHM,
        access_token_expire_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        password_hash_iterations=settings.PASSWORD_HASH_ITERATIONS,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserDTO:
    """The dependency any authenticated endpoint depends on. Consumed
    directly by `GET /auth/me` (round-trip proof that a token issued
    by `POST /auth/login` resolves back to the right user) and
    indirectly by every admin endpoint via `require_admin` below,
    which now gates `ingestion.py` and `knowledge_ingestion.py` at
    the router level (Phase 8, HANDOFF.md item 8)."""
    try:
        return auth_service.get_current_user(credentials.credentials)
    except (InvalidCredentialsError, InactiveUserError, UserNotFoundError) as exc:
        raise HTTPException(
            status_code=401, detail=str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc


def require_admin(current_user: UserDTO = Depends(get_current_user)) -> UserDTO:
    """Applied at the router level to both `ingestion.py` and
    `knowledge_ingestion.py` (`dependencies=[Depends(require_admin)]`),
    so every endpoint in those two routers requires a valid access
    token from an `is_admin` user before any handler runs."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="admin privileges required")
    return current_user
