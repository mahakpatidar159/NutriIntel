"""Injects the app-wide CSS theme. Call once per page render."""
import streamlit as st

from config import COLORS


def inject_theme():
    dark = st.session_state.get("dark_mode", False)

    if dark:
        bg = COLORS["bg_dark"]
        surface = COLORS["surface_dark"]
        text = COLORS["text_light"]
        border = COLORS["border_dark"]
        muted = "#8CA0B3"
        card_shadow = "0 1px 3px rgba(0,0,0,0.4)"
    else:
        bg = COLORS["bg_light"]
        surface = COLORS["white"]
        text = COLORS["text_dark"]
        border = COLORS["border_light"]
        muted = COLORS["muted"]
        card_shadow = "0 1px 3px rgba(11,37,69,0.06)"

    teal = COLORS["teal"]
    navy = COLORS["navy"]

    st.markdown(
        f"""
        <style>
        :root {{
            --brand-teal: {teal};
            --brand-navy: {navy};
            --text-muted: {muted};
        }}
        .stApp {{
            background-color: {bg};
            color: {text};
        }}
        section[data-testid="stSidebar"] {{
            background-color: {navy};
        }}
        section[data-testid="stSidebar"] * {{
            color: {COLORS["text_light"]} !important;
        }}
        section[data-testid="stSidebar"] .stButton button {{
            background-color: {teal};
            color: white !important;
            border: none;
        }}
        h1, h2, h3, h4 {{
            color: {navy if not dark else COLORS["text_light"]};
            font-weight: 700;
        }}
        div[data-testid="stMetric"] {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 14px 16px;
            box-shadow: {card_shadow};
        }}
        .stButton>button {{
            background-color: {teal};
            color: white;
            border: none;
            border-radius: 8px;
            font-weight: 600;
            padding: 0.5rem 1.1rem;
        }}
        .stButton>button:hover {{
            background-color: {COLORS["teal_dark"]};
            color: white;
        }}
        /* Form submit buttons use a different testid than .stButton and
           were falling back to Streamlit's default (dark) button skin,
           making label text nearly invisible against it. */
        div[data-testid="stFormSubmitButton"] button {{
            background-color: {teal};
            color: white !important;
            border: none;
            border-radius: 8px;
            font-weight: 600;
        }}
        div[data-testid="stFormSubmitButton"] button:hover {{
            background-color: {COLORS["teal_dark"]};
            color: white !important;
        }}
        /* Native BaseWeb widgets (text/number/date inputs, textareas,
           selects) wrap the actual <input> in one or more nested divs,
           and it's one of THOSE wrapper divs — not the input itself —
           that paints the background via Streamlit's own default skin.
           Targeting only the innermost <input> left the wrapper dark
           in light mode. Using a wildcard on every descendant inside
           each widget's container, scoped by data-testid, reliably
           repaints the whole thing regardless of which exact div
           BaseWeb uses internally. */
        div[data-testid="stTextInput"] *,
        div[data-testid="stNumberInput"] *,
        div[data-testid="stTextArea"] *,
        div[data-testid="stDateInput"] *,
        div[data-testid="stSelectbox"] *,
        div[data-testid="stMultiSelect"] * {{
            background-color: {surface} !important;
            color: {text} !important;
            border-color: {border} !important;
        }}
        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input,
        div[data-testid="stTextArea"] textarea,
        div[data-testid="stDateInput"] input {{
            background-color: {surface} !important;
            color: {text} !important;
            border: 1px solid {border} !important;
        }}
        /* The select dropdown menu renders in a portal appended to
           <body>, outside stSelectbox's own container, so it needs
           its own top-level selectors rather than being scoped under
           stSelectbox above. */
        div[data-baseweb="popover"] *,
        ul[data-baseweb="menu"] *,
        li[data-baseweb="menu-item"] {{
            background-color: {surface} !important;
            color: {text} !important;
        }}
        div[data-testid="stTextInput"] label,
        div[data-testid="stNumberInput"] label,
        div[data-testid="stTextArea"] label,
        div[data-testid="stSelectbox"] label,
        div[data-testid="stDateInput"] label,
        div[data-testid="stCheckbox"] label,
        div[data-testid="stRadio"] label {{
            color: {text} !important;
        }}
        ::placeholder {{
            color: {muted} !important;
            opacity: 1;
        }}
        /* Tabs (e.g. Log in / Create account): both tabs now use the
           same normal text color at all times — the teal underline
           bar below is what indicates which one is selected, so the
           text itself doesn't need to (and trying to dim the
           unselected one was causing readability problems).
           Confirmed via browser DevTools that this Streamlit version
           renders each tab as div[data-testid="stTab"] wrapping
           div[data-testid="stMarkdownContainer"] > p — not
           button[data-baseweb="tab"], which doesn't exist in this
           version's DOM at all and so never matched anything. */
        div[data-testid="stTabs"] {{
            background-color: {bg};
        }}
        div[data-testid="stTab"],
        div[data-testid="stTab"] * {{
            color: {text} !important;
            background-color: transparent !important;
        }}
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
            background-color: {teal} !important;
        }}
        div[data-testid="stTabs"] [data-baseweb="tab-border"] {{
            background-color: {border} !important;
        }}
        /* Only recolor the checkbox/radio/toggle LABEL text. Forcing
           background-color on every descendant (as the earlier version
           did) also wiped out the toggle switch's own track/thumb,
           which needs its own colored background to render as a
           visible switch at all — that's what made the sidebar dark
           mode toggle disappear. */
        div[data-testid="stCheckbox"] label p,
        div[data-testid="stRadio"] label p {{
            color: {text} !important;
        }}
        details[data-testid="stExpander"] {{
            background-color: {surface} !important;
            border: 1px solid {border} !important;
            border-radius: 10px;
        }}
        details[data-testid="stExpander"] summary {{
            color: {text} !important;
        }}
        .nutri-card {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 14px;
            padding: 18px 20px;
            margin-bottom: 14px;
            box-shadow: {card_shadow};
        }}
        .nutri-pill {{
            display:inline-block;background:{COLORS["teal_light"] if not dark else "#0F2E2B"};
            color:{teal};padding:2px 10px;border-radius:999px;font-size:0.75rem;font-weight:600;
            margin-right:6px;
        }}
        .nutri-header {{
            padding: 1.1rem 0 0.6rem 0;
            border-bottom: 2px solid {teal};
            margin-bottom: 1rem;
        }}
        hr {{ border-color: {border}; }}
        </style>
        """,
        unsafe_allow_html=True,
    )