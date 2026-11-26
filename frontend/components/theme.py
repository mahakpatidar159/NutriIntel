"""Injects app-wide CSS. Call once per page render.

COLOURS are NOT set here any more. They live in `.streamlit/config.toml`
as a native light theme and a native dark theme, so every Streamlit
widget (buttons, tables, inputs, dialogs, the top bar, alerts) is drawn
by Streamlit itself with matching foreground/background colours. The
previous version repainted widgets by hand from a sidebar toggle; that
fought Streamlit's own theme (which follows the browser/OS setting) and
produced white-on-white / dark-on-dark text whenever the two disagreed.

This file now only does what the native theme can't: larger type, a few
card/pill classes, and a muted-text colour. Everything below derives its
colour from the *current* text colour or neutral translucent greys, so it
stays readable in both light and dark.
"""
import streamlit as st

from config import COLORS


def inject_theme():
    teal = COLORS["teal_dark"]
    st.markdown(
        f"""
        <style>
        :root {{
            /* 68% of whatever the text colour currently is -> readable in light and dark */
            --text-muted: color-mix(in srgb, currentColor 78%, transparent);
            --card-bg: rgba(127, 127, 127, 0.10);
            --card-border: rgba(127, 127, 127, 0.38);
        }}

        /* ---------- Larger, more readable type ---------- */
        .stApp {{ line-height: 1.6; }}
        .stApp p, .stApp li, .stApp td, .stApp th {{ font-size: 1.05rem; }}
        /* heading text lives in a child span/div: let it inherit the heading size */
        h1 *, h2 *, h3 *, h4 * {{ font-size: inherit !important; }}
        h1 {{ font-size: 2.7rem !important; font-weight: 800 !important; }}
        h2 {{ font-size: 2.1rem !important; font-weight: 700 !important; }}
        h3 {{ font-size: 1.6rem !important; font-weight: 700 !important; }}
        h4 {{ font-size: 1.3rem !important; font-weight: 700 !important; }}

        /* captions / helper text were the smallest and faintest text in the app */
        div[data-testid="stCaptionContainer"],
        div[data-testid="stCaptionContainer"] * {{ font-size: 1rem !important; line-height: 1.5; opacity: 1 !important; }}
        div[data-testid="stCaptionContainer"] {{ color: var(--text-muted) !important; }}

        /* widget labels */
        div[data-testid="stWidgetLabel"] p {{ font-size: 1.05rem !important; font-weight: 600; }}

        /* inputs, selects, text areas */
        input, textarea, div[data-baseweb="select"] * {{ font-size: 1.05rem !important; }}

        /* buttons: bigger target and text; colours come from the native theme */
        .stButton > button, div[data-testid="stFormSubmitButton"] > button {{
            font-size: 1.05rem !important; font-weight: 600; padding: 0.55rem 1.3rem; min-height: 2.8rem;
            border: 2px solid #0F9B8E !important;
        }}

        /* tabs, expanders, sidebar navigation */
        div[data-testid="stTab"] p {{ font-size: 1.1rem !important; font-weight: 600; }}
        details summary p, details summary span {{ font-size: 1.05rem !important; font-weight: 600; }}
        section[data-testid="stSidebar"] a span, section[data-testid="stSidebar"] a p {{ font-size: 1.05rem !important; }}

        /* metrics */
        div[data-testid="stMetricValue"] {{ font-size: 2.2rem !important; }}
        div[data-testid="stMetricLabel"] p {{ font-size: 1rem !important; }}

        /* ---------- Reusable components (theme-neutral colours) ---------- */
        .nutri-card {{
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 14px;
            padding: 18px 20px;
            margin-bottom: 14px;
        }}
        .nutri-pill {{
            display: inline-block; background: {teal}; color: #FFFFFF;
            padding: 3px 12px; border-radius: 999px; font-size: 0.85rem !important;
            font-weight: 700; letter-spacing: 0.04em; margin-right: 6px;
        }}
        .nutri-header {{
            padding: 1.1rem 0 0.6rem 0; border-bottom: 2px solid {teal}; margin-bottom: 1rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
