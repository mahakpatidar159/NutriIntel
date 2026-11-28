import streamlit as st

from components.sidebar import render_sidebar
from components.theme import inject_theme
from components.theme_mode import init_theme
from utils.session import init_session_state, is_admin, is_authenticated

st.set_page_config(page_title="NutriIntel", page_icon="🩺", layout="wide")
init_session_state()
init_theme()

home_page = st.Page("pages/home.py", title="Home", icon="🏠", default=True)
blood_reports_page = st.Page("pages/blood_reports.py", title="Blood Reports", icon="🩸")
recommendations_page = st.Page("pages/recommendations.py", title="Recommendations", icon="🎯")
serving_sizes_page = st.Page("pages/serving_sizes.py", title="Serving Sizes", icon="🍽️")
meal_planner_page = st.Page("pages/meal_planner.py", title="Meal Planner", icon="📅")
progress_page = st.Page("pages/progress.py", title="Progress", icon="📈")
foods_page = st.Page("pages/foods_nutrients.py", title="Foods & Nutrients", icon="🥗")
admin_page = st.Page("pages/admin.py", title="Admin", icon="🛠️")

if is_authenticated():
    pages = [
        home_page, blood_reports_page, recommendations_page, serving_sizes_page,
        meal_planner_page, progress_page, foods_page,
    ]
    if is_admin():
        pages.append(admin_page)
else:
    pages = [home_page]

pg = st.navigation(pages)

inject_theme()
render_sidebar()
pg.run()
