import pandas as pd
import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from services import food_service, nutrient_service, recommendation_service
from utils.session import add_candidate_food, remove_candidate_food
from utils.ui import empty_state, fmt_num, show_api_error, toast_success

require_auth()

st.markdown('<div class="nutri-header"><h1>🎯 Recommendations</h1></div>', unsafe_allow_html=True)
st.caption(
    "Ranks foods against your nutrient priorities. Diet-type, allergen and upper-limit filters are applied "
    "to every result (pregnancy and medical-condition filters need data that is not loaded yet)."
)

# ---------------------------------------------------------------------
# Step A: candidate foods (required by both recommendation endpoints —
# the backend has no "list all foods" endpoint, so candidates must be
# built via keyword search).
# ---------------------------------------------------------------------
st.markdown("### Step 1 (optional) — Choose foods to rank")
st.caption(
    "Skip this step and we will choose meal foods rich in the nutrients you need, respecting your diet type and "
    "allergies. Or search (2+ characters) and add foods to rank only those."
)

search_col, btn_col = st.columns([4, 1])
query = search_col.text_input("Search foods", placeholder="e.g. spinach, lentils, almonds", label_visibility="collapsed")
do_search = btn_col.button("Search", use_container_width=True)

if do_search and query and len(query.strip()) >= 2:
    with st.spinner("Searching foods..."):
        try:
            results = food_service.search_foods(query.strip(), limit=15)
            st.session_state["_food_search_results"] = results
        except ApiError as exc:
            show_api_error(exc, "Food search failed")
elif do_search:
    st.warning("Enter at least 2 characters to search.")

if st.session_state.get("_food_search_results"):
    st.write("Search results:")
    for food in st.session_state["_food_search_results"]:
        c1, c2, c3 = st.columns([3, 2, 1])
        c1.markdown(f"**{food['name']}**")
        c2.caption(food.get("description") or food.get("source", ""))
        already_added = food["id"] in st.session_state["candidate_food_ids"]
        if c3.button("Added ✓" if already_added else "Add", key=f"add_{food['id']}", disabled=already_added):
            add_candidate_food(food["id"], food["name"])
            st.rerun()

st.divider()
st.markdown(f"**Selected candidates ({len(st.session_state['candidate_food_ids'])}):**")
if st.session_state["candidate_food_ids"]:
    for fid in list(st.session_state["candidate_food_ids"]):
        name = st.session_state["candidate_food_names"].get(fid, fid)
        c1, c2 = st.columns([6, 1])
        c1.write(f"• {name}")
        if c2.button("Remove", key=f"rm_{fid}"):
            remove_candidate_food(fid)
            st.rerun()
else:
    empty_state("No candidate foods yet", "Search above and add foods to build your candidate list.", "🥗")

st.divider()

# ---------------------------------------------------------------------
# Step B: choose recommendation mode
# ---------------------------------------------------------------------
st.markdown("### Step 2 — Get recommendations")

demographics = st.session_state["demographics"]
mode = st.radio(
    "Mode",
    ["From my blood report (recommended)", "From manual nutrient priorities"],
    horizontal=True,
)

d1, d2, d3 = st.columns(3)
gender = d1.selectbox("Gender", ["male", "female"], index=["male", "female"].index(demographics.get("gender", "female")))
age_years = d2.number_input("Age (years)", min_value=0, max_value=130, value=demographics.get("age_years", 30))
top_n = d3.number_input("How many results?", min_value=1, max_value=100, value=20)

diet_labels = {
    "vegetarian": "Vegetarian (no meat, fish or egg)",
    "eggetarian": "Eggetarian (no meat or fish; egg is OK)",
    "vegan": "Vegan (no animal products)",
}
lifestyle_restrictions = st.multiselect(
    "Diet type", options=list(diet_labels), format_func=diet_labels.get,
    help="Foods that break the chosen diet are excluded. Jain and religious-certification filters are not available yet.",
)
allergen_tags = st.multiselect(
    "Allergens to avoid",
    options=["fish", "shellfish", "egg", "milk", "peanut", "tree_nut", "sesame", "soy", "gluten", "mustard"],
    format_func=lambda a: a.replace("_", " ").title(),
    help="Foods tagged with these allergens are excluded. Tags are derived by rule from the IFCT data and "
    "ignore cross-contact / 'may contain traces'.",
)

with st.expander("More options (pregnancy, medical conditions, preferred / disliked foods)"):
    e1, e2 = st.columns(2)
    is_pregnant = e1.checkbox("Pregnant")
    is_lactating = e2.checkbox("Lactating")
    st.warning(
        "Pregnancy, lactation and medical-condition filters need clinical data that is not loaded yet, "
        "so they do **not** exclude any foods right now. Please check those with a doctor or dietitian."
    )
    medical_conditions_ctx = st.text_input("Medical conditions (comma-separated, no effect yet)", placeholder="ckd, diabetes")
    preferred_food_ids = st.multiselect(
        "Preferred foods (from your candidates)",
        options=st.session_state["candidate_food_ids"],
        format_func=lambda fid: st.session_state["candidate_food_names"].get(fid, fid),
    )
    disliked_food_ids = st.multiselect(
        "Disliked foods (from your candidates)",
        options=st.session_state["candidate_food_ids"],
        format_func=lambda fid: st.session_state["candidate_food_names"].get(fid, fid),
    )


def _build_context(extra_priorities=None) -> dict:
    ctx = {
        "gender": gender,
        "age_years": int(age_years),
        "is_pregnant": is_pregnant,
        "is_lactating": is_lactating,
        "medical_conditions": [s.strip() for s in medical_conditions_ctx.split(",") if s.strip()],
        "allergen_tags": list(allergen_tags),
        "lifestyle_restrictions": list(lifestyle_restrictions),
        "disliked_food_ids": disliked_food_ids,
        "preferred_food_ids": preferred_food_ids,
    }
    if extra_priorities is not None:
        ctx["nutrient_priorities"] = extra_priorities
    return ctx


def _render_recommendations(recs: list[dict]):
    if not recs:
        empty_state("No recommendations", "No candidate foods scored well against your priorities/safety filters.", "🎯")
        return
    for rec in recs:
        with st.container():
            st.markdown('<div class="nutri-card">', unsafe_allow_html=True)
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"#### {rec['food_name']}")
            c2.metric("Score", fmt_num(rec["score"]))
            conf = rec["confidence"]
            st.caption(
                f"Confidence: overall {fmt_num(conf['overall'])} · data completeness {fmt_num(conf['data_completeness'])} "
                f"· signal strength {fmt_num(conf['signal_strength'])} · interaction data {fmt_num(conf['interaction_data_availability'])}"
            )
            if rec["reasons"]:
                for reason in rec["reasons"]:
                    st.markdown(f"- {reason['message']} _(contribution: {fmt_num(reason['score_contribution'])})_")
            st.markdown('</div>', unsafe_allow_html=True)


if mode == "From my blood report (recommended)":
    signals = (st.session_state.get("last_blood_report") or {}).get("nutrient_signals", [])
    if not signals:
        empty_state(
            "No nutrient signals available",
            "Submit a blood report on the Blood Reports page first, or switch to manual priorities below.",
            "🩸",
        )
    else:
        readings = [
            {"biomarker_id": c["biomarker_id"], "value": c["reported_value"]}
            for c in (st.session_state.get("last_blood_report") or {}).get("classifications", [])
        ]
        priorities_preview = [
            {
                "nutrient_id": s["nutrient_id"],
                "direction": "increase" if s["signal"] == "deficiency" else "limit",
                "weight": s["strength"],
            }
            for s in signals
        ]
        st.markdown("**Nutrient priorities derived from your blood report:**")
        preview_df = pd.DataFrame(
            [{"Nutrient": s["nutrient_name"], "Signal": s["signal"], "Strength": s["strength"]} for s in signals]
        )
        st.dataframe(preview_df, use_container_width=True, hide_index=True)

        if st.button("Get recommendations from biomarkers", type="primary"):
            with st.spinner("Ranking foods against your nutrient signals..."):
                try:
                    recs = recommendation_service.recommend_from_biomarkers(
                        readings=readings,
                        gender=gender,
                        age_years=int(age_years),
                        candidate_food_ids=st.session_state["candidate_food_ids"],
                        context=_build_context(),
                        top_n=int(top_n),
                    )
                    st.session_state["last_recommendations"] = recs
                    st.session_state["last_nutrient_priorities"] = priorities_preview
                    toast_success(f"Got {len(recs)} recommendations.")
                except ApiError as exc:
                    show_api_error(exc, "Recommendation failed")

else:
    st.markdown("**Manual nutrient priorities**")
    try:
        with st.spinner("Loading nutrient catalog..."):
            nutrients = nutrient_service.list_nutrients(limit=200)
    except ApiError as exc:
        nutrients = []
        show_api_error(exc, "Could not load nutrients")

    nutrient_lookup = {n["id"]: n["name"] for n in nutrients}
    if "manual_priorities" not in st.session_state:
        st.session_state["manual_priorities"] = []

    with st.form("add_priority_form"):
        pcol1, pcol2, pcol3, pcol4 = st.columns([3, 2, 2, 1])
        chosen_nutrient = pcol1.selectbox(
            "Nutrient", options=list(nutrient_lookup.keys()), format_func=lambda nid: nutrient_lookup.get(nid, nid)
        ) if nutrient_lookup else None
        direction = pcol2.selectbox("Direction", ["increase", "limit"])
        weight = pcol3.number_input("Weight", min_value=0.0, value=1.0, step=0.1)
        add_priority = pcol4.form_submit_button("Add")
    if add_priority and chosen_nutrient:
        st.session_state["manual_priorities"].append(
            {"nutrient_id": chosen_nutrient, "direction": direction, "weight": weight}
        )

    if st.session_state["manual_priorities"]:
        rows = [
            {
                "Nutrient": nutrient_lookup.get(p["nutrient_id"], p["nutrient_id"]),
                "Direction": p["direction"],
                "Weight": p["weight"],
            }
            for p in st.session_state["manual_priorities"]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        if st.button("Clear priorities"):
            st.session_state["manual_priorities"] = []
            st.rerun()

    can_submit = bool(st.session_state["manual_priorities"])  # the food list is optional
    if st.button("Get recommendations from priorities", type="primary", disabled=not can_submit):
        with st.spinner("Ranking foods against your priorities..."):
            try:
                context = _build_context(extra_priorities=st.session_state["manual_priorities"])
                recs = recommendation_service.recommend_with_explicit_priorities(
                    context=context,
                    candidate_food_ids=st.session_state["candidate_food_ids"],
                    top_n=int(top_n),
                )
                st.session_state["last_recommendations"] = recs
                st.session_state["last_nutrient_priorities"] = st.session_state["manual_priorities"]
                toast_success(f"Got {len(recs)} recommendations.")
            except ApiError as exc:
                show_api_error(exc, "Recommendation failed")
    if not can_submit:
        st.caption("Add at least one nutrient priority to continue (choosing foods is optional).")

st.divider()
st.markdown("### Results")
if st.session_state.get("last_recommendations"):
    _render_recommendations(st.session_state["last_recommendations"])
    st.success("These recommendations are now available on the **Serving Sizes** page.")
else:
    empty_state("No recommendations yet", "Run a recommendation above to see ranked foods here.", "🎯")
