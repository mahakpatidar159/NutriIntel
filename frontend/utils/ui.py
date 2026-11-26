"""Small formatting + toast/error helpers reused across pages."""
import streamlit as st

from api.client import ApiError
from config import STATUS_COLORS, TREND_COLORS


def _badge(color: str, label: str) -> str:
    """Solid-filled pill. Text is white or near-black depending on the fill's
    brightness, so it is readable on any background in light OR dark theme
    (the old translucent-fill + coloured-text badge vanished in dark mode,
    e.g. dark red 'Severely Low' on a dark page)."""
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    brightness = (r * 299 + g * 587 + b * 114) / 1000
    text = "#111111" if brightness > 150 else "#FFFFFF"
    return (
        f'<span style="background:{color};color:{text};padding:3px 12px;border-radius:999px;'
        f'font-size:0.95rem;font-weight:700;white-space:nowrap;">{label}</span>'
    )


def status_badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#5A6A7D")
    return _badge(color, status.replace("_", " ").title())


def trend_badge(direction: str) -> str:
    color = TREND_COLORS.get(direction, "#5A6A7D")
    icon = {"improving": "↑", "worsening": "↓", "stable": "→", "insufficient_data": "…"}.get(direction, "")
    return _badge(color, f"{icon} {direction.replace('_', ' ').title()}")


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
            <div style="font-size:1.25rem;font-weight:600;margin-bottom:0.25rem;">{title}</div>
            <div style="font-size:1.05rem;">{hint}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def toast_success(message: str):
    st.toast(message, icon="✅")


def toast_info(message: str):
    st.toast(message, icon="ℹ️")
