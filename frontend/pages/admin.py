import streamlit as st

from api.client import ApiError
from components.auth_guard import require_admin_page
from services import admin_service
from utils.ui import show_api_error, toast_success

require_admin_page()

st.markdown('<div class="nutri-header"><h1>🛠️ Admin — Data Ingestion</h1></div>', unsafe_allow_html=True)
st.caption(
    "Operator-only endpoints to trigger dataset imports. `file_path` is a server-side path "
    "the backend reads directly — this is not a file upload from your browser."
)
st.warning(
    "These endpoints run in the background and return `{\"status\": \"accepted\"}` immediately "
    "— they do not report success/failure of the import itself back to this UI."
)

tab_food, tab_knowledge = st.tabs(["Food composition datasets", "Scientific knowledge base datasets"])

with tab_food:
    st.markdown("#### Supported datasets")
    if st.button("List supported datasets", key="list_food_datasets"):
        with st.spinner("Loading dataset registry..."):
            try:
                data = admin_service.list_food_composition_datasets()
                st.session_state["_admin_food_datasets"] = data.get("datasets", [])
            except ApiError as exc:
                show_api_error(exc, "Could not load dataset list")

    dataset_options = st.session_state.get("_admin_food_datasets", [])
    if dataset_options:
        st.write(", ".join(f"`{d}`" for d in dataset_options))

    with st.form("food_import_form"):
        dataset_name = st.selectbox("Dataset name", options=dataset_options) if dataset_options else st.text_input("Dataset name")
        file_path = st.text_input("Server-side file path", placeholder="sample_data/real_datasets/...")
        submitted = st.form_submit_button("Trigger import", type="primary")
    if submitted:
        if not dataset_name or not file_path:
            st.error("Provide both a dataset name and a file path.")
        else:
            with st.spinner("Triggering import..."):
                try:
                    result = admin_service.trigger_food_composition_import(dataset_name, file_path)
                    toast_success(f"Import accepted for '{dataset_name}'.")
                    st.json(result)
                except ApiError as exc:
                    show_api_error(exc, "Import trigger failed")

with tab_knowledge:
    st.markdown("#### Knowledge base import")
    with st.form("knowledge_import_form"):
        label = st.selectbox("Dataset", options=list(admin_service.KNOWLEDGE_INGESTION_ENDPOINTS.keys()))
        kfile_path = st.text_input("Server-side file path", placeholder="sample_data/...")
        version_label = st.text_input("Version label (optional)", value="unspecified")
        ksubmitted = st.form_submit_button("Trigger import", type="primary")
    if ksubmitted:
        if not kfile_path:
            st.error("Provide a file path.")
        else:
            endpoint = admin_service.KNOWLEDGE_INGESTION_ENDPOINTS[label]
            with st.spinner("Triggering import..."):
                try:
                    result = admin_service.trigger_knowledge_import(endpoint, kfile_path, version_label)
                    toast_success(f"Import accepted for '{label}'.")
                    st.json(result)
                except ApiError as exc:
                    show_api_error(exc, "Import trigger failed")

    st.divider()
    if st.button("List knowledge-ingestion datasets"):
        with st.spinner("Loading..."):
            try:
                st.json(admin_service.list_knowledge_ingestion_datasets())
            except ApiError as exc:
                show_api_error(exc, "Could not load list")
