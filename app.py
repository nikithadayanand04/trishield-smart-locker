"""
3-Tier Smart Locker Security System - Streamlit Command Center

A single-file dashboard that visualizes access logs from a 3-tier
smart locker (PIN/OTP, Face ID, Fingerprint) and highlights security
events such as duress alarms and unauthorized tampering attempts.

Run locally with:
    streamlit run app.py
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------

class Status(str, Enum):
    """Canonical final statuses written by the hardware backend."""
    GRANTED = "GRANTED"
    REJECTED_INVALID_PIN = "REJECTED_INVALID_PIN"
    REJECTED_FACE_FAILURE = "REJECTED_FACE_FAILURE"
    REJECTED_FP_FAILURE = "REJECTED_FP_FAILURE"
    TRESPASS_ABANDONED = "TRESPASS_ABANDONED"
    DURESS_ALERT = "DURESS_ALERT"


class PinOtpState(str, Enum):
    LOCKED = "LOCKED"
    OTP_SENT = "OTP_SENT"
    VERIFIED = "VERIFIED"


class FaceIdState(str, Enum):
    IDLE = "IDLE"
    SCANNING = "SCANNING"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"


class FpVaultState(str, Enum):
    SECURE = "SECURE"
    UNLOCKED = "UNLOCKED"
    DURESS_HOLD = "DURESS_HOLD"


USER_POOL = ["admin", "user_01", "user_02", "user_03", "user_04", "guest"]
MOCK_LOG_ROWS = 250  # Total historical rows to synthesize


# ---------------------------------------------------------------------------
# Mock Data Generation
# ---------------------------------------------------------------------------


def generate_mock_logs(rows: int = MOCK_LOG_ROWS, seed: int = 42) -> pd.DataFrame:
    """
    Create a reproducible pandas DataFrame of access attempts.

    Each row mirrors the backend signature:
        log_access_attempt(user_id, pin_ok, face_ok, fp_ok, duress_active, status)
    """
    random.seed(seed)

    statuses = list(Status)
    # Weighted probabilities so the dashboard is neither too boring nor too alarming.
    status_weights = [0.55, 0.12, 0.10, 0.08, 0.10, 0.05]

    records: list[dict] = []
    now = datetime.now()

    for i in range(rows):
        # Spread events over the last 7 days, biased toward recent activity.
        offset_seconds = random.expovariate(1 / (3600 * 24))
        offset_seconds = min(offset_seconds, 7 * 24 * 3600)
        timestamp = now - timedelta(seconds=offset_seconds)

        status = random.choices(statuses, weights=status_weights, k=1)[0]

        if status == Status.GRANTED:
            pin_ok = True
            face_ok = True
            fp_ok = True
            duress_active = False
        elif status == Status.DURESS_ALERT:
            pin_ok = True
            face_ok = True
            fp_ok = True
            duress_active = True
        elif status == Status.REJECTED_INVALID_PIN:
            pin_ok = False
            face_ok = random.choice([True, False])
            fp_ok = random.choice([True, False])
            duress_active = False
        elif status == Status.REJECTED_FACE_FAILURE:
            pin_ok = True
            face_ok = False
            fp_ok = random.choice([True, False])
            duress_active = False
        elif status == Status.REJECTED_FP_FAILURE:
            pin_ok = True
            face_ok = True
            fp_ok = False
            duress_active = False
        else:  # TRESPASS_ABANDONED
            pin_ok = random.choice([False, True])
            face_ok = False
            fp_ok = False
            duress_active = False

        records.append(
            {
                "timestamp": timestamp,
                "user_id": random.choice(USER_POOL),
                "pin_ok": pin_ok,
                "face_ok": face_ok,
                "fp_ok": fp_ok,
                "duress_active": duress_active,
                "status": status.value,
            }
        )

    df = pd.DataFrame(records)
    df = df.sort_values("timestamp", ascending=False).reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# State Helpers
# ---------------------------------------------------------------------------


def latest_layer_states(df: pd.DataFrame) -> dict[str, str]:
    """
    Derive the current hardware-layer states from the most recent log record.

    The mapping is intentionally simple so the dashboard stays in sync with
    the backend's log schema without needing extra MQTT/websocket topics.
    """
    if df.empty:
        return {
            "pin_otp": PinOtpState.LOCKED.value,
            "face_id": FaceIdState.IDLE.value,
            "fp_vault": FpVaultState.SECURE.value,
        }

    latest = df.iloc[0]

    # Layer 1: PIN/OTP
    if latest["status"] == Status.DURESS_ALERT.value:
        pin_state = PinOtpState.VERIFIED.value
    elif latest["pin_ok"]:
        pin_state = PinOtpState.VERIFIED.value
    elif latest["status"] in (
        Status.REJECTED_INVALID_PIN.value,
        Status.TRESPASS_ABANDONED.value,
    ):
        pin_state = PinOtpState.LOCKED.value
    else:
        pin_state = PinOtpState.OTP_SENT.value

    # Layer 2: Face ID
    if latest["status"] == Status.GRANTED.value or latest["face_ok"]:
        face_state = FaceIdState.VERIFIED.value
    elif latest["status"] == Status.REJECTED_FACE_FAILURE.value:
        face_state = FaceIdState.FAILED.value
    elif latest["status"] in (Status.REJECTED_INVALID_PIN.value,):
        face_state = FaceIdState.IDLE.value
    else:
        face_state = FaceIdState.SCANNING.value

    # Layer 3: Fingerprint Vault
    if latest["duress_active"]:
        fp_state = FpVaultState.DURESS_HOLD.value
    elif latest["status"] == Status.GRANTED.value or latest["fp_ok"]:
        fp_state = FpVaultState.UNLOCKED.value
    else:
        fp_state = FpVaultState.SECURE.value

    return {"pin_otp": pin_state, "face_id": face_state, "fp_vault": fp_state}


def status_color(status: str) -> str:
    """Return a Tailwind-like hex color for a given final status."""
    palette = {
        Status.GRANTED.value: "#22c55e",  # green-500
        Status.DURESS_ALERT.value: "#dc2626",  # red-600
        Status.REJECTED_INVALID_PIN.value: "#f59e0b",  # amber-500
        Status.REJECTED_FACE_FAILURE.value: "#f59e0b",
        Status.REJECTED_FP_FAILURE.value: "#f59e0b",
        Status.TRESPASS_ABANDONED.value: "#f59e0b",
    }
    return palette.get(status, "#6b7280")  # gray-500 fallback


def metric_card(label: str, value: str, color: str) -> None:
    """Render a single hero metric card with a colored left border."""
    st.markdown(
        f"""
        <div style="
            background-color: #111827;
            border-left: 6px solid {color};
            border-radius: 8px;
            padding: 1.25rem;
            margin-bottom: 1rem;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
        ">
            <p style="color: #9ca3af; margin: 0; font-size: 0.875rem; text-transform: uppercase; letter-spacing: 0.05em;">{label}</p>
            <h2 style="color: {color}; margin: 0.25rem 0 0 0; font-size: 1.75rem; font-weight: 700;">{value}</h2>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Dashboard Rendering
# ---------------------------------------------------------------------------


def render_hero_metrics(states: dict[str, str]) -> None:
    """Render the three live hardware-layer status cards."""
    col1, col2, col3 = st.columns(3)

    pin_color = {
        PinOtpState.LOCKED.value: "#ef4444",  # red-500
        PinOtpState.OTP_SENT.value: "#f59e0b",  # amber-500
        PinOtpState.VERIFIED.value: "#22c55e",  # green-500
    }.get(states["pin_otp"], "#6b7280")

    face_color = {
        FaceIdState.IDLE.value: "#6b7280",
        FaceIdState.SCANNING.value: "#3b82f6",  # blue-500
        FaceIdState.VERIFIED.value: "#22c55e",
        FaceIdState.FAILED.value: "#ef4444",
    }.get(states["face_id"], "#6b7280")

    fp_color = {
        FpVaultState.SECURE.value: "#22c55e",
        FpVaultState.UNLOCKED.value: "#3b82f6",
        FpVaultState.DURESS_HOLD.value: "#dc2626",
    }.get(states["fp_vault"], "#6b7280")

    with col1:
        metric_card("Layer 1: PIN / OTP", states["pin_otp"], pin_color)
    with col2:
        metric_card("Layer 2: OpenCV Face ID", states["face_id"], face_color)
    with col3:
        metric_card("Layer 3: Fingerprint Vault", states["fp_vault"], fp_color)


def render_alerts(latest: Optional[pd.Series]) -> None:
    """Render conditional duress/trespass banners based on the latest log."""
    if latest is None or latest.empty:
        return

    status = latest["status"]

    if status == Status.DURESS_ALERT.value:
        st.markdown(
            """
            <div style="
                background-color: #7f1d1d;
                border: 1px solid #dc2626;
                color: #fecaca;
                border-radius: 8px;
                padding: 1.25rem;
                margin: 1rem 0;
                font-size: 1.25rem;
                font-weight: 700;
                text-align: center;
                animation: pulse 1.5s infinite;
            ">
                🚨 CRITICAL THREAT: Vault Opened Under Duress! Silent SOS SMS Routed to Emergency Number.
            </div>
            <style>
                @keyframes pulse {
                    0% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0.7); }
                    70% { box-shadow: 0 0 0 12px rgba(220, 38, 38, 0); }
                    100% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0); }
                }
            </style>
            """,
            unsafe_allow_html=True,
        )
    elif status in (
        Status.REJECTED_INVALID_PIN.value,
        Status.REJECTED_FACE_FAILURE.value,
        Status.TRESPASS_ABANDONED.value,
    ):
        layer = "Unknown Layer"
        if status == Status.REJECTED_INVALID_PIN.value:
            layer = "PIN / OTP Layer"
        elif status == Status.REJECTED_FACE_FAILURE.value:
            layer = "Face ID Layer"
        elif status == Status.TRESPASS_ABANDONED.value:
            layer = "Entry Sequence"

        st.markdown(
            f"""
            <div style="
                background-color: #78350f;
                border: 1px solid #f59e0b;
                color: #fde68a;
                border-radius: 8px;
                padding: 1.25rem;
                margin: 1rem 0;
                font-size: 1.125rem;
                font-weight: 600;
                text-align: center;
            ">
                🛑 TRESPASS WARNING: Unauthorized tampering detected at {layer}. Owner Alerted.
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_audit_log(df: pd.DataFrame) -> None:
    """Render the searchable/filterable historical audit log table."""
    st.subheader("Historical Audit Logs")

    search = st.text_input("🔍 Search by User ID or Status", "")

    # Boolean-to-human-friendly labels for display.
    display_df = df.copy()
    display_df["timestamp"] = display_df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    display_df["PIN Check"] = display_df["pin_ok"].map({True: "✅ Pass", False: "❌ Fail"})
    display_df["Face Match"] = display_df["face_ok"].map({True: "✅ Pass", False: "❌ Fail"})
    display_df["Fingerprint Check"] = display_df["fp_ok"].map({True: "✅ Pass", False: "❌ Fail"})
    display_df["Duress Flag"] = display_df["duress_active"].map({True: "🚨 ACTIVE", False: "—"})

    display_df = display_df.rename(
        columns={
            "timestamp": "Timestamp",
            "user_id": "User ID",
            "status": "Final Status",
        }
    )[
        [
            "Timestamp",
            "User ID",
            "PIN Check",
            "Face Match",
            "Fingerprint Check",
            "Duress Flag",
            "Final Status",
        ]
    ]

    if search:
        mask = display_df.apply(
            lambda row: row.astype(str).str.contains(search, case=False).any(), axis=1
        )
        display_df = display_df[mask]

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Final Status": st.column_config.TextColumn(
                "Final Status",
                help="Outcome of the access attempt",
            ),
        },
    )


def render_analytics(df: pd.DataFrame) -> None:
    """Render a donut chart summarizing success vs. failure ratio."""
    st.subheader("Security Health Analytics")

    granted = (df["status"] == Status.GRANTED.value).sum()
    failures = df["status"].isin(
        [
            Status.REJECTED_INVALID_PIN.value,
            Status.REJECTED_FACE_FAILURE.value,
            Status.REJECTED_FP_FAILURE.value,
            Status.TRESPASS_ABANDONED.value,
        ]
    ).sum()
    duress = (df["status"] == Status.DURESS_ALERT.value).sum()

    labels = ["Granted", "Rejected / Trespass", "Duress"]
    values = [granted, failures, duress]
    colors = ["#22c55e", "#f59e0b", "#dc2626"]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=colors, line=dict(color="#111827", width=2)),
                textinfo="label+percent",
                textfont=dict(size=14, color="#f3f4f6"),
                hovertemplate="<b>%{label}</b><br>Count: %{value}<br>Share: %{percent}<extra></extra>",
            )
        ]
    )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#f3f4f6"),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
        margin=dict(t=20, b=20, l=20, r=20),
        title=dict(text="Access Outcome Distribution", font=dict(size=18), x=0.5),
    )

    st.plotly_chart(fig, use_container_width=True)

    # Compact summary metrics below the chart.
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Attempts", len(df))
    c2.metric("Success Rate", f"{granted / len(df) * 100:.1f}%")
    c3.metric("Critical Events", duress, delta=None)


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------


def main() -> None:
    """Streamlit application entry point."""
    st.set_page_config(
        page_title="3-Tier Smart Locker Security",
        page_icon="🔐",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Global dark theme overrides for native Streamlit chrome.
    st.markdown(
        """
        <style>
            .stApp {
                background-color: #0b0f19;
                color: #e5e7eb;
            }
            [data-testid="stSidebar"] {
                background-color: #111827;
            }
            h1, h2, h3, h4, h5, h6 {
                color: #f3f4f6;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.title("🔐 3-Tier Smart Locker Security Command Center")
    st.caption("Real-time monitoring for PIN/OTP, OpenCV Face ID, and Fingerprint Vault layers.")

    # -----------------------------------------------------------------------
    # Sidebar: Filters & Controls
    # -----------------------------------------------------------------------
    with st.sidebar:
        st.header("Admin Filters")

        outcome_filter = st.multiselect(
            "Filter by Outcome Status",
            options=[s.value for s in Status],
            default=[Status.GRANTED.value, Status.DURESS_ALERT.value],
            help="Select one or more final statuses to display in the audit log.",
        )

        refresh = st.button("🔄 Refresh Logs", use_container_width=True)
        st.divider()
        st.markdown("**System Layers**")
        st.markdown("- **Layer 1:** Keypad PIN + Twilio OTP")
        st.markdown("- **Layer 2:** OpenCV Face ID")
        st.markdown("- **Layer 3:** R307 Fingerprint Vault")

    # -----------------------------------------------------------------------
    # Data Loading
    # -----------------------------------------------------------------------
    # In production, replace generate_mock_logs() with a Firestore/SQLite call.
    df = generate_mock_logs()

    if outcome_filter:
        df = df[df["status"].isin(outcome_filter)].reset_index(drop=True)

    latest = df.iloc[0] if not df.empty else None
    states = latest_layer_states(df)

    # -----------------------------------------------------------------------
    # Layout
    # -----------------------------------------------------------------------
    render_hero_metrics(states)
    render_alerts(latest)

    # Two-column layout: audit log on the left, analytics on the right.
    log_col, viz_col = st.columns([2, 1])

    with log_col:
        render_audit_log(df)

    with viz_col:
        render_analytics(df)

    if refresh:
        st.rerun()


if __name__ == "__main__":
    main()
