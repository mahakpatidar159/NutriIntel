import streamlit as st

from config import APP_NAME, APP_TAGLINE
from utils.session import logout


def render_sidebar():
    with st.sidebar:
        st.markdown(f"### 🩺 {APP_NAME}")
        st.caption(APP_TAGLINE)
        st.divider()

        user = st.session_state.get("current_user")
        if user:
            st.markdown(f"**{user.get('display_name') or user.get('email')}**")
            st.caption(user.get("email"))
            if user.get("is_admin"):
                st.markdown('<span class="nutri-pill">ADMIN</span>', unsafe_allow_html=True)
            st.divider()

        st.caption("🎨 Light / dark theme: top-right ⋮ menu → Settings → Theme")

        if user:
            if st.button("Log out", use_container_width=True):
                logout()
                st.rerun()

        st.divider()
        st.caption("Backend-driven workflow:")
        st.caption("Blood Reports → Recommendations → Serving Sizes → Meal Planner → Progress")