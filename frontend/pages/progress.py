from datetime import date

import plotly.graph_objects as go
import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from config import STATUS_COLORS
from services import biomarker_service, progress_service
from utils.ui import empty_state, fmt_num, show_api_error, toast_success, trend_badge

require_auth()

st.markdown('<div class="nutri-header"><h1>📈 Progress Tracking</h1></div>', unsafe_allow_html=True)
st.caption("Record biomarker values over time and watch trends — classification is always computed fresh, never stored.")



def _biomarker_options() -> dict:
    """Catalog from the backend (always available) merged with anything learned this session."""
    try:
        catalog = {b["id"]: f"{b['name']} ({b['unit']})" for b in biomarker_service.list_biomarkers()}
    except ApiError:
        catalog = {}
    return {**st.session_state.get("known_biomarkers", {}), **catalog}


tab_record, tab_trends = st.tabs(["Record a value", "View trends"])

with tab_record:
    known = _biomarker_options()
    if not known:
        st.warning("The biomarker list could not be loaded — you can still enter a biomarker ID manually below.")

    use_manual = st.checkbox("Enter biomarker ID manually", value=not bool(known))

    with st.form("record_progress_form"):
        if use_manual or not known:
            biomarker_id = st.text_input("Biomarker ID (UUID)")
        else:
            biomarker_id = st.selectbox(
                "Biomarker", options=list(known.keys()), format_func=lambda bid: known.get(bid, bid)
            )
        value = st.number_input("Value", value=0.0)
        recorded_at = st.date_input("Recorded on", value=date.today())
        submitted = st.form_submit_button("Record value", type="primary")

    if submitted:
        if not biomarker_id or not biomarker_id.strip():
            st.error("Provide a biomarker ID.")
        else:
            with st.spinner("Recording value..."):
                try:
                    progress_service.record_progress_value(
                        biomarker_id=biomarker_id.strip(),
                        value=float(value),
                        recorded_at=recorded_at.isoformat(),
                    )
                    toast_success("Progress value recorded.")
                except ApiError as exc:
                    show_api_error(exc, "Could not record value")

with tab_trends:
    demographics = st.session_state["demographics"]
    d1, d2, d3 = st.columns(3)
    gender = d1.selectbox("Gender", ["male", "female"], index=["male", "female"].index(demographics.get("gender", "female")))
    age_years = d2.number_input("Age (years)", min_value=0, max_value=130, value=demographics.get("age_years", 30))
    known = _biomarker_options()
    biomarker_filter = d3.selectbox(
        "Narrow to biomarker (optional)",
        options=[None] + list(known.keys()),
        format_func=lambda bid: "All biomarkers" if bid is None else known.get(bid, bid),
    )

    if st.button("Load trends", type="primary"):
        with st.spinner("Loading progress trends..."):
            try:
                trends = progress_service.get_progress_trends(
                    gender=gender,
                    age_years=int(age_years),
                    biomarker_id=biomarker_filter,
                )
                st.session_state["_progress_trends"] = trends
            except ApiError as exc:
                show_api_error(exc, "Could not load trends")

    trends = st.session_state.get("_progress_trends")
    if trends:
        for t in trends:
            st.markdown('<div class="nutri-card">', unsafe_allow_html=True)
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"#### {t['biomarker_name']} ({t['unit']})")
            c2.markdown(trend_badge(t["trend_direction"]), unsafe_allow_html=True)

            points = t["points"]
            if points:
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=[p["recorded_at"] for p in points],
                        y=[p["value"] for p in points],
                        mode="lines+markers",
                        line=dict(color="#0F9B8E", width=2),
                        marker=dict(
                            size=10,
                            color=[STATUS_COLORS.get(p["status"], "#6B7A8D") for p in points],
                            line=dict(width=1, color="white"),
                        ),
                        name=t["biomarker_name"],
                    )
                )
                fig.update_layout(
                    height=280,
                    margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis_title=None,
                    yaxis_title=t["unit"],
                )
                st.plotly_chart(fig, use_container_width=True)

                with st.expander("Raw points"):
                    for p in points:
                        st.markdown(
                            f"- {p['recorded_at']}: **{fmt_num(p['value'])} {t['unit']}** — "
                            f"{p['status'].replace('_', ' ').title()}"
                        )
            else:
                empty_state("No points", "No recorded values for this biomarker yet.", "📈")
            st.markdown('</div>', unsafe_allow_html=True)
    elif trends == []:
        empty_state("No trend data", "No progress records found for this user.", "📈")
