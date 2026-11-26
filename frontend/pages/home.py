import streamlit as st

from api.client import ApiError
from services import auth_service
from utils.session import is_authenticated, set_token
from utils.ui import show_api_error, toast_success

st.markdown('<div class="nutri-header"><h1>NutriIntel</h1></div>', unsafe_allow_html=True)
st.caption("Explainable, data-driven nutrition recommendations from your blood biomarkers.")

if is_authenticated():
    user = st.session_state["current_user"]
    st.success(f"Welcome back, **{user.get('display_name') or user.get('email')}**.")

    st.markdown("### Your workflow")
    steps = [
        ("🩸", "1. Blood Reports", "Submit lab values"),
        ("🎯", "2. Recommendations", "Get ranked foods"),
        ("🍽️", "3. Serving Sizes", "Real-world portions"),
        ("📅", "4. Meal Planner", "Schedule meals"),
        ("📈", "5. Progress", "Track trends"),
    ]
    # One responsive grid instead of 5 narrow columns: with the larger font,
    # "Recommendations" no longer fits a 1/5-width column and broke mid-word,
    # and cards had uneven heights. Grid cells stretch to equal height and
    # wrap onto new rows on narrow screens. Inline styles on purpose —
    # Streamlit's HTML sanitiser keeps those reliably.
    cards = "".join(
        f'<div class="nutri-card" style="text-align:center;margin:0;padding:16px 12px;">'
        f'<div style="font-size:2rem;">{icon}</div>'
        f'<div style="font-weight:700;font-size:1.15rem;margin-top:4px;">{title}</div>'
        f'<div style="font-size:1rem;color:var(--text-muted);margin-top:2px;">{desc}</div>'
        f'</div>'
        for icon, title, desc in steps
    )
    st.markdown(
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;">{cards}</div>',
        unsafe_allow_html=True,
    )

    st.divider()
    st.markdown("### Quick status")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Last blood report", "Loaded" if st.session_state.get("last_blood_report") else "None yet")
    c2.metric("Candidate foods selected", len(st.session_state.get("candidate_food_ids", [])))
    c3.metric("Recommendations ready", "Yes" if st.session_state.get("last_recommendations") else "No")
    c4.metric("Meal plan generated", "Yes" if st.session_state.get("last_meal_plan") else "No")

    st.info(
        "Use the pages in the sidebar to move through the pipeline. Each stage "
        "automatically picks up the output of the previous one — you never need "
        "to copy or paste data between pages."
    )
else:
    tab_login, tab_register = st.tabs(["Log in", "Create account"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Log in", use_container_width=True)
        if submitted:
            if not email or not password:
                st.error("Please enter both email and password.")
            else:
                with st.spinner("Logging in..."):
                    try:
                        token = auth_service.login(email, password)
                        set_token(token)
                        user = auth_service.get_me()
                        st.session_state["current_user"] = user
                        toast_success(f"Welcome, {user.get('display_name') or user.get('email')}!")
                        st.rerun()
                    except ApiError as exc:
                        show_api_error(exc, "Login failed")

    with tab_register:
        with st.form("register_form"):
            r_email = st.text_input("Email", key="reg_email")
            r_name = st.text_input("Display name (optional)", key="reg_name")
            r_password = st.text_input("Password (min 8 characters)", type="password", key="reg_password")
            r_password2 = st.text_input("Confirm password", type="password", key="reg_password2")
            r_submitted = st.form_submit_button("Create account", use_container_width=True)
        if r_submitted:
            if not r_email or not r_password:
                st.error("Email and password are required.")
            elif len(r_password) < 8:
                st.error("Password must be at least 8 characters.")
            elif r_password != r_password2:
                st.error("Passwords do not match.")
            else:
                with st.spinner("Creating your account..."):
                    try:
                        auth_service.register(r_email, r_password, r_name or None)
                        toast_success("Account created! Please log in.")
                        st.info("Account created — switch to the **Log in** tab to sign in.")
                    except ApiError as exc:
                        show_api_error(exc, "Registration failed")

    st.divider()
    st.caption(
        "This platform interprets blood biomarkers against reference ranges and "
        "recommends foods — it never diagnoses disease. Consult a healthcare "
        "professional for medical decisions."
    )
