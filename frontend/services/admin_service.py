"""
Wraps the admin-only ingestion endpoints exactly. Every call here
requires a Bearer token from a user with is_admin=True — the backend
itself enforces this via `require_admin` at the router level
(ingestion.py, knowledge_ingestion.py); the frontend additionally
hides the Admin page in the UI unless is_admin=true.
"""
from api import client

# Food-composition datasets (POST /ingestion/{dataset_name}/import)
FOOD_COMPOSITION_DATASETS_ENDPOINT = "/ingestion/datasets"

# Scientific Knowledge Base datasets: one fixed endpoint per dataset,
# there is no generic {dataset_name} route for these (unlike ingestion.py).
KNOWLEDGE_INGESTION_ENDPOINTS = {
    "Knowledge Sources (dataset #10 — run first)": "/knowledge-ingestion/sources/import",
    "Biomarker Reference Ranges (dataset #1)": "/knowledge-ingestion/reference-ranges/import",
    "Biomarker→Nutrient Mappings": "/knowledge-ingestion/biomarker-nutrient-mappings/import",
    "Deficiency Symptoms": "/knowledge-ingestion/deficiency-symptoms/import",
    "Toxicity Symptoms": "/knowledge-ingestion/toxicity-symptoms/import",
    "Deficiency Symptoms (wide format)": "/knowledge-ingestion/deficiency-symptoms-wide/import",
    "Toxicity Symptoms (wide format)": "/knowledge-ingestion/toxicity-symptoms-wide/import",
    "Serving Sizes": "/knowledge-ingestion/serving-sizes/import",
    "Food Aliases": "/knowledge-ingestion/food-aliases/import",
    "Food Aliases (wide format)": "/knowledge-ingestion/food-aliases-wide/import",
    "Nutrient Catalog": "/knowledge-ingestion/nutrient-catalog/import",
    "IFCT Foods": "/knowledge-ingestion/ifct-foods/import",
    "ICMR RDA": "/knowledge-ingestion/icmr-rda/import",
    "ICMR Upper Limits": "/knowledge-ingestion/icmr-upper-limits/import",
    "Food Interactions": "/knowledge-ingestion/food-interactions/import",
}


def list_food_composition_datasets() -> dict:
    """Returns {"datasets": [dataset_name, ...]} — the registry of importer
    keys accepted by POST /ingestion/{dataset_name}/import."""
    return client.get(FOOD_COMPOSITION_DATASETS_ENDPOINT)


def trigger_food_composition_import(dataset_name: str, file_path: str) -> dict:
    """POST /ingestion/{dataset_name}/import — file_path is a server-side
    path (the backend reads it directly; this is not a file upload)."""
    return client.post(f"/ingestion/{dataset_name}/import", params={"file_path": file_path})


def list_knowledge_ingestion_datasets() -> dict:
    """GET /knowledge-ingestion/datasets."""
    return client.get("/knowledge-ingestion/datasets")


def trigger_knowledge_import(endpoint: str, file_path: str, version_label: str = "unspecified") -> dict:
    """POST to one of KNOWLEDGE_INGESTION_ENDPOINTS. file_path is a
    server-side path the backend reads directly (not a file upload)."""
    return client.post(endpoint, json_body={"file_path": file_path, "version_label": version_label})
