import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from services import food_service, interaction_service, nutrient_service
from utils.ui import empty_state, fmt_num, show_api_error

require_auth()

st.markdown('<div class="nutri-header"><h1>🥗 Foods & Nutrients</h1></div>', unsafe_allow_html=True)
st.caption("Browse the food-composition and nutrient knowledge base directly.")

tab_foods, tab_nutrients = st.tabs(["Foods", "Nutrients"])

with tab_foods:
    query = st.text_input("Search foods (min 2 characters)", key="fn_food_query")
    if st.button("Search", key="fn_food_search_btn"):
        if not query or len(query.strip()) < 2:
            st.warning("Enter at least 2 characters.")
        else:
            with st.spinner("Searching..."):
                try:
                    st.session_state["_fn_food_results"] = food_service.search_foods(query.strip(), limit=25)
                except ApiError as exc:
                    show_api_error(exc, "Search failed")

    results = st.session_state.get("_fn_food_results")
    if results:
        for food in results:
            c1, c2, c3 = st.columns([3, 2, 1])
            c1.markdown(f"**{food['name']}**{'  ✓ verified' if food.get('is_verified') else ''}")
            c2.caption(food.get("description") or food.get("source", ""))
            if c3.button("View", key=f"view_food_{food['id']}"):
                st.session_state["_fn_food_detail_id"] = food["id"]
    else:
        empty_state("Search for foods", "Type a food name above (e.g. 'lentils') and search.", "🔍")

    detail_id = st.session_state.get("_fn_food_detail_id")
    if detail_id:
        with st.spinner("Loading food detail..."):
            try:
                detail = food_service.get_food_detail(detail_id)
                st.divider()
                st.markdown(f"### {detail['name']}")
                st.caption(detail.get("description") or "")
                st.caption(f"Source: {detail['source']} · Verified: {detail['is_verified']}")
                if detail.get("nutrients"):
                    import pandas as pd
                    df = pd.DataFrame(detail["nutrients"])[["nutrient_name", "amount_per_100g", "unit"]]
                    df.columns = ["Nutrient", "Amount per 100g", "Unit"]
                    st.dataframe(df, use_container_width=True, hide_index=True)
                else:
                    empty_state("No nutrient data", "No nutrient composition on file for this food.", "🍎")
            except ApiError as exc:
                show_api_error(exc, "Could not load food detail")

with tab_nutrients:
    with st.spinner("Loading nutrient catalog..."):
        try:
            nutrients = nutrient_service.list_nutrients(limit=200)
        except ApiError as exc:
            nutrients = []
            show_api_error(exc, "Could not load nutrients")

    if nutrients:
        lookup = {n["id"]: n["name"] for n in nutrients}
        chosen = st.selectbox("Choose a nutrient", options=list(lookup.keys()), format_func=lambda nid: lookup[nid])
        p1, p2 = st.columns(2)
        gender = p1.selectbox("Gender", ["male", "female"], key="fn_nutrient_gender")
        age_years = p2.number_input("Age (years)", min_value=0, max_value=130, value=30, key="fn_nutrient_age")

        if st.button("Load profile", type="primary"):
            with st.spinner("Loading nutrient profile..."):
                try:
                    profile = nutrient_service.get_nutrient_profile(chosen, gender, int(age_years))
                    st.session_state["_fn_nutrient_profile"] = profile
                except ApiError as exc:
                    show_api_error(exc, "Could not load nutrient profile")
            with st.spinner("Loading interactions..."):
                try:
                    st.session_state["_fn_nutrient_interactions"] = interaction_service.get_nutrient_interactions(chosen)
                except ApiError as exc:
                    show_api_error(exc, "Could not load interactions")

        profile = st.session_state.get("_fn_nutrient_profile")
        if profile:
            st.divider()
            st.markdown(f"### {profile['nutrient_name']} ({profile['nutrient_type']})")
            c1, c2 = st.columns(2)
            c1.metric("RDA", f"{fmt_num(profile['rda_amount'])} {profile['rda_unit'] or ''}" if profile["rda_amount"] else "—")
            c2.metric("Upper Limit", f"{fmt_num(profile['upper_limit_amount'])} {profile['upper_limit_unit'] or ''}" if profile["upper_limit_amount"] else "—")

            if profile["deficiency_symptoms"]:
                st.markdown("**Deficiency symptoms**")
                for s in profile["deficiency_symptoms"]:
                    st.markdown(f"- ({s['severity']}) {s['symptom']}")
            if profile["excess_symptoms"]:
                st.markdown("**Excess symptoms**")
                for s in profile["excess_symptoms"]:
                    st.markdown(f"- ({s['severity']}) {s['symptom']}")
            if profile["top_food_sources"]:
                st.markdown("**Top food sources**")
                for f in profile["top_food_sources"]:
                    st.markdown(f"- {f['food_name']}: {fmt_num(f['amount_per_100g'])} {f['unit']} / 100g")
            if profile["bioavailability_profiles"]:
                st.markdown("**Bioavailability**")
                for b in profile["bioavailability_profiles"]:
                    label = b.get("chemical_form") or "General"
                    st.markdown(f"- {label}: {fmt_num(b['bioavailability_percent'])}% absorbed"
                                + (f" — {b['absorption_notes']}" if b.get("absorption_notes") else ""))
            if profile["references"]:
                st.markdown("**References**")
                for r in profile["references"]:
                    st.markdown(f"- {r['citation']} ({r['source_type']})" + (f" — [link]({r['url']})" if r.get("url") else ""))

        interactions = st.session_state.get("_fn_nutrient_interactions")
        if interactions:
            st.markdown("**Known interactions**")
            for i in interactions:
                st.markdown(f"- **{i['interaction_type']}** with {i['counterpart_name']}: {i['effect_description']}"
                            + (f" ({fmt_num(i['absorption_modifier_percent'])}% absorption modifier)" if i.get("absorption_modifier_percent") is not None else ""))
    else:
        empty_state("No nutrients loaded", "Nutrient catalog is empty or unavailable.", "🧬")
