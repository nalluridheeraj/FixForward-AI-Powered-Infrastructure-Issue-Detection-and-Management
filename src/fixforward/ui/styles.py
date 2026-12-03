"""Modern SaaS design system, SVG icons, typography, and visual components for FixForward."""

from __future__ import annotations

import html

import streamlit as st

_SEVERITY_STYLES: dict[str, tuple[str, str, str]] = {
    "Critical": ("#FEF2F2", "#991B1B", "#FECACA"),
    "High": ("#FFF7ED", "#9A3412", "#FED7AA"),
    "Medium": ("#FEFCE8", "#854D0E", "#FDE047"),
    "Low": ("#EFF6FF", "#1E40AF", "#BFDBFE"),
}

_STATUS_STYLES: dict[str, tuple[str, str, str]] = {
    "Reported": ("#F1F5F9", "#334155", "#CBD5E1"),
    "Triaged": ("#EFF6FF", "#1E40AF", "#BFDBFE"),
    "Flagged": ("#FFFBEB", "#92400E", "#FDE68A"),
    "Assigned": ("#F0FDFA", "#115E59", "#99F6E4"),
    "In Progress": ("#EEF2FF", "#3730A3", "#C7D2FE"),
    "Resolved": ("#ECFDF5", "#065F46", "#A7F3D0"),
    "Duplicate": ("#F8FAFC", "#475569", "#CBD5E1"),
    "Rejected": ("#FEF2F2", "#991B1B", "#FECACA"),
}

_TRUST_STYLES: dict[str, tuple[str, str, str]] = {
    "Verified": ("#ECFDF5", "#065F46", "#A7F3D0"),
    "Needs Review": ("#FFFBEB", "#92400E", "#FDE68A"),
    "Rejected": ("#FEF2F2", "#991B1B", "#FECACA"),
}

ICONS: dict[str, str] = {
    "brand": (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
        '<path d="m9 12 2 2 4-4"/></svg>'
    ),
    "camera": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9'
        'a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/></svg>'
    ),
    "map_pin": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/>'
        '<circle cx="12" cy="10" r="3"/></svg>'
    ),
    "cpu": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/>'
        '<path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/>'
        '<path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/></svg>'
    ),
    "alert": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/>'
        '<path d="M12 9v4"/><path d="M12 17h.01"/></svg>'
    ),
    "check": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/></svg>'
    ),
    "layers": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        '<polyline points="2 12 12 17 22 12"/></svg>'
    ),
    "activity": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>'
    ),
    "shield": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>'
    ),
}


def inject_global_styles() -> None:
    """Inject Google Fonts and executive civic-operations CSS."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

        :root {
            --ff-bg: #F1F5F9;
            --ff-surface: #FFFFFF;
            --ff-border: #E2E8F0;
            --ff-border-strong: #CBD5E1;
            --ff-text: #0F172A;
            --ff-text-muted: #475569;
            --ff-text-subtle: #64748B;
            --ff-primary: #0F4C81;
            --ff-primary-hover: #0B3A63;
            --ff-sidebar: #0B1120;
        }

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            color: var(--ff-text);
        }

        h1, h2, h3, .ff-display {
            font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        }

        code, pre, .ff-mono {
            font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace !important;
        }

        .stApp {
            background-color: var(--ff-bg);
        }

        #MainMenu, footer {visibility: hidden;}
        [data-testid="stAppDeployButton"],
        .stAppDeployButton,
        .stDeployButton {
            display: none !important;
        }
        header[data-testid="stHeader"] {
            background: rgba(241, 245, 249, 0.85);
            backdrop-filter: blur(8px);
            border-bottom: 1px solid var(--ff-border);
        }

        .block-container {
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1320px;
        }

        /* Sidebar */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0B1120 0%, #0F172A 100%);
            border-right: 1px solid #1E293B;
        }
        section[data-testid="stSidebar"] * {
            color: #E2E8F0;
        }
        .ff-sb-header {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.25rem 0 1rem 0;
            border-bottom: 1px solid #1E293B;
            margin-bottom: 1.1rem;
        }
        .ff-sb-logo {
            width: 36px;
            height: 36px;
            border-radius: 9px;
            background: linear-gradient(135deg, #0F4C81 0%, #2563EB 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            color: #FFFFFF;
            box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
            flex-shrink: 0;
        }
        .ff-sb-brand {
            font-family: 'Plus Jakarta Sans', sans-serif;
            font-size: 1.18rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #FFFFFF;
            line-height: 1.15;
        }
        .ff-sb-sub {
            font-size: 0.72rem;
            color: #94A3B8;
        }
        .ff-sb-nav-label {
            font-size: 0.68rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.09em;
            color: #64748B !important;
            margin-bottom: 0.45rem;
        }

        /* Radio as sleek sidebar navigation */
        section[data-testid="stSidebar"] div[role="radiogroup"] {
            gap: 0.35rem;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label {
            background: transparent;
            border: 1px solid transparent;
            border-radius: 8px;
            padding: 0.55rem 0.75rem !important;
            margin: 0 !important;
            transition: all 0.15s ease;
            cursor: pointer;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
            background: rgba(255, 255, 255, 0.06);
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label[data-checked="true"],
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
            background: rgba(37, 99, 235, 0.18) !important;
            border: 1px solid rgba(59, 130, 246, 0.4) !important;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label p {
            font-size: 0.88rem !important;
            font-weight: 600 !important;
            color: #F1F5F9 !important;
        }

        .ff-sb-status {
            background: rgba(30, 41, 59, 0.75);
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 0.75rem 0.9rem;
            margin-top: 1.5rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .ff-dot {
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            margin-right: 7px;
            vertical-align: middle;
        }
        .ff-dot-green {
            background: #10B981;
            box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.2);
        }
        .ff-dot-amber {
            background: #F59E0B;
            box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.2);
        }

        /* Hero command banner */
        .ff-hero {
            background: linear-gradient(120deg, #0B192C 0%, #0F3460 55%, #164E87 100%);
            border-radius: 12px;
            padding: 1.5rem 1.75rem;
            margin-bottom: 1.35rem;
            color: #FFFFFF;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 1.25rem;
            box-shadow: 0 6px 20px -4px rgba(15, 23, 42, 0.18);
        }
        .ff-hero-eyebrow {
            font-size: 0.7rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: #93C5FD;
            margin-bottom: 0.3rem;
        }
        .ff-hero-title {
            font-family: 'Plus Jakarta Sans', sans-serif;
            font-size: 1.6rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            color: #FFFFFF;
            margin: 0;
            line-height: 1.2;
        }
        .ff-hero-sub {
            font-size: 0.88rem;
            color: #CBD5E1;
            margin: 0.35rem 0 0 0;
            max-width: 620px;
        }
        .ff-hero-metrics {
            display: flex;
            gap: 0.75rem;
            flex-wrap: wrap;
        }
        .ff-hero-pill {
            background: rgba(255, 255, 255, 0.1);
            border: 1px solid rgba(255, 255, 255, 0.16);
            backdrop-filter: blur(6px);
            border-radius: 9px;
            padding: 0.55rem 0.9rem;
            min-width: 92px;
        }
        .ff-hero-pill-lbl {
            font-size: 0.66rem;
            text-transform: uppercase;
            letter-spacing: 0.07em;
            color: #BFDBFE;
            font-weight: 600;
        }
        .ff-hero-pill-val {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.2rem;
            font-weight: 700;
            color: #FFFFFF;
            margin-top: 0.1rem;
        }

        /* Stepper bar */
        .ff-stepper {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 0.75rem;
            margin-bottom: 1.25rem;
        }
        .ff-step {
            background: var(--ff-surface);
            border: 1px solid var(--ff-border);
            border-radius: 9px;
            padding: 0.75rem 0.9rem;
            display: flex;
            align-items: center;
            gap: 0.65rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }
        .ff-step-icon {
            width: 30px;
            height: 30px;
            border-radius: 7px;
            background: #EFF6FF;
            color: #0F4C81;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .ff-step-title {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--ff-text);
            line-height: 1.2;
        }
        .ff-step-sub {
            font-size: 0.72rem;
            color: var(--ff-text-subtle);
        }

        /* Forms & inputs */
        div[data-testid="stForm"] {
            background: var(--ff-surface);
            border: 1px solid var(--ff-border);
            border-radius: 12px;
            padding: 1.5rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }
        label[data-testid="stWidgetLabel"] p {
            font-size: 0.8rem !important;
            font-weight: 600 !important;
            color: #334155 !important;
        }
        input, textarea, div[data-baseweb="select"] > div {
            border-radius: 7px !important;
            border-color: var(--ff-border-strong) !important;
            font-size: 0.88rem !important;
        }
        input:focus, textarea:focus {
            border-color: var(--ff-primary) !important;
            box-shadow: 0 0 0 3px rgba(15, 76, 129, 0.12) !important;
        }
        section[data-testid="stFileUploaderDropzone"] {
            background: #F8FAFC !important;
            border: 1.5px dashed #94A3B8 !important;
            border-radius: 10px !important;
            padding: 1.15rem !important;
        }

        /* Buttons */
        .stButton > button,
        div[data-testid="stFormSubmitButton"] > button {
            border-radius: 7px !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            padding: 0.55rem 1.2rem !important;
            min-height: 42px !important;
            transition: all 0.15s ease !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06) !important;
        }
        .stButton > button[kind="primary"],
        div[data-testid="stFormSubmitButton"] > button[kind="primary"] {
            background: linear-gradient(180deg, #135895 0%, #0F4C81 100%) !important;
            border: 1px solid #0B3A63 !important;
            color: #FFFFFF !important;
        }
        .stButton > button[kind="primary"]:hover,
        div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
            background: linear-gradient(180deg, #0F4C81 0%, #0A3459 100%) !important;
            transform: translateY(-1px);
            box-shadow: 0 4px 10px rgba(15, 76, 129, 0.22) !important;
        }
        .stButton > button[kind="secondary"] {
            background-color: #FFFFFF !important;
            border: 1px solid var(--ff-border-strong) !important;
            color: var(--ff-text) !important;
        }
        .stButton > button[kind="secondary"]:hover {
            background-color: #F8FAFC !important;
            border-color: #64748B !important;
        }

        /* Cards & KPI */
        .ff-card {
            background: var(--ff-surface);
            border: 1px solid var(--ff-border);
            border-radius: 12px;
            padding: 1.25rem 1.4rem;
            margin-bottom: 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }
        .ff-kpi-card {
            background: var(--ff-surface);
            border: 1px solid var(--ff-border);
            border-top: 3px solid var(--ff-kpi-accent, #0F4C81);
            border-radius: 10px;
            padding: 0.95rem 1.05rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }
        .ff-kpi-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.4rem;
        }
        .ff-kpi-label {
            font-size: 0.7rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: var(--ff-text-subtle);
        }
        .ff-kpi-value {
            font-family: 'Plus Jakarta Sans', sans-serif;
            font-size: 1.65rem;
            font-weight: 700;
            color: var(--ff-text);
            font-variant-numeric: tabular-nums;
            line-height: 1.1;
        }
        .ff-kpi-sub {
            font-size: 0.74rem;
            color: var(--ff-text-subtle);
            margin-top: 0.3rem;
        }

        .ff-panel-heading {
            font-size: 0.73rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--ff-text-subtle);
            margin-bottom: 0.65rem;
            padding-bottom: 0.4rem;
            border-bottom: 1px solid var(--ff-border);
        }

        .ff-cat-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 0.58rem 0;
            border-bottom: 1px solid #F1F5F9;
            font-size: 0.84rem;
        }
        .ff-cat-row:last-child {
            border-bottom: none;
        }

        .ff-badge {
            display: inline-flex;
            align-items: center;
            padding: 2px 10px;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            line-height: 1.5;
            margin-right: 6px;
        }

        .ff-progress-track {
            width: 110px;
            height: 6px;
            background: #E2E8F0;
            border-radius: 9999px;
            overflow: hidden;
            margin: 0.35rem 0 0.25rem auto;
        }
        .ff-progress-fill {
            height: 100%;
            border-radius: 9999px;
        }

        .ff-empty {
            background: var(--ff-surface);
            border: 1px dashed var(--ff-border-strong);
            border-radius: 12px;
            padding: 2.5rem 1.5rem;
            text-align: center;
            margin: 0.75rem 0;
        }
        .ff-empty-icon {
            width: 44px;
            height: 44px;
            border-radius: 10px;
            background: #EFF6FF;
            color: #0F4C81;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            margin-bottom: 0.75rem;
        }
        .ff-empty-title {
            font-size: 1rem;
            font-weight: 700;
            color: var(--ff-text);
            margin-bottom: 0.3rem;
        }
        .ff-empty-body {
            font-size: 0.85rem;
            color: var(--ff-text-subtle);
            max-width: 480px;
            margin: 0 auto;
        }

        .ff-timeline-item {
            border-left: 2px solid #CBD5E1;
            padding: 0.25rem 0 0.75rem 0.9rem;
            margin-left: 0.4rem;
            position: relative;
            font-size: 0.84rem;
        }
        .ff-timeline-item::before {
            content: "";
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #0F4C81;
            position: absolute;
            left: -5px;
            top: 6px;
        }

        div[data-testid="stDataFrame"] {
            background: var(--ff-surface);
            border: 1px solid var(--ff-border);
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_badge(label: str, kind: str = "status") -> str:
    """Return HTML pill badge styled consistently by severity, status, or trust verdict."""
    palette = {
        "severity": _SEVERITY_STYLES,
        "status": _STATUS_STYLES,
        "trust": _TRUST_STYLES,
    }.get(kind, _STATUS_STYLES)
    bg, fg, border = palette.get(label, ("#F1F5F9", "#334155", "#CBD5E1"))
    safe_label = html.escape(label)
    return (
        f'<span class="ff-badge" style="background:{bg};color:{fg};'
        f'border:1px solid {border};">{safe_label}</span>'
    )


def render_kpi_card(
    label: str,
    value: str | int | float,
    accent: str = "#0F4C81",
    icon_key: str = "activity",
    subtext: str = "",
) -> None:
    """Render an executive KPI card with top accent stripe and SVG icon."""
    icon_svg = ICONS.get(icon_key, "")
    sub_html = f'<div class="ff-kpi-sub">{html.escape(subtext)}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="ff-kpi-card" style="--ff-kpi-accent:{accent};">
            <div class="ff-kpi-top">
                <div class="ff-kpi-label">{html.escape(label)}</div>
                <div style="color:{accent};">{icon_svg}</div>
            </div>
            <div class="ff-kpi-value">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, body: str, icon_key: str = "layers") -> None:
    """Render a clean empty-state panel."""
    icon_svg = ICONS.get(icon_key, "")
    st.markdown(
        f"""
        <div class="ff-empty">
            <div class="ff-empty-icon">{icon_svg}</div>
            <div class="ff-empty-title">{html.escape(title)}</div>
            <div class="ff-empty-body">{html.escape(body)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
