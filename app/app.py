

"""DeviceSense - AI Based Device Monitoring & Report Generation."""

from datetime import datetime
import html
import io
import math
import os
import threading
import time

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

try:
    from monitor import (
        get_system_status, get_top_processes, get_system_info,
        get_cpu_core_analysis, get_ram_intelligence,
        get_storage_intelligence,
    )
    from database import init_db, get_recent_stats, insert_stats, purge_old_stats
    from chatbot import get_bot_response
except ImportError:
    from .monitor import (
        get_system_status, get_top_processes, get_system_info,
        get_cpu_core_analysis, get_ram_intelligence,
        get_storage_intelligence,
    )
    from .database import init_db, get_recent_stats, insert_stats, purge_old_stats
    from .chatbot import get_bot_response


# =========================================================
# PAGE CONFIGURATION AND DATABASE
# =========================================================

st.set_page_config(
    page_title="DeviceSense | Device Intelligence",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_NAME = "AI Based Device Monitoring & Report Generation"
APP_SHORT_NAME = "DeviceSense"

RECORD_EVERY_SECONDS = 5      # one monitoring record is saved this often
KEEP_DAYS = 30                # older records are deleted automatically
MAX_EXPORT_ROWS = 20000       # Excel export limit
MAX_PDF_ROWS = 300            # PDF shows the newest records only

# Change the login without editing this file:  set DEVICESENSE_USER / DEVICESENSE_PASSWORD
LOGIN_USER = os.environ.get("DEVICESENSE_USER", "admin")
LOGIN_PASSWORD = os.environ.get("DEVICESENSE_PASSWORD", "admin123")

try:
    init_db()
except Exception as exc:
    st.error(f"Database initialization failed: {exc}")


# =========================================================
# BACKGROUND RECORDER (saves the monitoring history)
# =========================================================

@st.cache_resource(show_spinner=False)
def start_recorder():
    """Saves CPU, RAM and disk readings in the database while the app runs.

    Without this, the history pages would stay empty because nothing else
    calls insert_stats().
    """
    for thread in threading.enumerate():
        if thread.name == "devicesense-recorder" and thread.is_alive():
            return thread

    def worker():
        rounds = 0
        while True:
            try:
                current = get_system_status()
                insert_stats(current.get("cpu", 0), current.get("ram", 0), current.get("disk", 0))
                rounds += 1
                if rounds % 720 == 1:
                    purge_old_stats(KEEP_DAYS)
            except Exception:
                pass                      # one failed reading must not stop the recorder
            time.sleep(RECORD_EVERY_SECONDS)

    thread = threading.Thread(target=worker, name="devicesense-recorder", daemon=True)
    thread.start()
    return thread


start_recorder()


# =========================================================
# CUSTOM CSS
# =========================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .stApp { background: #0b1220; color: #e5e7eb; }
    [data-testid="stSidebar"] { background: #111c2e; border-right: 1px solid #26364d; }
    [data-testid="stSidebar"] * { color: #e5e7eb; }
    .main-title { font-size: 30px; font-weight: 800; color: #f8fafc; margin-bottom: 3px; }
    .page-subtitle { color: #94a3b8; font-size: 13px; margin-bottom: 22px; }
    .metric-card { background: linear-gradient(145deg, #17263b, #142136);
        border: 1px solid #263b55; border-radius: 13px; padding: 18px; min-height: 125px; }
    .metric-label { color: #94a3b8; font-size: 12px; font-weight: 600; margin-bottom: 10px; }
    .metric-value { color: #f8fafc; font-size: 27px; font-weight: 800; }
    .metric-note { color: #94a3b8; font-size: 11px; margin-top: 7px; }
    .section-heading { font-size: 17px; font-weight: 700; color: #f1f5f9; margin-bottom: 12px; }
    .status-good { color: #34d399; font-weight: 700; }
    .status-warning { color: #fbbf24; font-weight: 700; }
    .status-critical { color: #fb7185; font-weight: 700; }
    .alert-row { display:flex; align-items:center; gap:10px; background:#17263b;
        border:1px solid #2a3d55; border-radius:8px; padding:8px 11px; margin-bottom:6px;
        font-size:12px; width:100%; box-sizing:border-box; white-space:nowrap; overflow:hidden; }
    .alert-message { flex:1; color:#e2e8f0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .alert-severity { font-weight:700; min-width:68px; text-align:center; flex-shrink:0; }
    .alert-row .small-muted { flex-shrink:0; white-space:nowrap; }
    @media (max-width: 700px) {
        .main-title { font-size:24px; }
        .metric-card { padding:12px; min-height:105px; }
        .metric-value { font-size:22px; }
        .alert-row { gap:6px; padding:7px; font-size:11px; }
        .alert-severity { min-width:56px; }
    }
    .small-muted { color:#94a3b8; font-size:12px; }
    div[data-testid="stMetric"] { background:#17263b; border:1px solid #263b55; border-radius:10px; padding:13px; }
    div[data-testid="stDataFrame"] { border:1px solid #263b55; border-radius:10px; }
    .stButton > button { border-radius:8px; font-weight:600; }
    hr { border-color:#263b55; }
    </style>
    """,
    unsafe_allow_html=True,
)


# =========================================================
# GENERAL HELPERS
# =========================================================

def safe_value(value, default=0):
    """Return a finite numeric value; safely fall back for unavailable data."""
    try:
        if value is None or value == "":
            return default
        if isinstance(value, bool):
            return int(value)
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError, OverflowError):
        return default


def format_number(value, decimals=1):
    try:
        number = float(value)
        if not math.isfinite(number):
            return "N/A"
        return f"{number:,.{decimals}f}"
    except (TypeError, ValueError, OverflowError):
        return "N/A"


def progress_fraction(value):
    """A value between 0 and 1 for st.progress (0 when the value is unavailable)."""
    number = safe_value(value, 0)
    return min(max(number / 100, 0.0), 1.0)


def get_status_class(status):
    value = str(status).lower()
    if "critical" in value or "danger" in value:
        return "status-critical"
    if "warning" in value or "high" in value:
        return "status-warning"
    return "status-good"


def show_metric_card(label, value, note="", icon=""):
    st.markdown(
        f"""<div class="metric-card">
        <div class="metric-label">{icon} {label}</div>
        <div class="metric-value">{value}</div>
        <div class="metric-note">{note}</div></div>""",
        unsafe_allow_html=True,
    )


def show_section_heading(title, subtitle=None):
    st.markdown(f'<div class="section-heading">{title}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<div class="small-muted">{subtitle}</div>', unsafe_allow_html=True)


def show_info_row(label, value):
    st.markdown(
        f"""<div style="display:flex;justify-content:space-between;padding:9px 3px;
        border-bottom:1px solid #263b55;font-size:13px;">
        <span style="color:#94a3b8;">{label}</span>
        <strong style="color:#e2e8f0;">{value}</strong></div>""",
        unsafe_allow_html=True,
    )


def show_status_badge(status):
    st.markdown(
        f'<span class="{get_status_class(status)}">{status}</span>',
        unsafe_allow_html=True,
    )


def normalize_alerts(alerts):
    """Convert monitor alert records into safe display strings and dictionaries."""
    if alerts is None:
        return []
    if isinstance(alerts, dict):
        return [alerts]
    if isinstance(alerts, str):
        return [alerts]
    if isinstance(alerts, (list, tuple)):
        return list(alerts)
    return []


def alert_text(alert):
    if isinstance(alert, dict):
        return str(
            alert.get("message")
            or alert.get("alert")
            or alert.get("description")
            or alert
        )
    return str(alert)


def show_alerts(alerts):
    records = normalize_alerts(alerts)
    if not records:
        st.success("No active system alerts. Your device is operating normally.")
        return

    for alert in records:
        if isinstance(alert, dict):
            message = alert_text(alert)
            severity = str(
                alert.get("severity") or alert.get("level")
                or alert.get("status") or "WARNING"
            )
            timestamp = alert.get("timestamp") or alert.get("time") or ""
        else:
            message, severity, timestamp = str(alert), "WARNING", ""
            if "critical" in message.lower():
                severity = "CRITICAL"

        severity_text = severity.upper()
        if "CRITICAL" in severity_text:
            severity_color = "#fb7185"
        elif "WARNING" in severity_text or "HIGH" in severity_text:
            severity_color = "#fbbf24"
        else:
            severity_color = "#34d399"

        safe_message = html.escape(str(message))
        safe_severity = html.escape(str(severity_text))
        safe_timestamp = html.escape(str(timestamp))
        st.markdown(
            f"""<div class="alert-row"><span class="alert-severity" style="color:{severity_color};">{safe_severity}</span>
            <span class="alert-message" title="{safe_message}">{safe_message}</span>
            <span class="small-muted">{safe_timestamp}</span></div>""",
            unsafe_allow_html=True,
        )


def style_chart(fig, height=320):
    fig.update_layout(
        height=height, template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#cbd5e1", family="Inter"),
        margin=dict(l=15, r=15, t=35, b=15),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig.update_xaxes(gridcolor="#26364d", zerolinecolor="#26364d")
    fig.update_yaxes(gridcolor="#26364d", zerolinecolor="#26364d")
    return fig


def make_line_chart(dataframe, x_column, y_columns, title):
    fig = go.Figure()
    if dataframe is None or dataframe.empty:
        fig.update_layout(title=title)
        return style_chart(fig)
    for column in y_columns:
        if column in dataframe.columns and x_column in dataframe.columns:
            fig.add_trace(go.Scatter(
                x=dataframe[x_column], y=dataframe[column],
                mode="lines", name=column.upper(), line=dict(width=2),
            ))
    fig.update_layout(title=title)
    return style_chart(fig)


# =========================================================
# CACHED DATA ACCESS
# =========================================================

@st.cache_data(ttl=2, show_spinner=False)
def load_system_status():
    try:
        result = get_system_status()
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


@st.cache_data(ttl=2, show_spinner=False)
def load_system_info():
    try:
        result = get_system_info()
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


@st.cache_data(ttl=3, show_spinner=False)
def load_top_processes():
    try:
        result = get_top_processes()
        return result.copy() if isinstance(result, pd.DataFrame) else pd.DataFrame(result or [])
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=5, show_spinner=False)
def load_history(hours=None):
    """Recent history (local time), already averaged so charts stay fast."""
    try:
        result = get_recent_stats(hours=hours)
        df = result.copy() if isinstance(result, pd.DataFrame) else pd.DataFrame(result or [])
        df.columns = [str(column).strip().lower() for column in df.columns]
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3, show_spinner=False)
def load_cpu_core_analysis():
    try:
        result = get_cpu_core_analysis()
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


@st.cache_data(ttl=3, show_spinner=False)
def load_ram_intelligence():
    try:
        result = get_ram_intelligence()
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


@st.cache_data(ttl=5, show_spinner=False)
def load_storage_intelligence():
    try:
        result = get_storage_intelligence()
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


def get_history_dataframe():
    df = load_history(HISTORY_RANGES[history_choice]).copy()
    if df.empty:
        return df
    for column in ["timestamp", "cpu", "ram", "disk"]:
        if column not in df.columns:
            df[column] = None
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    for column in ["cpu", "ram", "disk"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df.dropna(subset=["timestamp"]).sort_values("timestamp")


def get_process_dataframe():
    df = load_top_processes().copy()
    if not df.empty:
        for column in ["pid", "name", "cpu_percent", "memory_percent", "ram_percent"]:
            if column not in df.columns:
                df[column] = None
    return df


# =========================================================
# REPORT EXPORT UTILITIES (PDF / EXCEL)
# =========================================================

def snapshot_dataframe():
    """Build a small report table from current values without changing the database."""
    rows = [
        {"Metric": "CPU Usage", "Value": format_number(status.get("cpu"), 1), "Unit": "%"},
        {"Metric": "RAM Usage", "Value": format_number(status.get("ram"), 1), "Unit": "%"},
        {"Metric": "Disk Usage", "Value": format_number(status.get("disk"), 1), "Unit": "%"},
        {"Metric": "Battery", "Value": format_number(status.get("battery"), 1), "Unit": "%"},
        {"Metric": "CPU Temperature", "Value": format_number(sys_info.get("cpu_temp"), 1), "Unit": "°C"},
        {"Metric": "Network Sent", "Value": format_number(sys_info.get("net_sent"), 2), "Unit": "MB"},
        {"Metric": "Network Received", "Value": format_number(sys_info.get("net_recv"), 2), "Unit": "MB"},
    ]
    return pd.DataFrame(rows)


def make_excel_bytes(sheets):
    """Create a multi-sheet Excel workbook in memory. Requires openpyxl."""
    try:
        import openpyxl  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Excel export needs openpyxl. Install it with: pip install openpyxl") from exc
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for sheet_name, dataframe in sheets.items():
            frame = dataframe.copy() if isinstance(dataframe, pd.DataFrame) else pd.DataFrame(dataframe)
            frame.to_excel(writer, index=False, sheet_name=str(sheet_name)[:31])
            worksheet = writer.sheets[str(sheet_name)[:31]]
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            for column_cells in worksheet.columns:
                max_length = max((len(str(cell.value)) if cell.value is not None else 0 for cell in column_cells), default=0)
                worksheet.column_dimensions[column_cells[0].column_letter].width = min(max(max_length + 2, 12), 45)
    return output.getvalue()


def make_pdf_bytes(title, sections):
    """Create a printable PDF report in memory. Requires reportlab."""
    try:
        from reportlab.lib import pagesizes
        from reportlab.lib import styles
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib import colors
        from reportlab.lib.units import inch
    except ImportError as exc:
        raise RuntimeError("PDF export needs reportlab. Install it with: pip install reportlab") from exc
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=pagesizes.A4, rightMargin=0.55*inch,
                               leftMargin=0.55*inch, topMargin=0.55*inch, bottomMargin=0.55*inch)
    style_set = styles.getSampleStyleSheet()
    story = [Paragraph(html.escape(title), style_set["Title"]),
             Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", style_set["Normal"]),
             Spacer(1, 12)]
    for section_title, dataframe in sections:
        story.append(Paragraph(html.escape(str(section_title)), style_set["Heading2"]))
        frame = dataframe.copy() if isinstance(dataframe, pd.DataFrame) else pd.DataFrame(dataframe)
        if frame.empty:
            story.append(Paragraph("No records available.", style_set["Normal"]))
        else:
            table_data = [[str(col) for col in frame.columns]]
            table_data.extend([["" if pd.isna(value) else str(value) for value in row]
                              for row in frame.astype(object).values.tolist()])
            table = Table(table_data, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D2B40")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ]))
            story.append(table)
        story.append(Spacer(1, 10))
    document.build(story)
    return output.getvalue()


def build_exports(key, title, sheets, pdf_sections):
    """Builds the Excel and PDF files once, when a button is pressed (not on every page view)."""
    files = {"stamp": datetime.now().strftime("%Y%m%d_%H%M%S"), "time": datetime.now().strftime("%H:%M:%S"),
             "excel": None, "excel_error": None, "pdf": None, "pdf_error": None}
    with st.spinner("Preparing files..."):
        try:
            files["excel"] = make_excel_bytes(sheets)
        except Exception as exc:
            files["excel_error"] = str(exc)
        try:
            files["pdf"] = make_pdf_bytes(title, pdf_sections)
        except Exception as exc:
            files["pdf_error"] = str(exc)
    st.session_state[key] = files


def show_export_buttons(key, base_name):
    files = st.session_state.get(key)
    if not files:
        return
    st.success(f"Files are ready (prepared at {files['time']}).")
    left, right = st.columns(2)
    with left:
        if files["excel"]:
            st.download_button(
                "Download (Excel)", data=files["excel"], file_name=f"{base_name}_{files['stamp']}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary", width="stretch", key=f"{key}_excel")
        else:
            st.warning(f"Excel file unavailable: {files['excel_error']}")
    with right:
        if files["pdf"]:
            st.download_button(
                "Download (PDF)", data=files["pdf"], file_name=f"{base_name}_{files['stamp']}.pdf",
                mime="application/pdf", type="primary", width="stretch", key=f"{key}_pdf")
        else:
            st.warning(f"PDF file unavailable: {files['pdf_error']}")


# =========================================================
# AUTHENTICATION
# =========================================================

def check_login():
    """Basic session login. Change default credentials before deployment."""
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if st.session_state.authenticated:
        return True

    st.markdown(
        '<div class="main-title">DeviceSense</div>'
        '<div class="page-subtitle">Secure Device Intelligence Dashboard</div>',
        unsafe_allow_html=True,
    )
    with st.form("login_form"):
        st.subheader("Administrator Login")
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign In", width="stretch")
        if submitted:
            if username == LOGIN_USER and password == LOGIN_PASSWORD:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Invalid username or password.")
    st.caption("Default login is admin / admin123. This is basic local session authentication; "
               "set DEVICESENSE_USER and DEVICESENSE_PASSWORD to change it.")
    return False


if not check_login():
    st.stop()


# =========================================================
# SIDEBAR NAVIGATION
# =========================================================

HISTORY_RANGES = {"Last hour": 1, "Last 6 hours": 6, "Last 24 hours": 24, "Last 7 days": 168, "All data": None}
LIVE_PAGES = {
    "Dashboard", "System Monitoring", "CPU Core Analysis", "RAM Intelligence", "Process Monitor",
    "Hardware Health", "Performance Score", "Storage Intelligence", "Network Monitor", "Alerts",
}

with st.sidebar:
    st.markdown(
        """<div style="padding:12px 4px 20px 4px;">
        <div style="font-size:25px;font-weight:800;color:#38bdf8;">DS</div>
        <div style="font-size:20px;font-weight:800;color:#f8fafc;">DeviceSense</div>
        <div style="font-size:11px;color:#94a3b8;">DEVICE INTELLIGENCE PLATFORM</div>
        </div>""",
        unsafe_allow_html=True,
    )
    st.markdown("---")
    page_options = [
        "Dashboard", "System Monitoring", "CPU Core Analysis",
        "RAM Intelligence", "Process Monitor", "Hardware Health",
        "Performance Score", "Storage Intelligence", "Network Monitor",
        "Alerts", "Activity Logs", "Smart Recommendations",
        "Reports", "Device Assistant",
    ]
    current_page = st.radio("NAVIGATION", page_options, label_visibility="collapsed")
    st.markdown("---")
    history_choice = st.selectbox("History range", list(HISTORY_RANGES), index=1)
    auto_refresh = st.toggle("Auto refresh", value=True)
    refresh_seconds = st.select_slider("Refresh every (seconds)", options=[2, 3, 5, 10, 30], value=5)
    st.markdown('<div class="small-muted">DeviceSense Monitoring</div>', unsafe_allow_html=True)
    if st.button("Refresh Data", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    if st.button("Logout", width="stretch"):
        st.session_state.authenticated = False
        st.rerun()


# =========================================================
# LOAD CURRENT DATA
# =========================================================

status = load_system_status()
sys_info = load_system_info()
history_df = get_history_dataframe()
process_df = get_process_dataframe()
cpu_core_data = load_cpu_core_analysis()
ram_data = load_ram_intelligence()
storage_data = load_storage_intelligence()

cpu_usage = safe_value(status.get("cpu"), None)
ram_usage = safe_value(status.get("ram"), None)
disk_usage = safe_value(status.get("disk"), None)
battery_value = status.get("battery")
battery_usage = safe_value(battery_value, None)
cpu_temp = sys_info.get("cpu_temp")
load_1m = sys_info.get("load_1m")
load_5m = sys_info.get("load_5m")
alerts = status.get("alerts", [])
alert_records = normalize_alerts(alerts)

# Chatbot module expects alerts to be a list of strings.
# This conversion also handles monitor alerts represented as dictionaries.
current_stats = {
    "cpu": cpu_usage,
    "ram": ram_usage,
    "disk": disk_usage,
    "alerts": [alert_text(item) for item in alert_records],
}


st.markdown(
    f"""<div class="main-title">{current_page}</div>
    <div class="page-subtitle">DeviceSense / Device Intelligence / {current_page}</div>""",
    unsafe_allow_html=True,
)


# =========================================================
# DASHBOARD
# =========================================================

if current_page == "Dashboard":
    st.markdown("### System Overview")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        show_metric_card("CPU USAGE", f"{format_number(cpu_usage)}%", "Current processor utilization", "⚡")
    with c2:
        show_metric_card("RAM USAGE", f"{format_number(ram_usage)}%", "Physical memory utilization", "🧠")
    with c3:
        show_metric_card("DISK USAGE", f"{format_number(disk_usage)}%", "Primary disk utilization", "💾")
    with c4:
        show_metric_card("BATTERY", f"{format_number(battery_usage)}%" if battery_usage is not None else "Unavailable",
                         "Current battery level", "🔋")

    st.markdown("---")
    left, right = st.columns([1.65, 1])
    with left:
        show_section_heading("System Performance History",
                             f"CPU, RAM and Disk utilization from recorded database metrics ({history_choice.lower()}).")
        if not history_df.empty:
            fig = make_line_chart(history_df, "timestamp", ["cpu", "ram", "disk"], "Resource Utilization")
            fig.update_yaxes(title_text="Usage (%)")
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No historical records found for this range yet. The recorder saves a reading every "
                    f"{RECORD_EVERY_SECONDS} seconds while the app is running.")
    with right:
        show_section_heading("System Information")
        for label, key, unit in [
            ("RAM Used", "ram_used", " GB"), ("RAM Total", "ram_total", " GB"),
            ("Disk Used", "disk_used", " GB"), ("Disk Total", "disk_total", " GB"),
        ]:
            show_info_row(label, f"{format_number(sys_info.get(key))}{unit}")
        show_info_row("CPU Temperature", f"{format_number(cpu_temp)} °C" if cpu_temp is not None else "Unavailable")
        show_info_row("1 Minute Load", format_number(load_1m) if load_1m is not None else "Unavailable")

    st.markdown("---")
    show_section_heading("Current System Alerts")
    show_alerts(alerts)
    st.markdown("---")
    show_section_heading("Top Processes")
    if not process_df.empty:
        cols = [c for c in ["pid", "name", "cpu_percent", "memory_percent", "ram_percent"] if c in process_df.columns]
        st.dataframe(process_df[cols], width="stretch", hide_index=True)
    else:
        st.info("Process information is currently unavailable.")


# =========================================================
# SYSTEM MONITORING
# =========================================================

elif current_page == "System Monitoring":
    st.subheader("Live System Monitoring")
    c1, c2, c3 = st.columns(3)
    c1.metric("CPU Usage", f"{format_number(cpu_usage)}%")
    c2.metric("RAM Usage", f"{format_number(ram_usage)}%")
    c3.metric("Disk Usage", f"{format_number(disk_usage)}%")
    st.markdown("---")
    if not history_df.empty:
        a, b = st.columns(2)
        with a:
            fig = make_line_chart(history_df, "timestamp", ["cpu"], "CPU Usage History")
            fig.update_yaxes(title_text="CPU (%)")
            st.plotly_chart(fig, width="stretch")
        with b:
            fig = make_line_chart(history_df, "timestamp", ["ram"], "RAM Usage History")
            fig.update_yaxes(title_text="RAM (%)")
            st.plotly_chart(fig, width="stretch")
        fig = make_line_chart(history_df, "timestamp", ["disk"], "Disk Usage History")
        fig.update_yaxes(title_text="Disk (%)")
        st.plotly_chart(fig, width="stretch")
        st.markdown("### Recorded Monitoring Data")
        st.caption("The newest 500 records of the selected range are shown.")
        st.dataframe(history_df.sort_values("timestamp", ascending=False).head(500),
                     width="stretch", hide_index=True)
    else:
        st.warning("No monitoring history is available for this range yet.")


# =========================================================
# CPU CORE ANALYSIS
# =========================================================

elif current_page == "CPU Core Analysis":
    st.subheader("Processor Core Intelligence")
    physical = cpu_core_data.get("physical_cores", "N/A")
    logical = cpu_core_data.get("logical_cores", "N/A")
    average = safe_value(cpu_core_data.get("average_usage", 0))
    highest = safe_value(cpu_core_data.get("highest_usage", 0))
    lowest = safe_value(cpu_core_data.get("lowest_usage", 0))
    busiest = cpu_core_data.get("busiest_core", "Unavailable")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Physical Cores", physical)
    c2.metric("Logical Cores", logical)
    c3.metric("Average Usage", f"{average:.1f}%")
    c4.metric("Busiest Core", busiest)
    st.markdown("---")
    st.markdown("### Individual Core Utilization")
    core_records = cpu_core_data.get("cores", [])
    if isinstance(core_records, dict):
        normalized = []
        for name, value in core_records.items():
            if isinstance(value, dict):
                record = value.copy()
                record.setdefault("core", name)
            else:
                record = {"core": name, "usage": value, "status": "Unknown"}
            normalized.append(record)
        core_records = normalized
    if not isinstance(core_records, list):
        core_records = []
    names, values, statuses = [], [], []
    for index, record in enumerate(core_records):
        if isinstance(record, dict):
            names.append(str(record.get("core", f"Core {index + 1}")))
            values.append(safe_value(record.get("usage", 0)))
            statuses.append(str(record.get("status", "Unknown")))
        else:
            names.append(f"Core {index + 1}")
            values.append(safe_value(record))
            statuses.append("Unknown")
    if values:
        core_df = pd.DataFrame({"Core": names, "Usage (%)": values, "Status": statuses})
        fig = px.bar(core_df, x="Core", y="Usage (%)", color="Status",
                     text="Usage (%)", title="CPU Core Usage Comparison")
        fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig.update_yaxes(range=[0, max(100, max(values) + 10)], title="Usage (%)")
        st.plotly_chart(style_chart(fig, 400), width="stretch")
        st.dataframe(core_df, width="stretch", hide_index=True)
    else:
        st.info("CPU core-level information is unavailable.")
    st.markdown("---")
    a, b, c = st.columns(3)
    a.metric("Highest Core Usage", f"{highest:.1f}%")
    b.metric("Lowest Core Usage", f"{lowest:.1f}%")
    c.metric("Average Core Usage", f"{average:.1f}%")


# =========================================================
# RAM INTELLIGENCE
# =========================================================

elif current_page == "RAM Intelligence":
    st.subheader("Advanced Physical Memory Analysis")
    total = safe_value(ram_data.get("total_gb", 0))
    used = safe_value(ram_data.get("used_gb", 0))
    available = safe_value(ram_data.get("available_gb", 0))
    percent = safe_value(ram_data.get("usage_percent", ram_usage))
    health = ram_data.get("health_status", "Unknown")
    swap_total = safe_value(ram_data.get("swap_total_gb", 0))
    swap_used = safe_value(ram_data.get("swap_used_gb", 0))
    swap_percent = safe_value(ram_data.get("swap_percent", 0))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total RAM", f"{total:.2f} GB")
    c2.metric("Used RAM", f"{used:.2f} GB")
    c3.metric("Available RAM", f"{available:.2f} GB")
    c4.metric("RAM Usage", f"{percent:.1f}%")
    st.markdown("---")
    left, right = st.columns(2)
    with left:
        show_section_heading("Physical Memory Distribution")
        ram_chart = pd.DataFrame({"Memory": ["Used", "Available"],
                                  "GB": [max(0, used), max(0, available)]})
        fig = px.pie(ram_chart, names="Memory", values="GB", hole=0.62, title="RAM Allocation")
        st.plotly_chart(style_chart(fig, 330), width="stretch")
    with right:
        show_section_heading("RAM Health")
        st.metric("Memory Health Status", str(health))
        st.progress(progress_fraction(percent))
        st.write(f"Current usage: {percent:.1f}%")
        show_info_row("Total Memory", f"{total:.2f} GB")
        show_info_row("Used Memory", f"{used:.2f} GB")
        show_info_row("Available Memory", f"{available:.2f} GB")
    st.markdown("---")
    st.markdown("### Virtual Memory / Swap")
    a, b, c = st.columns(3)
    a.metric("Total Swap", f"{swap_total:.2f} GB")
    b.metric("Used Swap", f"{swap_used:.2f} GB")
    c.metric("Swap Usage", f"{swap_percent:.1f}%")
    st.progress(progress_fraction(swap_percent))


# =========================================================
# PROCESS MONITOR
# =========================================================

elif current_page == "Process Monitor":
    st.subheader("Running Process Intelligence")
    if not process_df.empty:
        view = process_df.copy()
        for column in ["cpu_percent", "memory_percent", "ram_percent"]:
            if column in view.columns:
                view[column] = pd.to_numeric(view[column], errors="coerce").fillna(0)
        avg_cpu = view["cpu_percent"].mean() if "cpu_percent" in view.columns else 0
        avg_mem = view["memory_percent"].mean() if "memory_percent" in view.columns else 0
        a, b, c = st.columns(3)
        a.metric("Listed Processes", len(view))
        b.metric("Average CPU Usage", f"{avg_cpu:.2f}%")
        c.metric("Average Memory Usage", f"{avg_mem:.2f}%")
        st.markdown("---")
        st.markdown("### Process Details")
        st.dataframe(view, width="stretch", hide_index=True)
        if "name" in view.columns and "cpu_percent" in view.columns:
            top = view.nlargest(10, "cpu_percent")
            fig = px.bar(top, x="name", y="cpu_percent", title="Top Processes by CPU Usage",
                         labels={"name": "Process", "cpu_percent": "CPU Usage (%)"})
            fig.update_layout(xaxis_tickangle=-30)
            st.plotly_chart(style_chart(fig, 380), width="stretch")
        st.caption("This page is read-only. It does not stop or modify processes.")
    else:
        st.info("Process information is currently unavailable.")


# =========================================================
# HARDWARE HEALTH
# =========================================================

elif current_page == "Hardware Health":
    st.subheader("Hardware Health Overview")
    for label, value in [("CPU", cpu_usage), ("RAM", ram_usage), ("Disk", disk_usage)]:
        numeric_value = safe_value(value, None)
        health = "Unavailable" if numeric_value is None else "Critical" if numeric_value >= 95 else "Warning" if numeric_value >= 85 else "Healthy"
        left, right = st.columns([3, 1])
        with left:
            st.write(f"**{label} Utilization**")
            st.progress(progress_fraction(numeric_value))
        with right:
            st.metric(health, f"{numeric_value:.1f}%" if numeric_value is not None else "N/A")
    st.markdown("---")
    st.markdown("### Additional Hardware Information")
    show_info_row("CPU Temperature", f"{format_number(cpu_temp)} °C" if cpu_temp is not None else "Unavailable")
    show_info_row("Physical CPU Cores", cpu_core_data.get("physical_cores", "N/A"))
    show_info_row("Logical CPU Cores", cpu_core_data.get("logical_cores", "N/A"))
    show_info_row("Battery", f"{format_number(battery_usage)}%" if battery_usage is not None else "Unavailable")
    show_info_row("Power Connected", str(status.get("plugged", "Unknown")))
    st.caption("Some hardware sensors may be unavailable on this device.")


# =========================================================
# PERFORMANCE SCORE
# =========================================================

elif current_page == "Performance Score":
    st.subheader("Overall Device Performance")
    def component_score(usage):
        value = safe_value(usage, None)
        return None if value is None else max(0, min(100, 100 - value))
    cpu_score, ram_score, disk_score = map(component_score, [cpu_usage, ram_usage, disk_usage])
    valid_scores = [score for score in [cpu_score, ram_score, disk_score] if score is not None]
    overall = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else None
    performance_status = ("Unavailable" if overall is None else "Excellent" if overall >= 80 else "Good" if overall >= 65
                          else "Moderate" if overall >= 45 else "Needs Attention")
    left, right = st.columns([1, 2])
    with left:
        st.metric("Overall Performance Score", f"{overall}/100" if overall is not None else "N/A")
        st.markdown(f"### {performance_status}")
    with right:
        score_df = pd.DataFrame({"Component": ["CPU", "RAM", "Disk"],
                                 "Score": [cpu_score, ram_score, disk_score]})
        fig = px.bar(score_df, x="Component", y="Score", text="Score",
                     title="Component Performance Scores")
        fig.update_yaxes(range=[0, 100])
        st.plotly_chart(style_chart(fig, 330), width="stretch")
    st.markdown("---")
    st.markdown("### Score Details")
    st.dataframe(score_df, width="stretch", hide_index=True)
    st.caption("This is an indicative utilization-based score, not a hardware benchmark.")


# =========================================================
# STORAGE INTELLIGENCE
# =========================================================

elif current_page == "Storage Intelligence":
    st.subheader("Storage Intelligence")
    drives = storage_data.get("drives", [])
    capacity = safe_value(storage_data.get("total_capacity_gb", 0))
    used = safe_value(storage_data.get("total_used_gb", 0))
    free = safe_value(storage_data.get("total_free_gb", 0))
    overall_usage = safe_value(storage_data.get("overall_usage_percent", 0))
    overall_status = storage_data.get("overall_status", "Unknown")
    a, b, c, d = st.columns(4)
    a.metric("Total Capacity", f"{capacity:.2f} GB")
    b.metric("Used Space", f"{used:.2f} GB")
    c.metric("Free Space", f"{free:.2f} GB")
    d.metric("Overall Usage", f"{overall_usage:.1f}%")
    st.markdown("---")
    st.markdown("### Overall Storage Status")
    show_status_badge(overall_status)
    if storage_data.get("overall_message"):
        st.info(storage_data["overall_message"])
    st.markdown("---")
    st.markdown("### Drive-wise Storage Analysis")
    if not isinstance(drives, list) or not drives:
        st.warning("No storage drive information is available.")
    else:
        for drive in drives:
            if not isinstance(drive, dict):
                continue
            name = drive.get("drive", drive.get("mountpoint", "Unknown Drive"))
            total_gb = safe_value(drive.get("total_gb", 0))
            used_gb = safe_value(drive.get("used_gb", 0))
            free_gb = safe_value(drive.get("free_gb", 0))
            usage = safe_value(drive.get("usage_percent", 0))
            health = drive.get("health_status", "Unknown")
            message = drive.get("health_message", "")
            with st.container(border=True):
                left, right = st.columns([3, 1])
                with left:
                    st.markdown(f"### {name}")
                    st.progress(progress_fraction(usage))
                    st.caption(f"{used_gb:.2f} GB used of {total_gb:.2f} GB ({usage:.1f}%)")
                with right:
                    st.metric("Free Space", f"{free_gb:.2f} GB")
                    show_status_badge(health)
                st.write(message)
                x, y, z = st.columns(3)
                x.write(f"**Used:** {used_gb:.2f} GB")
                y.write(f"**Free:** {free_gb:.2f} GB")
                z.write(f"**File System:** {drive.get('file_system', 'N/A')}")
    st.caption("Storage Intelligence only analyzes drive capacity and health. It does not delete or modify files.")


# =========================================================
# NETWORK MONITOR
# =========================================================

elif current_page == "Network Monitor":
    st.subheader("Network Activity Monitor")
    sent = safe_value(sys_info.get("net_sent", 0))
    received = safe_value(sys_info.get("net_recv", 0))
    sent_speed = safe_value(sys_info.get("net_sent_speed", 0))
    recv_speed = safe_value(sys_info.get("net_recv_speed", 0))
    a, b = st.columns(2)
    with a:
        show_metric_card("UPLOAD SPEED", f"{sent_speed:,.2f} MB/s",
                         "Measured between two refreshes of this page", "⬆️")
    with b:
        show_metric_card("DOWNLOAD SPEED", f"{recv_speed:,.2f} MB/s",
                         "Measured between two refreshes of this page", "⬇️")
    st.write("")
    a, b = st.columns(2)
    with a:
        show_metric_card("TOTAL DATA SENT", f"{sent:,.2f} MB",
                         "Cumulative data sent since the computer started", "📤")
    with b:
        show_metric_card("TOTAL DATA RECEIVED", f"{received:,.2f} MB",
                         "Cumulative data received since the computer started", "📥")
    st.markdown("---")
    st.markdown("### Network Transfer Distribution")
    network_df = pd.DataFrame({"Direction": ["Sent", "Received"],
                               "Data (MB)": [sent, received]})
    fig = px.bar(network_df, x="Direction", y="Data (MB)", text="Data (MB)",
                 title="Cumulative Network Data Transfer")
    fig.update_traces(texttemplate="%{text:.2f} MB", textposition="outside")
    st.plotly_chart(style_chart(fig, 350), width="stretch")
    st.markdown("---")
    st.markdown("### Network Information")
    show_info_row("Total Data Sent", f"{sent:,.2f} MB")
    show_info_row("Total Data Received", f"{received:,.2f} MB")
    show_info_row("Total Data Transfer", f"{sent + received:,.2f} MB")
    st.info("Speeds are calculated from the difference between two readings, so turn on Auto refresh "
            "in the sidebar for a steady value. The first reading after opening the page can show 0.")


# =========================================================
# ALERTS
# =========================================================

elif current_page == "Alerts":
    st.subheader("System Alert Center")
    st.markdown("### Current System Alerts")
    if not alert_records:
        st.success("No active system alerts. Your device is currently operating normally.")
    else:
        critical = warning = other = 0
        for item in alert_records:
            if isinstance(item, dict):
                severity = str(item.get("severity") or item.get("level") or item.get("status") or "WARNING").upper()
            else:
                severity = "CRITICAL" if "critical" in str(item).lower() else "WARNING"
            if "CRITICAL" in severity:
                critical += 1
            elif "WARNING" in severity or "HIGH" in severity:
                warning += 1
            else:
                other += 1
        a, b, c = st.columns(3)
        a.metric("Critical", critical)
        b.metric("Warning", warning)
        c.metric("Other", other)
        st.markdown("---")
        show_alerts(alert_records)
    st.markdown("---")
    st.markdown("### Monitoring Thresholds")
    thresholds = pd.DataFrame({
        "Component": ["CPU", "RAM", "Disk", "Battery"],
        "Warning Threshold": ["85%", "85%", "90%", "20%"],
        "Purpose": ["High processor utilization", "High memory utilization",
                    "Low disk free capacity", "Low battery level"],
    })
    st.dataframe(thresholds, width="stretch", hide_index=True)
    st.caption("Alert values are generated by the existing monitoring module.")


# =========================================================
# ACTIVITY LOGS
# =========================================================

elif current_page == "Activity Logs":
    st.subheader("System Activity Logs")
    activity = history_df
    if activity.empty:
        st.warning("No activity records are available for this range yet.")
    else:
        a, b = st.columns(2)
        a.metric("Records in this range", f"{len(activity):,}")
        latest = activity["timestamp"].max()
        b.metric("Latest Record", latest.strftime("%d %b %Y, %I:%M:%S %p") if pd.notna(latest) else "Unavailable")
        st.markdown("---")
        st.markdown("### Activity Timeline")
        timeline = activity.sort_values("timestamp").copy()
        selected = st.multiselect("Select metrics to display",
                                  options=["cpu", "ram", "disk"],
                                  default=["cpu", "ram", "disk"])
        if selected:
            fig = make_line_chart(timeline, "timestamp", selected, "Monitoring Activity Timeline")
            fig.update_yaxes(title_text="Usage (%)")
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Select at least one metric to display the chart.")
        st.markdown("---")
        st.markdown("### Recorded Activity")
        display = timeline.sort_values("timestamp", ascending=False).copy()
        display["timestamp"] = display["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        st.caption("The newest 1,000 records of the selected range are shown.")
        st.dataframe(display.head(1000), width="stretch", hide_index=True)
        st.markdown("### Export")
        st.caption(f"Excel contains up to {MAX_EXPORT_ROWS:,} records. The PDF contains the newest {MAX_PDF_ROWS}.")
        if st.button("Prepare Excel and PDF files", width="stretch", key="prepare_activity"):
            build_exports("export_activity", "DeviceSense Activity Logs",
                          {"Activity Logs": display.head(MAX_EXPORT_ROWS)},
                          [(f"Recorded Activity (newest {MAX_PDF_ROWS})", display.head(MAX_PDF_ROWS))])
        show_export_buttons("export_activity", "DeviceSense_Activity_Logs")


# =========================================================
# SMART RECOMMENDATIONS
# =========================================================

elif current_page == "Smart Recommendations":
    st.subheader("Smart Device Recommendations")
    recommendations = []
    if safe_value(cpu_usage) >= 95:
        recommendations.append({"priority": "Critical", "area": "CPU",
            "message": "Processor utilization is critically high. Review running applications and identify unnecessary CPU-intensive workloads."})
    elif safe_value(cpu_usage) >= 85:
        recommendations.append({"priority": "Warning", "area": "CPU",
            "message": "CPU usage is high. Review resource-intensive applications and background tasks."})
    if safe_value(ram_usage) >= 95:
        recommendations.append({"priority": "Critical", "area": "RAM",
            "message": "Physical memory usage is critically high. Review memory-heavy applications and save work before manually closing applications."})
    elif safe_value(ram_usage) >= 85:
        recommendations.append({"priority": "Warning", "area": "RAM",
            "message": "Memory usage is high. Review running applications and unnecessary browser tabs."})
    if safe_value(disk_usage) >= 95:
        recommendations.append({"priority": "Critical", "area": "Disk",
            "message": "Disk utilization is critically high. Review storage usage and back up important files before manually managing storage."})
    elif safe_value(disk_usage) >= 90:
        recommendations.append({"priority": "Warning", "area": "Disk",
            "message": "Disk space is running low. Review large files and available storage."})
    if battery_usage is not None and battery_usage <= 20 and status.get("plugged") is False:
        recommendations.append({"priority": "Warning", "area": "Battery",
            "message": "Battery level is low and the device is not connected to external power. Connect the charger."})
    drives = storage_data.get("drives", [])
    if isinstance(drives, list):
        for drive in drives:
            if not isinstance(drive, dict):
                continue
            name = drive.get("drive", drive.get("mountpoint", "Unknown Drive"))
            drive_status = str(drive.get("health_status", "Unknown"))
            free_gb = safe_value(drive.get("free_gb", 0))
            usage = safe_value(drive.get("usage_percent", 0))
            if "critical" in drive_status.lower():
                recommendations.append({"priority": "Critical", "area": f"Storage - {name}",
                    "message": f"{name} has only {free_gb:.2f} GB free and is {usage:.1f}% full. Review drive contents and safely back up important data."})
            elif "warning" in drive_status.lower() or "high" in drive_status.lower():
                recommendations.append({"priority": "Warning", "area": f"Storage - {name}",
                    "message": f"{name} is using {usage:.1f}% of its capacity. Review available storage."})
    if cpu_temp is not None and safe_value(cpu_temp) >= 85:
        recommendations.append({"priority": "Warning", "area": "Temperature",
            "message": "CPU temperature is elevated. Check ventilation and ensure cooling openings are not blocked."})
    critical_count = sum(item["priority"] == "Critical" for item in recommendations)
    warning_count = sum(item["priority"] == "Warning" for item in recommendations)
    st.markdown("### Recommendation Summary")
    a, b, c = st.columns(3)
    a.metric("Total Recommendations", len(recommendations))
    b.metric("Critical", critical_count)
    c.metric("Warning", warning_count)
    st.markdown("---")
    st.markdown("### Recommended Actions")
    if not recommendations:
        st.success("No immediate recommendations. Your current resource utilization looks normal.")
    else:
        recommendations.sort(key=lambda item: 0 if item["priority"] == "Critical" else 1)
        for item in recommendations:
            text = f"**{item['priority']} | {item['area']}**  \n{item['message']}"
            if item["priority"] == "Critical":
                st.error(text)
            else:
                st.warning(text)
    st.caption("Recommendations are informational only. DeviceSense will not delete files, stop processes, or change system settings.")


# =========================================================
# REPORTS
# =========================================================

elif current_page == "Reports":
    st.subheader("DeviceSense Report Center")
    st.write("Create local PDF and Excel reports from the current snapshot and the saved monitoring history "
             "(choose the period with History range in the sidebar). CSV report downloads are not offered in this interface.")
    report_snapshot = snapshot_dataframe()
    report_history = history_df.copy()
    if not report_history.empty:
        report_history = report_history.sort_values("timestamp", ascending=False)
        report_history["timestamp"] = report_history["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    st.caption(f"{len(report_history):,} history records in the selected range ({history_choice.lower()}). "
               f"The PDF shows the newest {MAX_PDF_ROWS}; Excel up to {MAX_EXPORT_ROWS:,}.")
    if st.button("Generate System Reports", type="primary", width="stretch", key="prepare_report"):
        build_exports("export_report", "DeviceSense System Report",
                      {"Current Snapshot": report_snapshot, "History": report_history.head(MAX_EXPORT_ROWS)},
                      [("Current Device Snapshot", report_snapshot),
                       (f"Historical Monitoring Records (newest {MAX_PDF_ROWS})", report_history.head(MAX_PDF_ROWS))])
    show_export_buttons("export_report", "DeviceSense_Report")
    st.markdown("---")
    st.markdown("### Current System Snapshot")
    st.dataframe(report_snapshot, width="stretch", hide_index=True)
    st.caption("Files are built only when you press the button. Viewing this page does not write any file.")


# =========================================================
# DEVICE ASSISTANT
# =========================================================

elif current_page == "Device Assistant":
    st.subheader("DeviceSense AI Assistant")
    st.write("Ask questions about device monitoring, CPU, RAM, storage, processes, and system performance.")
    st.info("The assistant is intended for read-only guidance. It does not stop processes, delete files, or modify system or network settings.")
    if "assistant_messages" not in st.session_state:
        st.session_state.assistant_messages = []
    for message in st.session_state.assistant_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Ask DeviceSense about your device...")
    if question:
        st.session_state.assistant_messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Analyzing your question..."):
                    # Correct signature: get_bot_response(user_input, current_stats)
                    response = get_bot_response(question, current_stats)
                if response is None:
                    response = "I could not generate a response. Please try asking in a different way."
                response_text = str(response)
                st.markdown(response_text)
                st.session_state.assistant_messages.append({"role": "assistant", "content": response_text})
            except Exception as exc:
                error_message = (
                    "The Device Assistant could not process this question. "
                    "Please check the chatbot module. "
                    f"Technical detail: {exc}"
                )
                st.error(error_message)
                st.session_state.assistant_messages.append({"role": "assistant", "content": error_message})
    if st.session_state.assistant_messages:
        if st.button("Clear Assistant Conversation", width="stretch"):
            st.session_state.assistant_messages = []
            st.rerun()


# =========================================================
# FALLBACK AND FOOTER
# =========================================================

else:
    st.warning("The selected page is not available.")

st.markdown("---")
st.markdown(
    """<div style="text-align:center;color:#64748b;font-size:11px;padding:10px;">
    DeviceSense | AI Based Device Monitoring & Report Generation<br>
    Read-only device monitoring platform</div>""",
    unsafe_allow_html=True,
)


# =========================================================
# AUTO REFRESH (live pages only, so typing and downloads are never interrupted)
# =========================================================

if auto_refresh and current_page in LIVE_PAGES:
    time.sleep(refresh_seconds)
    st.cache_data.clear()
    st.rerun()