import streamlit as st

from utils.session import is_admin, is_authenticated, is_token_expired, logout


def require_auth():
    if not is_authenticated():
        if is_token_expired():
            logout()
            st.warning("Your session has expired. Please log in again from the **Home** page.")
        else:
            st.warning("Please log in from the **Home** page to use this feature.")
        st.stop()


def require_admin_page():
    require_auth()
    if not is_admin():
        st.error("This page is restricted to administrator accounts.")
        st.stop()
