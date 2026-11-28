from datetime import date

import pandas as pd
import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from services import blood_report_service
from utils.session import (
    remember_biomarkers_from_classifications,
    remember_biomarkers_from_entries,
)
from utils.ui import empty_state, fmt_num, show_api_error, status_badge, toast_success

require_auth()

st.markdown('<div class="nutri-header"><h1>🩸 Blood Reports</h1></div>', unsafe_allow_html=True)
st.caption(
    "Submit named biomarker readings (not a raw lab file — document/OCR parsing isn't "
    "supported by the backend). Results feed directly into Recommendations."
)


def _render_result(result: dict):
    st.markdown(f"**Blood report ID:** `{result['blood_report_id']}`  |  **Report date:** {result['report_date']}")

    st.markdown("#### Entry resolution")
    entries_df = pd.DataFrame(result["entries"])
    if not entries_df.empty:
        display_df = entries_df[["raw_biomarker_name", "raw_value", "raw_unit", "status", "error_message"]].copy()
        display_df.columns = ["Biomarker (as entered)", "Value", "Unit", "Status", "Note"]
        st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.markdown("#### Classifications")
    if result["classifications"]:
        for c in result["classifications"]:
            cols = st.columns([3, 2, 2, 2])
            cols[0].markdown(f"**{c['biomarker_name']}**")
            cols[1].markdown(f"{fmt_num(c['reported_value'])} {c['unit']}")
            cols[2].markdown(
                f"Range: {fmt_num(c['low_threshold'])}–{fmt_num(c['high_threshold'])} {c['unit']}"
            )
            cols[3].markdown(status_badge(c["status"]), unsafe_allow_html=True)
    else:
        empty_state("No classifications", "No entries resolved cleanly against the biomarker catalog.", "🧪")

    st.markdown("#### Nutrient signals")
    if result["nutrient_signals"]:
        sig_df = pd.DataFrame(result["nutrient_signals"])
        sig_df = sig_df[["nutrient_name", "signal", "strength", "contributing_biomarkers"]]
        sig_df.columns = ["Nutrient", "Signal", "Strength (0–1)", "Contributing biomarkers"]
        sig_df["Contributing biomarkers"] = sig_df["Contributing biomarkers"].apply(lambda x: ", ".join(x))
        st.dataframe(sig_df, use_container_width=True, hide_index=True)
        st.info("These nutrient signals will automatically pre-fill the **Recommendations** page.")
    else:
        empty_state(
            "No nutrient signals",
            "No abnormal biomarkers were found to map onto nutrient deficiency/excess signals.",
            "✅",
        )


tab_submit, tab_history, tab_lookup = st.tabs(["Submit new report", "My reports", "Look up by ID"])

with tab_submit:
    if "bio_entries" not in st.session_state:
        st.session_state["bio_entries"] = pd.DataFrame(
            [{"raw_biomarker_name": "", "value": 0.0, "unit": ""}]
        )

    st.markdown("##### Demographics & report info")
    d1, d2, d3, d4 = st.columns(4)
    gender = d1.selectbox("Gender", ["male", "female"], index=["male", "female"].index(
        st.session_state["demographics"].get("gender", "female")
    ))
    age_years = d2.number_input("Age (years)", min_value=0, max_value=130,
                                 value=st.session_state["demographics"].get("age_years", 30))
    report_date = d3.date_input("Report date", value=date.today())
    source_label = d4.text_input("Source label (optional)", placeholder="e.g. Quest Diagnostics")
    notes = st.text_area("Notes (optional)", placeholder="Any context for this report")

    st.markdown("##### Biomarker entries")
    st.caption("Add one row per lab value. Unit is optional but recommended — mismatched units are flagged, not guessed.")
    edited = st.data_editor(
        st.session_state["bio_entries"],
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "raw_biomarker_name": st.column_config.TextColumn("Biomarker name", required=True),
            "value": st.column_config.NumberColumn("Value", required=True),
            "unit": st.column_config.TextColumn("Unit (optional)"),
        },
        key="bio_entries_editor",
    )

    if st.button("Submit blood report", type="primary"):
        rows = edited.dropna(subset=["raw_biomarker_name"])
        rows = rows[rows["raw_biomarker_name"].str.strip() != ""]
        if rows.empty:
            st.error("Add at least one biomarker entry.")
        else:
            entries = []
            for _, row in rows.iterrows():
                entry = {"raw_biomarker_name": str(row["raw_biomarker_name"]).strip(), "value": float(row["value"])}
                unit = str(row.get("unit") or "").strip()
                if unit:
                    entry["unit"] = unit
                entries.append(entry)

            with st.spinner("Submitting and interpreting your blood report..."):
                try:
                    result = blood_report_service.submit_blood_report(
                        gender=gender,
                        age_years=int(age_years),
                        report_date=report_date.isoformat(),
                        entries=entries,
                        source_label=source_label or None,
                        notes=notes or None,
                    )
                    st.session_state["last_blood_report"] = result
                    st.session_state["demographics"] = {"gender": gender, "age_years": int(age_years)}
                    remember_biomarkers_from_entries(result["entries"])
                    remember_biomarkers_from_classifications(result["classifications"])
                    toast_success("Blood report processed.")
                except ApiError as exc:
                    show_api_error(exc, "Could not submit blood report")

    if st.session_state.get("last_blood_report"):
        st.divider()
        st.markdown("### Latest result")
        _render_result(st.session_state["last_blood_report"])

with tab_history:
    # Loaded from the database on every visit, so saved reports are always
    # here after a refresh, restart or fresh login.
    try:
        history = blood_report_service.list_blood_reports()
    except ApiError as exc:
        show_api_error(exc, "Could not load your reports")
        history = []

    if not history:
        empty_state("No saved reports yet", "Submit a report in the first tab and it will appear here.", "🩸")
    else:
        st.caption(f"{len(history)} saved report(s), newest first.")
        for r in history:
            c1, c2, c3, c4 = st.columns([2.5, 2, 3, 1.5])
            saved = (r.get("created_at") or "")[:16].replace("T", " ")
            c1.markdown(f"**{r['report_date']}**" + (f"  \n<small>saved {saved} UTC</small>" if saved else ""), unsafe_allow_html=True)
            c2.markdown(r["source_label"] or "—")
            c3.markdown(f"{r['resolved_count']} of {r['entry_count']} biomarkers read")
            if c4.button("Open", key=f"open_{r['blood_report_id']}", use_container_width=True):
                st.session_state["history_open"] = r

    chosen = st.session_state.get("history_open")
    if chosen:
        st.divider()
        gender_arg, age_arg = None, None
        if chosen["gender"] is None or chosen["age_years"] is None:
            st.info("This report was saved before gender and age were stored with reports — confirm them to classify it.")
            g1, g2 = st.columns(2)
            gender_arg = g1.selectbox("Gender", ["male", "female"], key="history_gender")
            age_arg = int(g2.number_input("Age (years)", min_value=0, max_value=130, value=30, key="history_age"))
        try:
            opened = blood_report_service.get_blood_report(chosen["blood_report_id"], gender_arg, age_arg)
            st.session_state["last_blood_report"] = opened
            remember_biomarkers_from_entries(opened["entries"])
            remember_biomarkers_from_classifications(opened["classifications"])
            _render_result(opened)
        except ApiError as exc:
            show_api_error(exc, "Could not open report")

with tab_lookup:
    st.caption("Open one of your own reports by its ID. Reports saved before gender/age were stored need them below.")
    l1, l2, l3 = st.columns(3)
    report_id = l1.text_input("Blood report ID (UUID)")
    lookup_gender = l2.selectbox("Gender", ["male", "female"], key="lookup_gender")
    lookup_age = l3.number_input("Age (years)", min_value=0, max_value=130, value=30, key="lookup_age")

    if st.button("Look up report"):
        if not report_id.strip():
            st.error("Enter a blood report ID.")
        else:
            with st.spinner("Fetching report..."):
                try:
                    result = blood_report_service.get_blood_report(
                        report_id.strip(), lookup_gender, int(lookup_age)
                    )  # explicit values win over the stored ones
                    st.session_state["last_blood_report"] = result
                    remember_biomarkers_from_entries(result["entries"])
                    remember_biomarkers_from_classifications(result["classifications"])
                    st.divider()
                    _render_result(result)
                except ApiError as exc:
                    show_api_error(exc, "Could not fetch report")
