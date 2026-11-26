"""
Central configuration for the Streamlit frontend.

Nothing in this file invents backend behavior — it only holds
connection settings and pure-UI constants (colors, meal slot labels
that mirror MEAL_SLOTS in the backend's meal_planner/dto.py, etc).
"""
import os

# --- Backend connection -----------------------------------------------
API_BASE_URL = os.environ.get("NUTRITION_API_BASE_URL", "http://localhost:8000/api/v1")
REQUEST_TIMEOUT_SECONDS = 30

# --- Theme (white / teal / navy healthcare SaaS palette) ---------------
COLORS = {
    "teal": "#0F9B8E",
    "teal_dark": "#0B7C71",
    "teal_light": "#E6F6F4",
    "navy": "#0B2545",
    "navy_light": "#13315C",
    "white": "#FFFFFF",
    "bg_light": "#F7FAFA",
    "bg_dark": "#0E1621",
    "surface_dark": "#16202C",
    "text_dark": "#0B2545",
    "text_light": "#E7EEF5",
    "danger": "#D64545",
    "warning": "#E0A100",
    "success": "#1E9E6B",
    "muted": "#5A6A7D",
    "border_light": "#DDE7E6",
    "border_dark": "#233240",
}

# --- Domain constants that mirror the backend exactly -------------------
# Mirrors app.services.meal_planner.dto.MEAL_SLOTS — display labels only.
MEAL_SLOT_LABELS = {
    "breakfast": "Breakfast",
    "morning_snack": "Morning Snack",
    "lunch": "Lunch",
    "evening_snack": "Evening Snack",
    "dinner": "Dinner",
}
MEAL_SLOTS_ORDER = ["breakfast", "morning_snack", "lunch", "evening_snack", "dinner"]

# Mirrors the `gender` Field(pattern="^(male|female)$") used across
# blood_reports.py, biomarkers.py, serving_sizes.py, biomarker_interpretation.py,
# nutrient_knowledge.py, progress.py. The backend does not accept any
# other value — do not add options here without a backend change.
GENDER_OPTIONS = ["male", "female"]

# Mirrors BiomarkerClassificationDTO.status / ProgressTrendPointDTO.status
# possible values as documented in the backend DTOs.
STATUS_COLORS = {
    "normal": COLORS["success"],
    "borderline": COLORS["warning"],
    "low": COLORS["danger"],
    "severely_low": "#A32020",
    "high": COLORS["danger"],
}

# Mirrors TREND_DIRECTIONS in progress_tracking/dto.py
TREND_COLORS = {
    "improving": COLORS["success"],
    "worsening": COLORS["danger"],
    "stable": COLORS["muted"],
    "insufficient_data": COLORS["muted"],
}

APP_NAME = "NutriIntel"
APP_TAGLINE = "Explainable, data-driven nutrition intelligence"
