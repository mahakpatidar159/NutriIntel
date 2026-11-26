from datetime import date

import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from config import MEAL_SLOT_LABELS, MEAL_SLOTS_ORDER
from services import meal_plan_service
from utils.session import current_user_id
from utils.ui import empty_state, fmt_num, show_api_error, toast_success

require_auth()

st.markdown('<div class="nutri-header"><h1>📅 Meal Planner</h1></div>', unsafe_allow_html=True)
st.caption(
    "Schedules your already-ranked, already-sized foods into breakfast / morning snack / "
    "lunch / evening snack / dinner across the plan duration."
)

tab_generate, tab_browse = st.tabs(["Generate new plan", "Browse my plans"])

with tab_generate:
    recs = st.session_state.get("last_recommendations")
    breakdowns = st.session_state.get("last_serving_breakdowns")

    if not recs or not breakdowns:
        empty_state(
            "Nothing to schedule yet",
            "Generate recommendations and calculate serving sizes first — this page "
            "automatically picks up their output.",
            "📅",
        )
    else:
        st.info(f"Using {len(recs)} recommendation(s) and {len(breakdowns)} serving breakdown(s) from your last run.")

        g1, g2, g3 = st.columns(3)
        start_date = g1.date_input("Start date", value=date.today())
        duration_days = g2.number_input("Duration (days)", min_value=1, max_value=30, value=7)
        medical_conditions_raw = g3.text_input(
            "Medical conditions (comma-separated)", placeholder="e.g. Chronic Kidney Disease"
        )
        st.caption(
            "⚠️ Note: these must match MedicalCondition catalog names exactly (e.g. "
            "\"Chronic Kidney Disease\") — this is a separate identifier space from the "
            "dietary-tag-based medical conditions on the Recommendations page, per the backend."
        )

        if st.button("Generate meal plan", type="primary"):
            medical_conditions = [s.strip() for s in medical_conditions_raw.split(",") if s.strip()]
            with st.spinner("Scheduling meals across your plan..."):
                try:
                    plan = meal_plan_service.generate_meal_plan(
                        user_id=current_user_id(),
                        recommendations=recs,
                        serving_breakdowns=breakdowns,
                        start_date=start_date.isoformat(),
                        duration_days=int(duration_days),
                        medical_conditions=medical_conditions,
                    )
                    st.session_state["last_meal_plan"] = plan
                    toast_success("Meal plan generated.")
                except ApiError as exc:
                    show_api_error(exc, "Meal plan generation failed")

        plan = st.session_state.get("last_meal_plan")
        if plan:
            st.divider()
            st.markdown(f"### Plan `{plan['meal_plan_id']}` — {plan['status']}")
            st.caption(f"Starts {plan['start_date']}, {plan['duration_days']} day(s)")

            items_by_day: dict[int, dict[str, list[dict]]] = {}
            for item in plan["items"]:
                items_by_day.setdefault(item["day_number"], {}).setdefault(item["meal_time"], []).append(item)

            for day_num in sorted(items_by_day.keys()):
                with st.expander(f"Day {day_num}", expanded=(day_num == 1)):
                    for slot in MEAL_SLOTS_ORDER:
                        slot_items = items_by_day[day_num].get(slot, [])
                        if not slot_items:
                            continue
                        st.markdown(f"**{MEAL_SLOT_LABELS.get(slot, slot)}**")
                        for it in slot_items:
                            hm = it.get("household_measure")
                            measure_text = (
                                f"{fmt_num(hm['quantity'])} × {hm['description']}" if hm
                                else f"{fmt_num(it['quantity_grams'])} g"
                            )
                            st.markdown(f"- **{it['food_name']}** — {measure_text}")
                            if it.get("reasons"):
                                with st.container():
                                    for r in it["reasons"][:3]:
                                        st.caption(f"　↳ {r['message']}")

            if plan.get("excluded"):
                st.markdown("#### Excluded candidates")
                st.caption("Foods available from the recommendation engine that didn't make it into the plan.")
                for ex in plan["excluded"]:
                    st.markdown(f"- **{ex['food_name']}**: {ex['reason']}")

with tab_browse:
    st.markdown("#### Your meal plans")
    if st.button("Refresh my plans"):
        with st.spinner("Loading your meal plans..."):
            try:
                plans = meal_plan_service.list_meal_plans(current_user_id())
                st.session_state["_meal_plan_list"] = plans
            except ApiError as exc:
                show_api_error(exc, "Could not load meal plans")

    plans = st.session_state.get("_meal_plan_list")
    if plans:
        for p in plans:
            c1, c2, c3, c4 = st.columns([3, 2, 2, 1])
            c1.markdown(f"`{p['meal_plan_id']}`")
            c2.write(p["start_date"])
            c3.write(f"{p['duration_days']} days · {p['status']}")
            if c4.button("Open", key=f"open_{p['meal_plan_id']}"):
                with st.spinner("Loading plan..."):
                    try:
                        detail = meal_plan_service.get_meal_plan(p["meal_plan_id"])
                        st.session_state["_viewed_plan"] = detail
                    except ApiError as exc:
                        show_api_error(exc, "Could not load plan")
    else:
        empty_state("No plans loaded", "Click 'Refresh my plans' to load your saved meal plans.", "📅")

    viewed = st.session_state.get("_viewed_plan")
    if viewed:
        st.divider()
        st.markdown(f"### Stored plan `{viewed['meal_plan_id']}`")
        st.caption(
            "Note: stored plans only return food/day/slot/quantity — reasons, nutrient "
            "contribution, and household measures are only available from the generation "
            "response itself, per the backend."
        )
        items_by_day: dict[int, dict[str, list[dict]]] = {}
        for item in viewed["items"]:
            items_by_day.setdefault(item["day_number"], {}).setdefault(item["meal_time"], []).append(item)
        for day_num in sorted(items_by_day.keys()):
            with st.expander(f"Day {day_num}"):
                for slot in MEAL_SLOTS_ORDER:
                    slot_items = items_by_day[day_num].get(slot, [])
                    if not slot_items:
                        continue
                    st.markdown(f"**{MEAL_SLOT_LABELS.get(slot, slot)}**")
                    for it in slot_items:
                        st.markdown(f"- Food `{it['food_id']}` — {fmt_num(it['quantity_grams'])} g")
