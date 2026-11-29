


"""
DeviceSense - Offline Smart Diagnostic Assistant
No API, no external AI service, no system modifications.
"""

import re


# =========================================================
# CONFIGURATION
# =========================================================

CPU_WARNING = 80
RAM_WARNING = 85
DISK_WARNING = 90


# =========================================================
# DATA HELPERS
# =========================================================

def safe_number(value, default=0.0):
    """Safely convert a value to a number."""
    try:
        if value is None or value == "N/A":
            return default

        if isinstance(value, str):
            value = value.replace("%", "").replace(",", "").strip()

        return float(value)

    except (TypeError, ValueError):
        return default


def normalize_alerts(alerts):
    """Convert alert data into readable text."""
    if not alerts:
        return []

    if isinstance(alerts, dict):
        alerts = [alerts]

    result = []

    if isinstance(alerts, (list, tuple)):
        for alert in alerts:
            if isinstance(alert, dict):
                message = (
                    alert.get("message")
                    or alert.get("alert")
                    or alert.get("description")
                    or str(alert)
                )

                severity = (
                    alert.get("severity")
                    or alert.get("level")
                    or alert.get("status")
                    or "WARNING"
                )

                result.append(f"{severity}: {message}")

            else:
                result.append(str(alert))

    else:
        result.append(str(alerts))

    return result


def get_status(value, warning, critical):
    """Return a severity label."""
    if value >= critical:
        return "CRITICAL"

    if value >= warning:
        return "WARNING"

    return "NORMAL"


def metric_details(name, value, warning, critical, description):
    """Build detailed metric analysis."""
    status = get_status(value, warning, critical)

    if status == "CRITICAL":
        advice = (
            f"{name} usage is critically high. "
            "This may affect system performance. "
            "Check resource-heavy applications and investigate "
            "the cause as soon as possible."
        )

    elif status == "WARNING":
        advice = (
            f"{name} usage is elevated. Monitor the system and "
            "check whether unnecessary applications or background "
            "tasks are consuming resources."
        )

    else:
        advice = (
            f"{name} usage is currently within a reasonable range. "
            "Continue monitoring for sudden increases."
        )

    return (
        f"### {name} Analysis\n\n"
        f"**Current usage:** {value:.1f}%\n"
        f"**Status:** {status}\n\n"
        f"{description}\n\n"
        f"**Analysis:** {advice}"
    )


# =========================================================
# INDIVIDUAL METRIC ANALYSIS
# =========================================================

def analyze_cpu(cpu):
    return metric_details(
        "CPU",
        cpu,
        CPU_WARNING,
        95,
        (
            "CPU usage represents the processing workload currently "
            "being handled by your processor. High usage may be caused "
            "by demanding applications, background tasks, browser tabs, "
            "updates, or computational workloads."
        ),
    )


def analyze_ram(ram):
    return metric_details(
        "RAM",
        ram,
        RAM_WARNING,
        95,
        (
            "RAM is temporary working memory used by active programs "
            "and the operating system. When RAM becomes heavily used, "
            "Windows may rely more on virtual memory, which can cause "
            "slower performance."
        ),
    )


def analyze_disk(disk):
    return metric_details(
        "Disk",
        disk,
        DISK_WARNING,
        97,
        (
            "Disk usage represents occupied storage capacity. When a "
            "drive has very little free space, Windows updates, temporary "
            "files, applications, and other operations may become difficult "
            "to manage. Storage capacity usage is different from disk "
            "read/write activity."
        ),
    )


# =========================================================
# SYSTEM-WIDE ANALYSIS
# =========================================================

def analyze_system(stats):
    cpu = safe_number(stats.get("cpu"))
    ram = safe_number(stats.get("ram"))
    disk = safe_number(stats.get("disk"))

    alerts = normalize_alerts(stats.get("alerts", []))

    cpu_status = get_status(cpu, CPU_WARNING, 95)
    ram_status = get_status(ram, RAM_WARNING, 95)
    disk_status = get_status(disk, DISK_WARNING, 97)

    score = 100

    if cpu_status == "WARNING":
        score -= 10
    elif cpu_status == "CRITICAL":
        score -= 25

    if ram_status == "WARNING":
        score -= 15
    elif ram_status == "CRITICAL":
        score -= 30

    if disk_status == "WARNING":
        score -= 10
    elif disk_status == "CRITICAL":
        score -= 25

    score = max(0, score)

    if score >= 85:
        overall = "GOOD"
    elif score >= 65:
        overall = "MODERATE"
    elif score >= 40:
        overall = "POOR"
    else:
        overall = "CRITICAL"

    result = [
        "## DeviceSense System Performance Analysis",
        "",
        f"**Performance condition:** {overall}",
        f"**Diagnostic score:** {score}/100",
        "",
        "### Current Metrics",
        f"- CPU: {cpu:.1f}% — {cpu_status}",
        f"- RAM: {ram:.1f}% — {ram_status}",
        f"- Disk: {disk:.1f}% — {disk_status}",
        "",
        "### Analysis",
    ]

    problems = []

    if cpu_status != "NORMAL":
        problems.append(
            f"CPU usage is {cpu_status.lower()} ({cpu:.1f}%). "
            "This may affect processing responsiveness."
        )

    if ram_status != "NORMAL":
        problems.append(
            f"RAM usage is {ram_status.lower()} ({ram:.1f}%). "
            "Memory pressure may cause application slowdowns."
        )

    if disk_status != "NORMAL":
        problems.append(
            f"Disk capacity usage is {disk_status.lower()} ({disk:.1f}%). "
            "Consider reviewing available storage space."
        )

    if not problems:
        problems.append(
            "CPU, RAM, and disk capacity are currently within "
            "the defined monitoring thresholds."
        )

    result.extend(f"- {problem}" for problem in problems)

    result.extend([
        "",
        "### Recommended Actions",
    ])

    if cpu_status != "NORMAL":
        result.append(
            "- Review CPU-heavy applications in Process Monitor."
        )

    if ram_status != "NORMAL":
        result.append(
            "- Check memory-heavy applications and browser tabs."
        )

    if disk_status != "NORMAL":
        result.append(
            "- Review large files, unused applications, and drive capacity."
        )

    if not problems or (
        cpu_status == "NORMAL"
        and ram_status == "NORMAL"
        and disk_status == "NORMAL"
    ):
        result.append(
            "- Continue monitoring and keep the operating system updated."
        )

    if alerts:
        result.extend([
            "",
            "### Active Alerts",
        ])

        for alert in alerts[:10]:
            result.append(f"- {alert}")

    else:
        result.extend([
            "",
            "### Alerts",
            "No alert data was provided or no active alerts were detected.",
        ])

    return "\n".join(result)


# =========================================================
# KNOWLEDGE BASE
# =========================================================

KNOWLEDGE_BASE = {

    "cpu": (
        "## CPU (Central Processing Unit)\n\n"
        "The CPU is the primary processor responsible for executing "
        "instructions, calculations, and program logic.\n\n"
        "### Why CPU usage becomes high\n"
        "- Heavy software or games\n"
        "- Too many active applications\n"
        "- Background updates or scans\n"
        "- Complex calculations\n"
        "- Applications stuck in loops\n\n"
        "### How to improve CPU performance\n"
        "1. Open DeviceSense Process Monitor and review high-CPU processes.\n"
        "2. Close applications you no longer need, using normal application controls.\n"
        "3. Reduce unnecessary browser tabs.\n"
        "4. Allow background updates to finish.\n"
        "5. If CPU usage remains high while idle, investigate the responsible process."
    ),

    "ram": (
        "## RAM (Random Access Memory)\n\n"
        "RAM temporarily stores the data that running programs need "
        "to access quickly.\n\n"
        "### Why RAM usage becomes high\n"
        "- Many programs open simultaneously\n"
        "- Numerous browser tabs\n"
        "- Memory-heavy applications\n"
        "- Background services\n"
        "- Applications that continuously consume memory\n\n"
        "### Symptoms of memory pressure\n"
        "- Slow application switching\n"
        "- Delayed response\n"
        "- Increased disk activity\n"
        "- Applications freezing or reloading\n\n"
        "### Recommendations\n"
        "1. Check memory usage in Process Monitor.\n"
        "2. Close unused applications and tabs.\n"
        "3. Check whether one application keeps increasing memory usage.\n"
        "4. Restart an application if it becomes unresponsive, "
        "using its normal controls.\n"
        "5. If workloads regularly exceed available memory, "
        "consider whether additional RAM is supported by your hardware."
    ),

    "disk": (
        "## Disk Storage\n\n"
        "Disk capacity is the amount of space used to store files, "
        "applications, and operating system data.\n\n"
        "### Why storage becomes full\n"
        "- Large personal files\n"
        "- Installed applications and games\n"
        "- Temporary files\n"
        "- Update files\n"
        "- Downloads and media\n\n"
        "### Recommendations\n"
        "1. Use DeviceSense Storage Intelligence to identify "
        "drives with low free capacity.\n"
        "2. Review Downloads and large folders yourself.\n"
        "3. Uninstall unwanted applications through Windows settings.\n"
        "4. Use Windows storage cleanup tools carefully.\n"
        "5. Keep enough free space for Windows and application operations.\n\n"
        "Note: Disk capacity usage is not the same as disk activity "
        "or drive health."
    ),

    "battery": (
        "## Battery Health and Usage\n\n"
        "Battery runtime depends on capacity, charge level, power "
        "consumption, age, and workload.\n\n"
        "### Common causes of fast battery drain\n"
        "- High CPU usage\n"
        "- Bright display\n"
        "- Background applications\n"
        "- High-performance power mode\n"
        "- Battery aging\n\n"
        "### Suggestions\n"
        "1. Reduce screen brightness when practical.\n"
        "2. Review active applications.\n"
        "3. Enable Windows energy-saving features when needed.\n"
        "4. Avoid unnecessary high-performance workloads on battery.\n"
        "5. Check the Windows battery report for battery capacity history."
    ),

    "network": (
        "## Network Performance\n\n"
        "Network performance depends on bandwidth, latency, signal "
        "strength, congestion, and the remote server.\n\n"
        "### Common causes of slow internet\n"
        "- Weak Wi-Fi signal\n"
        "- Network congestion\n"
        "- Large downloads or uploads\n"
        "- Router problems\n"
        "- ISP or remote server issues\n\n"
        "### Troubleshooting\n"
        "1. Check DeviceSense Network Monitor.\n"
        "2. Review whether other applications are transferring data.\n"
        "3. Move closer to the Wi-Fi access point if the signal is weak.\n"
        "4. Compare performance across different websites or services.\n"
        "5. If the issue persists, check your router or ISP."
    ),

    "temperature": (
        "## Hardware Temperature\n\n"
        "Hardware temperature depends on workload, cooling, airflow, "
        "ambient temperature, and sensor availability.\n\n"
        "### Possible reasons for overheating\n"
        "- Heavy CPU/GPU workloads\n"
        "- Blocked ventilation\n"
        "- Dust buildup\n"
        "- Cooling system issues\n"
        "- High ambient temperature\n\n"
        "### Suggestions\n"
        "1. Keep ventilation openings clear.\n"
        "2. Use the device on a hard, flat surface.\n"
        "3. Avoid blocking airflow.\n"
        "4. Review temperature readings when available.\n"
        "5. If temperatures remain unusually high, consider professional inspection.\n\n"
        "Some systems do not expose temperature sensors to monitoring software."
    ),

    "slow": (
        "## Why a Computer May Feel Slow\n\n"
        "A computer can feel slow even when CPU usage is low.\n\n"
        "### Possible causes\n"
        "1. High RAM usage causing memory pressure\n"
        "2. Storage drive nearly full\n"
        "3. Slow disk operations\n"
        "4. Background startup applications\n"
        "5. Thermal throttling\n"
        "6. Network latency affecting web applications\n"
        "7. Software issues or unresponsive applications\n\n"
        "### How to investigate\n"
        "Start with DeviceSense:\n"
        "- Dashboard: overall system condition\n"
        "- CPU Core Analysis: per-core workload\n"
        "- RAM Intelligence: memory usage and availability\n"
        "- Storage Intelligence: drive capacity\n"
        "- Process Monitor: resource-heavy programs\n"
        "- Hardware Health: available hardware indicators\n\n"
        "Compare the metrics while the computer feels slow. "
        "A single metric alone may not identify the cause."
    ),

    "windows": (
        "## Windows Performance Tips\n\n"
        "To improve general Windows responsiveness:\n\n"
        "1. Keep Windows and drivers updated through trusted sources.\n"
        "2. Review startup apps and disable only those you recognize "
        "and do not need at startup.\n"
        "3. Avoid running unnecessary applications simultaneously.\n"
        "4. Maintain sufficient free disk space.\n"
        "5. Check for abnormal resource usage.\n"
        "6. Restart the computer periodically if uptime is very long "
        "or applications behave unusually.\n"
        "7. Use reputable security software.\n\n"
        "Before changing any settings, understand their purpose."
    ),

    "process": (
        "## Windows Processes\n\n"
        "A process is a running instance of a program or system task.\n\n"
        "Processes can consume:\n"
        "- CPU processing time\n"
        "- RAM\n"
        "- Disk I/O\n"
        "- Network bandwidth\n\n"
        "### How to review processes\n"
        "1. Open DeviceSense Process Monitor.\n"
        "2. Sort or inspect processes by CPU usage.\n"
        "3. Review memory usage.\n"
        "4. Identify applications you recognize.\n"
        "5. Investigate unusual resource consumption.\n\n"
        "Do not terminate unfamiliar system processes without "
        "understanding what they do. DeviceSense is read-only."
    ),

    "alert": (
        "## Understanding DeviceSense Alerts\n\n"
        "Alerts are generated when monitored values reach defined thresholds.\n\n"
        "### What to do when an alert appears\n"
        "1. Read the alert message and identify the metric.\n"
        "2. Check the current value in Dashboard or its monitoring page.\n"
        "3. Review Process Monitor for resource-heavy applications.\n"
        "4. Compare recent trends and alert history.\n"
        "5. Apply a safe corrective action if needed.\n\n"
        "An alert is an indicator that something should be reviewed. "
        "It does not automatically mean hardware failure."
    ),

    "performance": (
        "## System Performance\n\n"
        "System performance depends on multiple components working together:\n\n"
        "- CPU: processing workload\n"
        "- RAM: available working memory\n"
        "- Storage: free capacity and responsiveness\n"
        "- Network: connectivity and latency\n"
        "- Temperature: thermal conditions\n"
        "- Applications: background and foreground workloads\n\n"
        "When diagnosing performance problems, compare several metrics "
        "at the same time. Avoid making conclusions from a single reading."
    ),

    "report": (
        "## DeviceSense System Reports\n\n"
        "Reports provide a snapshot of your monitored system.\n\n"
        "To generate a report:\n"
        "1. Open the Reports page in DeviceSense.\n"
        "2. Click Generate New System Report.\n"
        "3. Review the generated report.\n"
        "4. Download and save it if needed.\n\n"
        "Reports can help you compare system condition and "
        "investigate performance issues."
    ),
}


# =========================================================
# TOPIC DETECTION
# =========================================================

def detect_topic(question):
    """Identify the user's question category."""

    q = question.lower()

    if any(word in q for word in [
        "overall", "system analysis", "analyze my system",
        "analyse my system", "system performance", "all metrics",
        "computer status", "device status", "full analysis",
        "everything", "সিস্টেম বিশ্লেষণ", "কম্পিউটার কেমন",
    ]):
        return "system"

    if any(word in q for word in [
        "cpu", "processor", "cores", "core usage",
    ]):
        return "cpu"

    if any(word in q for word in [
        "ram", "memory", "মেমোরি",
    ]):
        return "ram"

    if any(word in q for word in [
        "disk", "storage", "drive", "space", "hard drive",
    ]):
        return "disk"

    if any(word in q for word in [
        "battery", "charge", "charging",
    ]):
        return "battery"

    if any(word in q for word in [
        "network", "internet", "wifi", "wi-fi", "bandwidth",
    ]):
        return "network"

    if any(word in q for word in [
        "temperature", "heat", "hot", "overheat",
    ]):
        return "temperature"

    if any(word in q for word in [
        "slow", "lag", "sluggish", "freeze",
        "speed up", "speed", "hang",
    ]):
        return "slow"

    if any(word in q for word in [
        "windows", "optimize", "optimization",
        "improve performance", "improve my pc",
    ]):
        return "windows"

    if any(word in q for word in [
        "process", "task", "application", "program",
    ]):
        return "process"

    if any(word in q for word in [
        "alert", "warning", "problem", "issue",
        "critical", "notification",
    ]):
        return "alert"

    if any(word in q for word in [
        "performance", "health", "condition",
    ]):
        return "performance"

    if "report" in q:
        return "report"

    return None


# =========================================================
# SMART RESPONSE
# =========================================================

def get_bot_response(user_input, current_stats):
    """Generate an offline, detailed response."""

    question = str(user_input).strip()
    q = question.lower()

    if not isinstance(current_stats, dict):
        current_stats = {}

    cpu = safe_number(current_stats.get("cpu"))
    ram = safe_number(current_stats.get("ram"))
    disk = safe_number(current_stats.get("disk"))

    # -----------------------------------------------------
    # Greetings
    # -----------------------------------------------------

    if re.search(r"\b(hi|hello|hey|greetings)\b", q):
        return (
            "## Hello! I'm DeviceSense Assistant 👋\n\n"
            "I can help you understand your computer's performance, "
            "identify potential resource problems, and provide "
            "offline troubleshooting guidance.\n\n"
            "### I can analyze\n"
            f"- CPU usage: **{cpu:.1f}%**\n"
            f"- RAM usage: **{ram:.1f}%**\n"
            f"- Disk capacity: **{disk:.1f}%**\n\n"
            "Try asking:\n"
            "- Analyze my system performance.\n"
            "- Why is my computer slow?\n"
            "- How can I reduce RAM usage?\n"
            "- Explain CPU usage.\n"
            "- What should I do about alerts?"
        )

    # -----------------------------------------------------
    # Thank you
    # -----------------------------------------------------

    if any(word in q for word in [
        "thank you", "thanks", "thx",
        "ধন্যবাদ",
    ]):
        return (
            "You're welcome! 😊\n\n"
            "I'm here to help you monitor and understand your system. "
            "You can ask for more details about CPU, RAM, storage, "
            "performance, or troubleshooting."
        )

    # -----------------------------------------------------
    # System analysis
    # -----------------------------------------------------

    topic = detect_topic(question)

    if topic == "system":
        return analyze_system(current_stats)

    # -----------------------------------------------------
    # Live metric analysis
    # -----------------------------------------------------

    if topic == "cpu":
        return analyze_cpu(cpu)

    if topic == "ram":
        return analyze_ram(ram)

    if topic == "disk":
        return analyze_disk(disk)

    # -----------------------------------------------------
    # Alerts
    # -----------------------------------------------------

    if topic == "alert":
        alerts = normalize_alerts(current_stats.get("alerts", []))

        if alerts:
            return (
                "## System Alert Analysis\n\n"
                "DeviceSense currently has alert information available:\n\n"
                + "\n".join(f"- {alert}" for alert in alerts)
                + "\n\n### What to do\n"
                "Review the metric that triggered the alert. "
                "Open the corresponding monitoring page and check "
                "the related processes or resource values. "
                "An alert alone does not confirm hardware failure."
            )

        return (
            "## System Alerts\n\n"
            "No active alert information was provided to the assistant.\n\n"
            "This may mean no alerts are active, or the alert data "
            "was not available in the current assistant context.\n\n"
            "Check the DeviceSense Alerts page to confirm."
        )

    # -----------------------------------------------------
    # Common knowledge
    # -----------------------------------------------------

    if topic in KNOWLEDGE_BASE:
        return KNOWLEDGE_BASE[topic]

    # -----------------------------------------------------
    # Recommendations
    # -----------------------------------------------------

    if any(word in q for word in [
        "recommend", "suggestion", "suggest",
        "what should i do", "how to fix",
        "fix my", "solution", "advice",
    ]):
        return analyze_system(current_stats) + (
            "\n\n---\n\n"
            "## General Recommendations\n\n"
            "1. Review any active DeviceSense alerts.\n"
            "2. Identify processes consuming excessive CPU or RAM.\n"
            "3. Maintain sufficient free storage.\n"
            "4. Avoid running unnecessary applications.\n"
            "5. Compare resource values over time before deciding "
            "what needs attention."
        )

    # -----------------------------------------------------
    # Fallback
    # -----------------------------------------------------

    return (
        "## DeviceSense Offline Assistant\n\n"
        "I can answer questions using my built-in technical "
        "knowledge base and your current monitoring data.\n\n"
        "### Current device snapshot\n"
        f"- CPU: **{cpu:.1f}%**\n"
        f"- RAM: **{ram:.1f}%**\n"
        f"- Disk: **{disk:.1f}%**\n\n"
        "### Try asking\n"
        "- **Analyze my system** — detailed performance analysis\n"
        "- **Why is my computer slow?** — troubleshooting guide\n"
        "- **Explain CPU** — CPU knowledge\n"
        "- **Explain RAM** — memory knowledge\n"
        "- **Explain disk storage** — storage knowledge\n"
        "- **Network problems** — connectivity troubleshooting\n"
        "- **Battery tips** — battery guidance\n"
        "- **How do I improve Windows?** — optimization guidance\n\n"
        "This assistant works offline and uses predefined "
        "diagnostic rules and knowledge. It is not a full "
        "language model, so unfamiliar questions may not be "
        "understood correctly."
    )