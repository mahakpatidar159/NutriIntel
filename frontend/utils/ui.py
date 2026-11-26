"""Small formatting + toast/error helpers reused across pages."""
import streamlit as st

from api.client import ApiError
from config import STATUS_COLORS, TREND_COLORS


def status_badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#6B7A8D")
    label = status.replace("_", " ").title()
    return (
        f'<span style="background:{color}22;color:{color};border:1px solid {color};'
        f'padding:2px 10px;border-radius:999px;font-size:0.78rem;font-weight:600;">{label}</span>'
    )


def trend_badge(direction: str) -> str:
    color = TREND_COLORS.get(direction, "#6B7A8D")
    icon = {"improving": "↑", "worsening": "↓", "stable": "→", "insufficient_data": "…"}.get(direction, "")
    label = direction.replace("_", " ").title()
    return (
        f'<span style="background:{color}22;color:{color};border:1px solid {color};'
        f'padding:2px 10px;border-radius:999px;font-size:0.78rem;font-weight:600;">{icon} {label}</span>'
    )


def fmt_num(value, decimals=2) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return str(value)


def show_api_error(exc: ApiError, context: str = ""):
    prefix = f"{context}: " if context else ""
    if exc.status_code == 401:
        st.error(f"{prefix}Your session has expired or is invalid. Please log in again.")
    elif exc.status_code == 403:
        st.error(f"{prefix}You don't have permission to do that.")
    elif exc.status_code == 404:
        st.warning(f"{prefix}{exc.message}")
    elif exc.status_code == 422:
        st.error(f"{prefix}{exc.message}")
    elif exc.status_code == 409:
        st.warning(f"{prefix}{exc.message}")
    else:
        st.error(f"{prefix}{exc.message}")


def empty_state(title: str, hint: str, icon: str = "📭"):
    st.markdown(
        f"""
        <div style="text-align:center;padding:3rem 1rem;color:var(--text-muted, #6B7A8D);">
            <div style="font-size:2.5rem;margin-bottom:0.5rem;">{icon}</div>
            <div style="font-size:1.05rem;font-weight:600;margin-bottom:0.25rem;">{title}</div>
            <div style="font-size:0.9rem;">{hint}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def toast_success(message: str):
    st.toast(message, icon="✅")


def toast_info(message: str):
    st.toast(message, icon="ℹ️")
