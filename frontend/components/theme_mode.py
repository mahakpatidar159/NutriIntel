"""In-app light/dark toggle.

Streamlit has no public per-user theme switch, so the toggle rewrites the
`theme.*` config options and reruns; the next script run sends the new
colours to the browser, and every native widget (tables, buttons, inputs,
top bar) is redrawn by Streamlit itself in the matching colours — which is
why this does not bring back the old white-on-white problems that hand-made
CSS overrides caused.

LIMITATION (single-user/demo use only): config options are process-wide, so
on a shared server one person's toggle can change the theme another session
receives on its next rerun. Replace with a client-side theme when the real
multi-user frontend is built (see HANDOFF.md section 6b).
"""
import streamlit as st

PALETTES = {
    "light": {
        "base": "light",
        "primaryColor": "#0B7C71",
        "backgroundColor": "#F7FAFA",
        "secondaryBackgroundColor": "#E6F2F1",
        "textColor": "#0B2545",
        "borderColor": "#B8CBCA",
    },
    "dark": {
        "base": "dark",
        "primaryColor": "#2EC4B6",
        "backgroundColor": "#0E1621",
        "secondaryBackgroundColor": "#16202C",
        "textColor": "#E7EEF5",
        "borderColor": "#34495E",
    },
}


def _apply(mode: str) -> None:
    for key, value in PALETTES[mode].items():
        st._config.set_option(f"theme.{key}", value)


def init_theme() -> None:
    """Call once per run, before any page content. Default = the browser/OS
    theme on first visit (falls back to dark), then whatever the user chose."""
    if "theme_mode" not in st.session_state:
        try:
            detected = st.context.theme.type
        except Exception:
            detected = None
        st.session_state["theme_mode"] = detected if detected in PALETTES else "dark"
    _apply(st.session_state["theme_mode"])


def theme_toggle() -> None:
    """Sidebar switch. A change applies the new palette and reruns."""
    is_dark = st.session_state.get("theme_mode") == "dark"
    wants_dark = st.toggle("🌙 Dark mode", value=is_dark, key="dark_mode_toggle")
    if wants_dark != is_dark:
        st.session_state["theme_mode"] = "dark" if wants_dark else "light"
        _apply(st.session_state["theme_mode"])
        st.rerun()
