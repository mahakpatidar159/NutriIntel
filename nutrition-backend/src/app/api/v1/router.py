from fastapi import APIRouter

from app.api.v1.routers import (
    auth,
    biomarker_interpretation,
    biomarkers,
    blood_reports,
    foods,
    ingestion,
    interactions,
    knowledge_ingestion,
    meal_plans,
    nutrient_knowledge,
    nutrients,
    progress,
    recommendations,
    serving_sizes,
)

api_router = APIRouter()
api_router.include_router(foods.router)
api_router.include_router(nutrients.router)
api_router.include_router(biomarkers.router)
api_router.include_router(meal_plans.router)
api_router.include_router(progress.router)
api_router.include_router(ingestion.router)
# Nutrition Intelligence Layer
api_router.include_router(biomarker_interpretation.router)
api_router.include_router(nutrient_knowledge.router)
api_router.include_router(interactions.router)
api_router.include_router(recommendations.router)
# Scientific Knowledge Base ETL
api_router.include_router(knowledge_ingestion.router)
# Blood Report Processing (Phase 2)
api_router.include_router(blood_reports.router)
# Serving Size Calculator (Phase 4)
api_router.include_router(serving_sizes.router)
# Authentication and User Management (Phase 7)
api_router.include_router(auth.router)
