"""FixForward Streamlit Web Application: Civic Infrastructure Operations."""

from __future__ import annotations

import base64
import html
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

_SRC_DIR = Path(__file__).resolve().parents[2]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fixforward.ai.verifier import InvalidImageError
from fixforward.config import get_settings
from fixforward.models import (
    Department,
    GeoLocation,
    IssueCreateRequest,
    IssueMergeRequest,
    IssueReport,
    IssueStatus,
    IssueUpdateRequest,
    PublicAreaType,
    Severity,
    TrustVerdict,
    UserRole,
)
from fixforward.services.issue_service import InvalidSubmissionError, PermissionDeniedError
from fixforward.ui.api_client import FixForwardClient
from fixforward.ui.styles import (
    ICONS,
    inject_global_styles,
    render_badge,
    render_empty_state,
    render_kpi_card,
)

st.set_page_config(
    page_title="FixForward | Civic Infrastructure Operations",
    layout="wide",
    initial_sidebar_state="expanded",
)

_NAV_OPTIONS = ["Report Issue", "Operations Queue", "Analytics & Map"]


def _build_client() -> FixForwardClient:
    return FixForwardClient(get_settings())


def _panel_heading(title: str, top_margin: str = "0") -> None:
    st.markdown(
        f'<div class="ff-panel-heading" style="margin-top:{top_margin};">'
        f"{html.escape(title)}</div>",
        unsafe_allow_html=True,
    )


def _current_role() -> UserRole:
    raw = st.session_state.get("user_role", UserRole.CITIZEN.value)
    return UserRole.ADMIN if raw == UserRole.ADMIN.value else UserRole.CITIZEN


def _is_admin() -> bool:
    return _current_role() == UserRole.ADMIN


def _render_sidebar(client: FixForwardClient) -> str:
    with st.sidebar:
        st.markdown(
            f"""
            <div class="ff-sb-header">
                <div class="ff-sb-logo">{ICONS["brand"]}</div>
                <div>
                    <div class="ff-sb-brand">FixForward</div>
                    <div class="ff-sb-sub">Infrastructure Command</div>
                </div>
            </div>
            <div class="ff-sb-nav-label">Workspace</div>
            """,
            unsafe_allow_html=True,
        )

        selected_page = st.radio(
            "Navigation",
            _NAV_OPTIONS,
            label_visibility="collapsed",
        )

        is_admin = _is_admin()
        role_title = "Administrator" if is_admin else "Viewer (Read-Only)"
        role_dot = "ff-dot-green" if is_admin else "ff-dot-amber"
        st.markdown(
            f"""
            <div class="ff-sb-status" style="margin-top:1.1rem;margin-bottom:0.75rem;">
                <div>
                    <div style="font-size:0.68rem;text-transform:uppercase;
                                letter-spacing:0.08em;color:#94A3B8;font-weight:700;">
                        Access Role
                    </div>
                    <div style="font-size:0.84rem;font-weight:600;color:#F8FAFC;margin-top:2px;">
                        <span class="ff-dot {role_dot}"></span>{role_title}
                    </div>
                </div>
                <div style="color:#60A5FA;">{ICONS["shield"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if is_admin:
            if st.button("Sign Out (Admin)", use_container_width=True, key="admin_logout_btn"):
                st.session_state["user_role"] = UserRole.CITIZEN.value
                st.session_state["admin_passcode"] = ""
                st.rerun()
        else:
            with st.expander("Admin Sign-In"):
                with st.form("admin_login_form"):
                    passcode = st.text_input(
                        "Admin Passcode",
                        type="password",
                        placeholder="Enter passcode",
                    )
                    login_btn = st.form_submit_button("Sign In", use_container_width=True)
                if login_btn:
                    if client.verify_admin_passcode(passcode):
                        st.session_state["user_role"] = UserRole.ADMIN.value
                        st.session_state["admin_passcode"] = passcode.strip()
                        st.rerun()
                    else:
                        st.error("Invalid administrator passcode.")

        try:
            health = client.health()
            gemini_live = bool(health.get("gemini_live"))
        except Exception:
            gemini_live = False

        dot_cls = "ff-dot-green" if gemini_live else "ff-dot-amber"
        key_state = "Configured" if gemini_live else "Not Set"
        st.markdown(
            f"""
            <div class="ff-sb-status" style="margin-top:0.75rem;">
                <div>
                    <div style="font-size:0.68rem;text-transform:uppercase;
                                letter-spacing:0.08em;color:#94A3B8;font-weight:700;">
                        Gemini API Key
                    </div>
                    <div style="font-size:0.84rem;font-weight:600;color:#F8FAFC;margin-top:2px;">
                        <span class="ff-dot {dot_cls}"></span>{key_state}
                    </div>
                </div>
                <div style="color:#60A5FA;">{ICONS["cpu"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return selected_page


def _render_hero_banner(analytics: dict[str, object]) -> None:
    open_cnt = analytics.get("open_incidents", 0)
    crit_cnt = analytics.get("critical_p1_open", 0)
    flag_cnt = analytics.get("flagged_for_review", 0)
    res_cnt = analytics.get("resolved_incidents", 0)

    st.markdown(
        f"""
        <div class="ff-hero">
            <div>
                <div class="ff-hero-eyebrow">Public Infrastructure Triage Platform</div>
                <h1 class="ff-hero-title">FixForward Operations Center</h1>
                <p class="ff-hero-sub">
                    AI-powered visual hazard detection, duplicate clustering,
                    and priority-driven municipal maintenance dispatch.
                </p>
            </div>
            <div class="ff-hero-metrics">
                <div class="ff-hero-pill">
                    <div class="ff-hero-pill-lbl">Open</div>
                    <div class="ff-hero-pill-val">{open_cnt}</div>
                </div>
                <div class="ff-hero-pill">
                    <div class="ff-hero-pill-lbl">Critical P1</div>
                    <div class="ff-hero-pill-val">{crit_cnt}</div>
                </div>
                <div class="ff-hero-pill">
                    <div class="ff-hero-pill-lbl">Flagged</div>
                    <div class="ff-hero-pill-val">{flag_cnt}</div>
                </div>
                <div class="ff-hero-pill">
                    <div class="ff-hero-pill-lbl">Resolved</div>
                    <div class="ff-hero-pill-val">{res_cnt}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_incident_card(client: FixForwardClient, issue: IssueReport) -> None:
    analysis = issue.ai_analysis
    ver = issue.verification

    badges = (
        render_badge(analysis.severity.value, "severity")
        + render_badge(issue.status.value, "status")
        + render_badge(f"{ver.verdict.value} ({ver.trust_score}/100)", "trust")
    )

    score = issue.priority_score
    bar_color = "#DC2626" if score >= 80 else ("#EA580C" if score >= 60 else "#0F4C81")

    card_flex = (
        "display:flex;justify-content:space-between;align-items:flex-start;"
        "flex-wrap:wrap;gap:0.75rem;"
    )
    meta_style = "font-size:0.78rem;color:#64748B;font-weight:600;"
    title_style = "font-size:1.2rem;font-weight:700;color:#0F172A;margin:0.2rem 0 0.5rem 0;"
    lbl_style = (
        "font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;"
        "color:#64748B;font-weight:700;"
    )

    st.markdown(
        f"""
        <div class="ff-card">
            <div style="{card_flex}">
                <div>
                    <div class="ff-mono" style="{meta_style}">
                        {html.escape(issue.issue_id)} &middot;
                        {html.escape(issue.assigned_department.value)}
                    </div>
                    <div style="{title_style}">
                        {html.escape(analysis.title)}
                    </div>
                    <div>{badges}</div>
                </div>
                <div style="text-align:right;min-width:130px;">
                    <div style="{lbl_style}">Priority Score</div>
                    <div class="ff-mono" style="font-size:1.5rem;font-weight:700;color:{bar_color};">
                        {score}<span style="font-size:0.85rem;color:#64748B;">/100</span>
                    </div>
                    <div class="ff-progress-track">
                        <div class="ff-progress-fill"
                             style="width:{score}%;background:{bar_color};"></div>
                    </div>
                    <div style="font-size:0.75rem;color:#475569;font-weight:600;">
                        {html.escape(issue.priority_tier.value)}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if ver.flags:
        st.warning(
            "**Verification Notices:**\n" + "\n".join(f"- {flag}" for flag in ver.flags)
        )

    col_left, col_right = st.columns([1, 1.7], gap="large")
    with col_left:
        _panel_heading("Submitted Evidence")
        img_data = client.load_image_for_display(issue)
        if img_data is not None:
            st.image(img_data, use_container_width=True)
        else:
            st.caption("No photograph attached.")

        _panel_heading("Location & Provenance", top_margin="0.9rem")
        coord_str = (
            f"{issue.location.latitude:.5f}, {issue.location.longitude:.5f}"
            if issue.location.latitude is not None and issue.location.longitude is not None
            else "Pending"
        )
        gps_str = (
            f"Matched ({ver.exif_distance_meters:.0f}m)"
            if ver.gps_verified and ver.exif_distance_meters is not None
            else ("Present" if ver.exif_gps_present else "Not Present")
        )
        area_cls = issue.location.public_area_type.value.replace("_", " ").title()
        st.markdown(
            f"""
            <div class="ff-card" style="padding:0.9rem 1.05rem;font-size:0.83rem;line-height:1.75;">
                <div><strong>Category:</strong> {html.escape(analysis.issue_category.value)}</div>
                <div><strong>Address:</strong> {html.escape(issue.location.address)}</div>
                <div><strong>City / Zone:</strong> {html.escape(issue.location.city_zone)}</div>
                <div><strong>Area Class:</strong> {html.escape(area_cls)}</div>
                <div><strong>Coordinates:</strong>
                    <span class="ff-mono">{html.escape(coord_str)}</span></div>
                <div><strong>Location GPS:</strong> {html.escape(gps_str)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_right:
        _panel_heading("Gemini AI Engineering Assessment")
        st.markdown(
            f'<div class="ff-card" style="padding:1rem 1.15rem;">'
            f'<div style="font-size:0.9rem;color:#1E293B;line-height:1.6;">'
            f"{html.escape(analysis.summary)}</div>"
            f'<div style="font-size:0.75rem;color:#64748B;margin-top:0.5rem;">'
            f"Analyzed by Gemini AI &middot; Confidence: {analysis.confidence:.0%}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        r_col, a_col = st.columns(2, gap="medium")
        with r_col:
            risk_items = "".join(
                f"<li style='margin-bottom:0.35rem;'>{html.escape(r)}</li>"
                for r in analysis.potential_risks
            )
            st.markdown(
                f"""
                <div class="ff-card" style="border-left:3px solid #D97706;padding:0.95rem 1.1rem;">
                    <div style="font-size:0.76rem;font-weight:700;text-transform:uppercase;
                                letter-spacing:0.06em;color:#92400E;margin-bottom:0.45rem;">
                        Potential Public Risks
                    </div>
                    <ul style="margin:0;padding-left:1.1rem;font-size:0.84rem;color:#334155;">
                        {risk_items}
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with a_col:
            action_items = "".join(
                f"<li style='margin-bottom:0.35rem;'>{html.escape(a)}</li>"
                for a in analysis.recommended_actions
            )
            st.markdown(
                f"""
                <div class="ff-card" style="border-left:3px solid #0F4C81;padding:0.95rem 1.1rem;">
                    <div style="font-size:0.76rem;font-weight:700;text-transform:uppercase;
                                letter-spacing:0.06em;color:#0F4C81;margin-bottom:0.45rem;">
                        Recommended Actions
                    </div>
                    <ul style="margin:0;padding-left:1.1rem;font-size:0.84rem;color:#334155;">
                        {action_items}
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with st.expander("Priority Score Breakdown"):
            for item in issue.priority_rationale:
                st.markdown(f"- {item}")

    if issue.duplicate_of:
        st.info(f"Marked as **Duplicate** of canonical incident `{issue.duplicate_of}`.")
    elif issue.duplicate_count > 0:
        st.info(
            f"Corroborated by **{issue.duplicate_count}** linked report(s): "
            f"{', '.join(issue.related_report_ids)}"
        )

    if issue.potential_duplicates and not issue.duplicate_of:
        _panel_heading("Potential Duplicate Matches")
        for cand in issue.potential_duplicates:
            dist_txt = f" · {cand.distance_meters:.0f}m away" if cand.distance_meters is not None else ""
            c1, c2 = st.columns([4, 1.2])
            with c1:
                st.markdown(
                    f"**`{cand.issue_id}`** — {cand.title} "
                    f"({cand.similarity_score:.0%} match{dist_txt}) · _{cand.reason}_"
                )
            with c2:
                if _is_admin():
                    if st.button(
                        "Merge Duplicate",
                        key=f"merge_{issue.issue_id}_{cand.issue_id}",
                        type="secondary",
                        use_container_width=True,
                    ):
                        try:
                            client.merge_duplicate(
                                issue.issue_id,
                                IssueMergeRequest(
                                    canonical_issue_id=cand.issue_id,
                                    actor="admin",
                                    reason=f"Confirmed duplicate ({cand.similarity_score:.0%} match)",
                                ),
                                role=UserRole.ADMIN,
                                admin_passcode=st.session_state.get("admin_passcode", ""),
                            )
                            st.success(f"Merged {issue.issue_id} into {cand.issue_id}.")
                            st.rerun()
                        except PermissionDeniedError as exc:
                            st.error(str(exc))
                else:
                    st.caption("Admin required")


def _render_report_page(client: FixForwardClient) -> None:
    st.markdown(
        f"""
        <div class="ff-stepper">
            <div class="ff-step">
                <div class="ff-step-icon">{ICONS["camera"]}</div>
                <div>
                    <div class="ff-step-title">1. Original Photo</div>
                    <div class="ff-step-sub">Camera evidence required</div>
                </div>
            </div>
            <div class="ff-step">
                <div class="ff-step-icon">{ICONS["map_pin"]}</div>
                <div>
                    <div class="ff-step-title">2. Location Check</div>
                    <div class="ff-step-sub">Address &amp; GPS cross-check</div>
                </div>
            </div>
            <div class="ff-step">
                <div class="ff-step-icon">{ICONS["cpu"]}</div>
                <div>
                    <div class="ff-step-title">3. Gemini AI Triage</div>
                    <div class="ff-step-sub">Severity &amp; risk scoring</div>
                </div>
            </div>
            <div class="ff-step">
                <div class="ff-step-icon">{ICONS["check"]}</div>
                <div>
                    <div class="ff-step-title">4. Crew Dispatch</div>
                    <div class="ff-step-sub">Department routing</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_form, col_guide = st.columns([1.65, 1], gap="large")

    with col_form:
        with st.form("report_issue_form", clear_on_submit=False):
            _panel_heading("Evidence & Description")
            uploaded_file = st.file_uploader(
                "Upload Original Photograph *",
                type=["jpg", "jpeg", "png", "webp"],
                help="Original camera photo of the infrastructure hazard.",
            )
            if uploaded_file is not None:
                st.image(uploaded_file, caption="Uploaded Photo Preview", width=280)

            description = st.text_area(
                "Incident Description",
                placeholder="Describe the hazard, size, traffic obstruction, or safety risk...",
                height=100,
            )

            _panel_heading("Location & Contact Details", top_margin="0.6rem")
            c_addr, c_city = st.columns(2)
            with c_addr:
                address = st.text_input(
                    "Street Address / Landmark *",
                    value="",
                    placeholder="e.g., 221B MG Road",
                )
            with c_city:
                city_zone = st.text_input(
                    "City / Municipality *",
                    value="",
                    placeholder="e.g., Bengaluru",
                )

            c_area, c_lat, c_lon = st.columns([1.2, 1, 1])
            with c_area:
                area_options = [a.value for a in PublicAreaType]
                area_type_val = st.selectbox(
                    "Public Area Type",
                    area_options,
                    index=area_options.index(PublicAreaType.RESIDENTIAL.value),
                    format_func=lambda v: v.replace("_", " ").title(),
                )
            with c_lat:
                lat_text = st.text_input(
                    "Latitude (optional)",
                    value="",
                    placeholder="Auto-geocoded",
                )
            with c_lon:
                lon_text = st.text_input(
                    "Longitude (optional)",
                    value="",
                    placeholder="Auto-geocoded",
                )

            r1, r2 = st.columns(2)
            with r1:
                reporter_name = st.text_input("Reporter Name (optional)", value="")
            with r2:
                reporter_contact = st.text_input("Contact Email / Phone (optional)", value="")

            auto_merge = st.checkbox(
                "Automatically link to existing duplicate (>= 80% match)",
                value=False,
            )

            submitted = st.form_submit_button(
                "Verify & Submit Incident Report",
                type="primary",
                use_container_width=True,
            )

    with col_guide:
        st.markdown(
            f"""
            <div class="ff-card">
                <div class="ff-panel-heading">Supported Categories &amp; Routing</div>
                <div class="ff-cat-row">
                    <div><strong>Exposed Electrical Wires</strong><br>
                        <span style="color:#64748B;font-size:0.77rem;">
                            Electrical &amp; Street Lighting
                        </span>
                    </div>
                    {render_badge("Critical", "severity")}
                </div>
                <div class="ff-cat-row">
                    <div><strong>Potholes &amp; Damaged Roads</strong><br>
                        <span style="color:#64748B;font-size:0.77rem;">Roads &amp; Highways</span>
                    </div>
                    {render_badge("High", "severity")}
                </div>
                <div class="ff-cat-row">
                    <div><strong>Broken Streetlights</strong><br>
                        <span style="color:#64748B;font-size:0.77rem;">
                            Electrical &amp; Street Lighting
                        </span>
                    </div>
                    {render_badge("High", "severity")}
                </div>
                <div class="ff-cat-row">
                    <div><strong>Water Main &amp; Drainage</strong><br>
                        <span style="color:#64748B;font-size:0.77rem;">Water &amp; Drainage</span>
                    </div>
                    {render_badge("High", "severity")}
                </div>
                <div class="ff-cat-row">
                    <div><strong>Overflowing Garbage Bins</strong><br>
                        <span style="color:#64748B;font-size:0.77rem;">Sanitation &amp; Waste</span>
                    </div>
                    {render_badge("Medium", "severity")}
                </div>
            </div>
            <div class="ff-card" style="background:#F8FAFC;">
                <div class="ff-panel-heading">Submission Verification Rules</div>
                <ul style="margin:0;padding-left:1.1rem;font-size:0.82rem;
                           color:#475569;line-height:1.65;">
                    <li>Upload an original on-site photo (web/stock downloads are rejected).</li>
                    <li>Provide a valid street address and real city or municipality.</li>
                    <li>Reports matching an active nearby incident are flagged as duplicates.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if submitted:
        if uploaded_file is None:
            st.error("A photograph of the infrastructure issue is required.")
            return
        if not address.strip() or not city_zone.strip():
            st.error("Both Street Address / Landmark and City / Municipality are required.")
            return

        latitude: float | None = None
        longitude: float | None = None
        try:
            if lat_text.strip():
                latitude = float(lat_text.strip())
            if lon_text.strip():
                longitude = float(lon_text.strip())
        except ValueError:
            st.error("Latitude and Longitude must be valid decimal numbers.")
            return

        raw_bytes = uploaded_file.getvalue()
        req = IssueCreateRequest(
            reporter_name=reporter_name.strip() or "Anonymous Citizen",
            reporter_contact=reporter_contact.strip(),
            description=description.strip(),
            location=GeoLocation(
                address=address.strip(),
                city_zone=city_zone.strip(),
                latitude=latitude,
                longitude=longitude,
                public_area_type=PublicAreaType(area_type_val),
            ),
            image_base64=base64.b64encode(raw_bytes).decode("utf-8"),
            image_filename=uploaded_file.name,
            image_content_type=uploaded_file.type or "image/jpeg",
            auto_merge_duplicates=auto_merge,
        )

        try:
            with st.spinner("Running image verification, geocoding, and Gemini AI triage..."):
                created = client.create_issue(req)
        except (InvalidSubmissionError, InvalidImageError, ValueError) as exc:
            st.error(f"Submission Rejected: {exc}")
            return

        st.session_state["last_created_issue_id"] = created.issue_id
        if created.status == IssueStatus.FLAGGED:
            st.warning(
                f"Report {created.issue_id} flagged for manual review "
                "(priority capped until verified)."
            )
        else:
            st.success(
                f"Report {created.issue_id} verified and assigned to "
                f"{created.assigned_department.value}."
            )

    last_id = st.session_state.get("last_created_issue_id")
    if last_id:
        latest = client.get_issue(last_id)
        if latest:
            st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
            _render_incident_card(client, latest)


def _render_operations_page(client: FixForwardClient, analytics: dict[str, object]) -> None:
    cols = st.columns(5, gap="medium")
    with cols[0]:
        render_kpi_card(
            "Open Incidents",
            analytics["open_incidents"],  # type: ignore[arg-type]
            accent="#0F4C81",
            icon_key="layers",
            subtext=f"Avg priority {analytics['average_open_priority']}/100",
        )
    with cols[1]:
        render_kpi_card(
            "Critical P1",
            analytics["critical_p1_open"],  # type: ignore[arg-type]
            accent="#DC2626",
            icon_key="alert",
            subtext="Immediate response SLA",
        )
    with cols[2]:
        render_kpi_card(
            "Flagged Review",
            analytics.get("flagged_for_review", 0),  # type: ignore[arg-type]
            accent="#D97706",
            icon_key="shield",
            subtext="Awaiting verification",
        )
    with cols[3]:
        render_kpi_card(
            "Duplicates Merged",
            analytics["duplicates_merged"],  # type: ignore[arg-type]
            accent="#4F46E5",
            icon_key="activity",
            subtext="Consolidated reports",
        )
    with cols[4]:
        render_kpi_card(
            "Resolved",
            analytics["resolved_incidents"],  # type: ignore[arg-type]
            accent="#059669",
            icon_key="check",
            subtext="Completed repairs",
        )

    st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)

    f1, f2, f3, f4 = st.columns(4)
    with f1:
        status_filter = st.selectbox("Status", ["All"] + [s.value for s in IssueStatus])
    with f2:
        dept_filter = st.selectbox("Department", ["All"] + [d.value for d in Department])
    with f3:
        sev_filter = st.selectbox("Severity", ["All"] + [s.value for s in Severity])
    with f4:
        search_q = st.text_input("Search", value="", placeholder="ID, address, keyword...")

    issues = client.list_issues(
        status=None if status_filter == "All" else status_filter,
        department=None if dept_filter == "All" else dept_filter,
        severity=None if sev_filter == "All" else sev_filter,
        search=search_q or None,
    )

    if not issues:
        render_empty_state(
            "No Incidents in Operations Queue",
            "Verified citizen reports will appear here automatically sorted by priority score.",
            icon_key="layers",
        )
        return

    rows = [
        {
            "ID": i.issue_id,
            "Priority": i.priority_score,
            "Tier": i.priority_tier.value,
            "Severity": i.ai_analysis.severity.value,
            "Category": i.ai_analysis.issue_category.value,
            "Headline": i.ai_analysis.title,
            "Department": i.assigned_department.value,
            "Status": i.status.value,
            "Trust": f"{i.verification.trust_score}/100 ({i.verification.verdict.value})",
            "City / Zone": i.location.city_zone,
            "Address": i.location.address,
        }
        for i in issues
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)
    selected_id = st.selectbox(
        "Inspect & Manage Incident",
        [i.issue_id for i in issues],
        format_func=lambda iid: next(
            (
                f"{x.issue_id}  |  P={x.priority_score}  |  "
                f"{x.status.value}  |  {x.ai_analysis.title}"
                for x in issues
                if x.issue_id == iid
            ),
            iid,
        ),
    )
    selected = client.get_issue(selected_id)
    if selected is None:
        return

    _render_incident_card(client, selected)

    needs_admin_verify = (
        selected.status == IssueStatus.FLAGGED
        or selected.verification.verdict == TrustVerdict.NEEDS_REVIEW
    )
    if not _is_admin():
        st.markdown(
            """
            <div class="ff-card" style="background:#F8FAFC;border-left:3px solid #64748B;">
                <div style="font-size:0.86rem;font-weight:600;color:#0F172A;">
                    Read-Only Access (Viewer Mode)
                </div>
                <div style="font-size:0.82rem;color:#475569;margin-top:2px;">
                    Only Administrators can update incident status, assign crews, or merge
                    duplicates. Sign in via <strong>Admin Sign-In</strong> in the sidebar.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        admin_code = st.session_state.get("admin_passcode", "")
        if needs_admin_verify:
            q1, q2 = st.columns(2)
            with q1:
                if st.button(
                    "Verify & Release to Active Triage",
                    key=f"verify_release_{selected.issue_id}",
                    type="primary",
                    use_container_width=True,
                ):
                    client.update_issue(
                        selected.issue_id,
                        IssueUpdateRequest(
                            status=IssueStatus.TRIAGED,
                            resolution_notes="Admin verified evidence and location authenticity.",
                            actor="admin",
                        ),
                        role=UserRole.ADMIN,
                        admin_passcode=admin_code,
                    )
                    st.success(f"Verified {selected.issue_id} and restored full AI priority.")
                    st.rerun()
            with q2:
                if st.button(
                    "Reject as Spoof / Invalid",
                    key=f"reject_spoof_{selected.issue_id}",
                    type="secondary",
                    use_container_width=True,
                ):
                    client.update_issue(
                        selected.issue_id,
                        IssueUpdateRequest(
                            status=IssueStatus.REJECTED,
                            priority_override=0,
                            resolution_notes="Rejected by admin during verification review.",
                            actor="admin",
                        ),
                        role=UserRole.ADMIN,
                        admin_passcode=admin_code,
                    )
                    st.warning(f"Rejected {selected.issue_id}.")
                    st.rerun()

        _panel_heading("Dispatch & Status Management", top_margin="0.85rem")
        with st.form(f"admin_update_{selected.issue_id}"):
            u1, u2, u3, u4 = st.columns(4)
            status_vals = [s.value for s in IssueStatus]
            dept_vals = [d.value for d in Department]
            with u1:
                new_status = st.selectbox(
                    "Status",
                    status_vals,
                    index=status_vals.index(selected.status.value),
                )
            with u2:
                new_dept = st.selectbox(
                    "Department",
                    dept_vals,
                    index=dept_vals.index(selected.assigned_department.value),
                )
            with u3:
                new_assignee = st.text_input("Assigned Crew / Lead", value=selected.assigned_to)
            with u4:
                new_priority = st.number_input(
                    "Priority Override (0-100)",
                    min_value=0,
                    max_value=100,
                    value=int(selected.priority_score),
                )

            notes = st.text_area(
                "Resolution / Field Dispatch Notes",
                value=selected.resolution_notes,
                height=80,
            )
            save_btn = st.form_submit_button("Save Incident Update", type="primary")

        if save_btn:
            client.update_issue(
                selected.issue_id,
                IssueUpdateRequest(
                    status=IssueStatus(new_status),
                    assigned_department=Department(new_dept),
                    assigned_to=new_assignee.strip(),
                    priority_override=int(new_priority),
                    resolution_notes=notes.strip(),
                    actor="admin",
                ),
                role=UserRole.ADMIN,
                admin_passcode=admin_code,
            )
            st.success(f"Updated {selected.issue_id}.")
            st.rerun()

    with st.expander("Incident Audit Timeline"):
        for event in reversed(selected.history):
            st.markdown(
                f"""
                <div class="ff-timeline-item">
                    <div style="font-weight:600;color:#0F172A;">
                        {html.escape(event.action)}
                        <span style="font-weight:500;color:#64748B;">
                            &middot; {html.escape(event.actor)}
                        </span>
                    </div>
                    <div style="color:#475569;margin-top:2px;">{html.escape(event.details)}</div>
                    <div class="ff-mono" style="font-size:0.72rem;color:#94A3B8;margin-top:2px;">
                        {html.escape(event.timestamp)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _bar_chart(data: dict[str, int], label_col: str, color: str = "#0F4C81") -> alt.Chart:
    df = pd.DataFrame(list(data.items()), columns=[label_col, "Count"])
    return (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=5, color=color, height=22)
        .encode(
            x=alt.X(
                "Count:Q",
                title="Incidents",
                axis=alt.Axis(tickMinStep=1, gridColor="#E2E8F0"),
            ),
            y=alt.Y(
                f"{label_col}:N",
                sort="-x",
                title=None,
                axis=alt.Axis(labelLimit=220),
            ),
            tooltip=[label_col, "Count"],
        )
        .properties(height=max(160, len(df) * 40))
        .configure_view(strokeWidth=0)
    )


def _donut_chart(data: dict[str, int], label_col: str) -> alt.Chart:
    df = pd.DataFrame(list(data.items()), columns=[label_col, "Count"])
    palette = ["#DC2626", "#EA580C", "#D97706", "#0F4C81", "#0D9488", "#475569"]
    return (
        alt.Chart(df)
        .mark_arc(innerRadius=52, outerRadius=88)
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                f"{label_col}:N",
                scale=alt.Scale(range=palette),
                legend=alt.Legend(orient="right", title=None),
            ),
            tooltip=[label_col, "Count"],
        )
        .properties(height=210)
        .configure_view(strokeWidth=0)
    )


def _render_analytics_page(client: FixForwardClient, analytics: dict[str, object]) -> None:
    issues = client.list_issues(limit=500)
    if not issues:
        render_empty_state(
            "No Analytics Data Available",
            "Charts and spatial hotspot maps populate automatically from real verified reports.",
            icon_key="activity",
        )
        return

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown('<div class="ff-card">', unsafe_allow_html=True)
        _panel_heading("Open Incidents by Department")
        by_dept = analytics.get("by_department", {})
        if by_dept:
            st.altair_chart(
                _bar_chart(by_dept, "Department", "#0F4C81"),  # type: ignore[arg-type]
                use_container_width=True,
            )
        else:
            st.caption("No open incidents.")
        st.markdown("</div>", unsafe_allow_html=True)

    with c2:
        st.markdown('<div class="ff-card">', unsafe_allow_html=True)
        _panel_heading("Open Incidents by Severity")
        by_sev = analytics.get("by_severity", {})
        if by_sev:
            st.altair_chart(
                _donut_chart(by_sev, "Severity"),  # type: ignore[arg-type]
                use_container_width=True,
            )
        else:
            st.caption("No open incidents.")
        st.markdown("</div>", unsafe_allow_html=True)

    c3, c4 = st.columns(2, gap="large")
    with c3:
        st.markdown('<div class="ff-card">', unsafe_allow_html=True)
        _panel_heading("Reports by Category")
        by_cat = analytics.get("by_category", {})
        st.altair_chart(
            _bar_chart(by_cat, "Category", "#0D9488"),  # type: ignore[arg-type]
            use_container_width=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

    with c4:
        st.markdown('<div class="ff-card">', unsafe_allow_html=True)
        _panel_heading("Reports by Status")
        by_status = analytics.get("by_status", {})
        st.altair_chart(
            _donut_chart(by_status, "Status"),  # type: ignore[arg-type]
            use_container_width=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

    geo_rows = [
        {
            "lat": i.location.latitude,
            "lon": i.location.longitude,
            "title": i.ai_analysis.title,
        }
        for i in issues
        if i.location.latitude is not None
        and i.location.longitude is not None
        and i.status != IssueStatus.REJECTED
    ]
    if geo_rows:
        _panel_heading("Verified Spatial Hotspots")
        st.map(pd.DataFrame(geo_rows))


def main() -> None:
    inject_global_styles()
    client = _build_client()
    selected_page = _render_sidebar(client)
    analytics = client.get_analytics()
    _render_hero_banner(analytics)

    if selected_page == "Report Issue":
        _render_report_page(client)
    elif selected_page == "Operations Queue":
        _render_operations_page(client, analytics)
    else:
        _render_analytics_page(client, analytics)


if __name__ == "__main__":
    main()
