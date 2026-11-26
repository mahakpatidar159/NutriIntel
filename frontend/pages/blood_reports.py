from datetime import date

import pandas as pd
import streamlit as st

from api.client import ApiError
from components.auth_guard import require_auth
from services import blood_report_service
from utils.session import (
    current_user_id,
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


tab_submit, tab_lookup = st.tabs(["Submit new report", "Look up existing report"])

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
                        user_id=current_user_id(),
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

with tab_lookup:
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
                    )
                    st.session_state["last_blood_report"] = result
                    remember_biomarkers_from_entries(result["entries"])
                    remember_biomarkers_from_classifications(result["classifications"])
                    st.divider()
                    _render_result(result)
                except ApiError as exc:
                    show_api_error(exc, "Could not fetch report")
