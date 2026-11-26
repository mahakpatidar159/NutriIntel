import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from services import serving_size_service
from utils.ui import empty_state, fmt_num, show_api_error, toast_success

require_auth()

st.markdown('<div class="nutri-header"><h1>🍽️ Serving Sizes</h1></div>', unsafe_allow_html=True)
st.caption(
    "Converts your ranked recommendations into practical household portions — capped by "
    "Upper Limits, rounded to real-world measures. Only 'increase' priorities are sized; "
    "'limit' priorities are intentionally skipped (that's the safety filters' job)."
)

recs = st.session_state.get("last_recommendations")
priorities = st.session_state.get("last_nutrient_priorities")

if not recs or not priorities:
    empty_state(
        "Nothing to size yet",
        "Generate recommendations on the Recommendations page first — this page automatically "
        "picks up its output.",
        "🍽️",
    )
else:
    st.info(f"Using {len(recs)} recommendation(s) and {len(priorities)} nutrient priority/priorities from your last run.")

    increase_count = sum(1 for p in priorities if p["direction"] == "increase")
    if increase_count == 0:
        st.warning(
            "None of your current priorities are 'increase' direction — the calculator has "
            "nothing to size (limit-direction priorities are never sized)."
        )

    demographics = st.session_state["demographics"]
    d1, d2 = st.columns(2)
    gender = d1.selectbox("Gender", ["male", "female"], index=["male", "female"].index(demographics.get("gender", "female")))
    age_years = d2.number_input("Age (years)", min_value=0, max_value=130, value=demographics.get("age_years", 30))

    if st.button("Calculate serving sizes", type="primary", disabled=increase_count == 0):
        with st.spinner("Calculating household serving sizes..."):
            try:
                breakdowns = serving_size_service.calculate_servings(
                    gender=gender,
                    age_years=int(age_years),
                    recommendations=recs,
                    nutrient_priorities=priorities,
                )
                st.session_state["last_serving_breakdowns"] = breakdowns
                toast_success(f"Calculated {len(breakdowns)} serving breakdown(s).")
            except ApiError as exc:
                show_api_error(exc, "Serving size calculation failed")

    st.divider()
    breakdowns = st.session_state.get("last_serving_breakdowns")
    if breakdowns:
        for b in breakdowns:
            st.markdown('<div class="nutri-card">', unsafe_allow_html=True)
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"#### {b['food_name']}")
            c2.metric("Rounded quantity", f"{fmt_num(b['rounded_grams'])} g")

            hm = b.get("household_measure")
            if hm:
                st.markdown(f"**Household measure:** {fmt_num(hm['quantity'])} × {hm['description']}"
                            f" ({fmt_num(hm['total_gram_weight'])} g total)")
            else:
                st.caption("No household measure available — gram amount only.")

            nc = b["nutrient_contribution"]
            cols = st.columns(4)
            cols[0].metric("Nutrient", nc["nutrient_name"])
            cols[1].metric("Supplies", f"{fmt_num(nc['supplied_amount'])} {nc['unit']}")
            cols[2].metric("Target", f"{fmt_num(nc['required_amount'])} {nc['unit']}")
            cols[3].metric("% of target", f"{fmt_num(nc['contribution_percent'], 1)}%")

            if b.get("capped_by_upper_limit"):
                st.warning(f"⚠️ Capped by Upper Limit ({fmt_num(nc.get('upper_limit_amount'))} {nc['unit']}) for safety.")

            st.caption(b["calculation_summary"])
            st.markdown('</div>', unsafe_allow_html=True)

        st.success("These serving sizes are now available on the **Meal Planner** page.")
    else:
        empty_state("No serving sizes calculated yet", "Click the button above to calculate.", "🍽️")
