"""
Session-state schema and helpers shared by every page.

This is the "pipeline glue": outputs from one workflow stage
(Blood Reports -> Recommendations -> Serving Sizes -> Meal Planner ->
Progress Tracking) are stashed here so later pages can consume them
automatically instead of requiring the user to copy/paste JSON.
"""
import time

import streamlit as st

DEFAULTS = {
    # --- Auth ---
    "access_token": None,
    "token_expires_at": None,  # epoch seconds — set via set_token(), not the raw expires_in duration
    "current_user": None,  # UserDTO dict: id, email, display_name, is_active, is_admin
    "dark_mode": False,
    # --- Pipeline state ---
    "last_blood_report": None,          # BloodReportProcessingResultDTO
    "known_biomarkers": {},             # biomarker_id -> biomarker_name (accumulated from resolved entries)
    "candidate_food_ids": [],           # list of food_id, built via food search/multi-select
    "candidate_food_names": {},         # food_id -> name, for display
    "last_nutrient_priorities": [],     # list[NutrientPriority] used for the last recommendation call
    "last_recommendations": None,       # list[FoodRecommendation]
    "last_serving_breakdowns": None,    # list[ServingSizeBreakdown]
    "last_meal_plan": None,             # MealPlanDTO
    "demographics": {"gender": "female", "age_years": 30},
}


def init_session_state():
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value


def set_token(token_response: dict):
    """Stores the access token from TokenDTO and converts its
    `expires_in` (a duration in seconds) into an absolute epoch
    timestamp so expiry can actually be checked later — storing the
    raw duration under an "_at" key would silently mean nothing."""
    st.session_state["access_token"] = token_response["access_token"]
    expires_in = token_response.get("expires_in")
    st.session_state["token_expires_at"] = (time.time() + expires_in) if expires_in is not None else None


def is_token_expired() -> bool:
    expires_at = st.session_state.get("token_expires_at")
    return bool(expires_at) and time.time() >= expires_at


def is_authenticated() -> bool:
    if is_token_expired():
        return False
    return bool(st.session_state.get("access_token")) and bool(st.session_state.get("current_user"))


def is_admin() -> bool:
    user = st.session_state.get("current_user")
    return bool(user and user.get("is_admin"))


def current_user_id() -> str | None:
    user = st.session_state.get("current_user")
    return user.get("id") if user else None


def logout():
    for key in ("access_token", "token_expires_at", "current_user"):
        st.session_state[key] = DEFAULTS[key]


def remember_biomarkers_from_entries(entries: list[dict]):
    """Called after any blood-report submission/fetch to accumulate
    biomarker_id -> name pairs the user can reuse later (e.g. Progress
    Tracking's 'record a value' form), since the backend has no
    standalone biomarker catalog/listing endpoint."""
    for entry in entries:
        biomarker_id = entry.get("biomarker_id")
        if biomarker_id:
            st.session_state["known_biomarkers"][biomarker_id] = entry.get("raw_biomarker_name", biomarker_id)


def remember_biomarkers_from_classifications(classifications: list[dict]):
    for c in classifications:
        bid = c.get("biomarker_id")
        if bid:
            st.session_state["known_biomarkers"][bid] = c.get("biomarker_name", bid)


def add_candidate_food(food_id: str, name: str):
    if food_id not in st.session_state["candidate_food_ids"]:
        st.session_state["candidate_food_ids"].append(food_id)
    st.session_state["candidate_food_names"][food_id] = name


def remove_candidate_food(food_id: str):
    if food_id in st.session_state["candidate_food_ids"]:
        st.session_state["candidate_food_ids"].remove(food_id)
