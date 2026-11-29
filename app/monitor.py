


"""DeviceSense - Cross-Platform System Monitoring Module.

Collects real local system information where supported.
No remote monitoring, telemetry, or destructive system actions.
"""

import math
import os
import platform
import sys
import threading
import time
from datetime import datetime, timezone

import psutil


# =========================================================
# MONITORING CONFIGURATION
# =========================================================

CPU_WARNING_LIMIT = 85
CPU_CRITICAL_LIMIT = 95

RAM_WARNING_LIMIT = 85
RAM_CRITICAL_LIMIT = 95

DISK_WARNING_LIMIT = 90
DISK_CRITICAL_LIMIT = 97

BATTERY_WARNING_LIMIT = 20

PROCESS_LIMIT = 10

GIB = 1024 ** 3
MIB = 1024 ** 2

# Thread-safe network-rate baseline.
_network_lock = threading.Lock()
_network_previous = None

# Process CPU sampling cache.
_process_cpu_lock = threading.Lock()
_process_cpu_previous = {}


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def safe_round(value, digits=2):
    """Safely round a finite numeric value."""

    try:
        number = float(value)

        if not math.isfinite(number):
            return 0.0

        return round(number, digits)

    except (TypeError, ValueError, OverflowError):
        return 0.0


def bytes_to_gb(value):
    """Convert bytes to gigabytes."""

    try:
        return safe_round(float(value) / GIB)
    except (TypeError, ValueError, OverflowError):
        return 0.0


def get_system_disk():
    """Return the operating system's root/system drive."""

    system_name = platform.system()

    if system_name == "Windows":
        return os.environ.get("SystemDrive", "C:") + "\\"

    return "/"


def safe_platform_call(function, default="Unavailable"):
    """Safely call a platform information function."""

    try:
        result = function()
        return result if result else default
    except Exception:
        return default


def _is_android():
    """Detect Android Python runtimes."""

    return (
        platform.system() == "Linux"
        and (
            "ANDROID_ROOT" in os.environ
            or "ANDROID_DATA" in os.environ
            or hasattr(sys, "getandroidapilevel")
        )
    )


def _metric_status(available, error=None):
    """Build a small availability description."""

    if available:
        return {
            "available": True,
            "status": "Available",
            "error": None,
        }

    return {
        "available": False,
        "status": "Unavailable",
        "error": str(error) if error else None,
    }


def get_cpu_temperature():
    """Read CPU temperature when supported by the system."""

    try:
        temperatures = psutil.sensors_temperatures()

        if not temperatures:
            return None

        preferred_names = (
            "coretemp",
            "cpu_thermal",
            "k10temp",
            "zenpower",
            "acpitz",
        )

        # Prefer sensors whose names commonly identify CPU sensors.
        ordered_items = sorted(
            temperatures.items(),
            key=lambda item: (
                not any(
                    name in item[0].lower()
                    for name in preferred_names
                )
            ),
        )

        for _, entries in ordered_items:
            for entry in entries:
                current = getattr(entry, "current", None)

                if current is not None:
                    value = safe_round(current)

                    if value > 0:
                        return value

    except (
        AttributeError,
        OSError,
        NotImplementedError,
        PermissionError,
    ):
        return None

    except Exception:
        return None

    return None


# =========================================================
# DEVICE / PLATFORM DETECTION
# =========================================================

def get_device_info():
    """Return local runtime device and operating system information.

    Describes the device running this Python monitoring backend.
    It does not identify a separate browser or remote device.
    """

    system = platform.system()
    release = platform.release()
    version = platform.version()
    machine = platform.machine()
    processor = platform.processor()
    hostname = platform.node()

    python_version = sys.version.split()[0]

    device_category = "Unknown"
    platform_name = system
    detection_method = "Python runtime platform detection"

    is_android = _is_android()

    if is_android:
        device_category = "Mobile / Tablet"
        platform_name = "Android"

    elif system == "Windows":
        device_category = "Computer"

    elif system == "Darwin":
        device_category = "Computer / Apple Device"

    elif system == "Linux":
        device_category = "Computer"

    elif system in ("iOS",):
        device_category = "Mobile / Tablet"

    battery_available = False

    try:
        battery = psutil.sensors_battery()
        battery_available = battery is not None

        if system == "Windows" and battery_available:
            device_category = "Laptop / Portable Computer"

    except Exception:
        pass

    return {
        "device_category": device_category,
        "platform": platform_name,
        "system": system,
        "release": release,
        "version": version,
        "hostname": hostname,
        "architecture": machine,
        "processor": processor or "Unavailable",
        "python_version": python_version,
        "detection_method": detection_method,
        "is_android": is_android,
        "battery_available": battery_available,
    }


def get_monitoring_capabilities():
    """Return monitoring capability availability for this runtime."""

    system = platform.system()
    is_android = _is_android()

    capabilities = {
        "cpu_usage": "Available",
        "cpu_core_usage": "Available",
        "ram_usage": "Available",
        "storage_usage": "Available",
        "process_monitoring": "Available",
        "network_counters": "Available",
        "battery": "Limited",
        "cpu_temperature": "Limited",
        "hardware_details": "Limited",
        "mobile_sensors": "Unavailable",
    }

    if is_android:
        capabilities["battery"] = "Limited"
        capabilities["process_monitoring"] = "Limited"
        capabilities["hardware_details"] = "Limited"
        capabilities["mobile_sensors"] = "Limited"

    elif system == "Windows":
        try:
            capabilities["battery"] = (
                "Available"
                if psutil.sensors_battery() is not None
                else "Unavailable"
            )
        except Exception:
            capabilities["battery"] = "Unavailable"

    elif system in ("Linux", "Darwin"):
        try:
            capabilities["battery"] = (
                "Available"
                if psutil.sensors_battery() is not None
                else "Unavailable"
            )
        except Exception:
            capabilities["battery"] = "Unavailable"

    try:
        capabilities["cpu_temperature"] = (
            "Available"
            if get_cpu_temperature() is not None
            else "Unavailable"
        )
    except Exception:
        capabilities["cpu_temperature"] = "Unavailable"

    return {
        "platform": "Android" if is_android else system,
        "capabilities": capabilities,
        "note": (
            "Availability depends on operating system permissions "
            "and hardware support."
        ),
    }


# =========================================================
# SYSTEM STATUS
# =========================================================

def get_system_status():
    """Return current CPU, RAM, disk, battery and alert status.

    Existing numeric fields are retained for dashboard compatibility.
    metric_status identifies measurements that could not be collected.
    """

    metric_status = {}

    # CPU
    try:
        cpu_usage = psutil.cpu_percent(interval=0.5)
        metric_status["cpu"] = _metric_status(True)
    except Exception as exc:
        cpu_usage = 0
        metric_status["cpu"] = _metric_status(False, exc)

    # RAM
    try:
        ram = psutil.virtual_memory()
        ram_usage = ram.percent
        metric_status["ram"] = _metric_status(True)
    except Exception as exc:
        ram_usage = 0
        metric_status["ram"] = _metric_status(False, exc)

    # System disk
    try:
        disk = psutil.disk_usage(get_system_disk())
        disk_usage = disk.percent
        metric_status["disk"] = _metric_status(True)
    except Exception as exc:
        disk_usage = 0
        metric_status["disk"] = _metric_status(False, exc)

    # Battery
    battery = None
    plugged = False

    try:
        battery_info = psutil.sensors_battery()

        if battery_info is not None:
            battery = safe_round(battery_info.percent)
            plugged = bool(battery_info.power_plugged)
            metric_status["battery"] = _metric_status(True)
        else:
            metric_status["battery"] = _metric_status(False)

    except Exception as exc:
        metric_status["battery"] = _metric_status(False, exc)

    alerts = []

    # CPU alerts
    if metric_status["cpu"]["available"]:
        if cpu_usage >= CPU_CRITICAL_LIMIT:
            alerts.append(
                f"Critical CPU usage: {safe_round(cpu_usage)}%"
            )
        elif cpu_usage >= CPU_WARNING_LIMIT:
            alerts.append(
                f"High CPU usage: {safe_round(cpu_usage)}%"
            )

    # RAM alerts
    if metric_status["ram"]["available"]:
        if ram_usage >= RAM_CRITICAL_LIMIT:
            alerts.append(
                f"Critical memory usage: {safe_round(ram_usage)}%"
            )
        elif ram_usage >= RAM_WARNING_LIMIT:
            alerts.append(
                f"High memory usage: {safe_round(ram_usage)}%"
            )

    # Disk alerts
    if metric_status["disk"]["available"]:
        if disk_usage >= DISK_CRITICAL_LIMIT:
            alerts.append(
                f"Critical disk usage: {safe_round(disk_usage)}%"
            )
        elif disk_usage >= DISK_WARNING_LIMIT:
            alerts.append(
                f"High disk usage: {safe_round(disk_usage)}%"
            )

    # Battery alerts
    if (
        battery is not None
        and battery < BATTERY_WARNING_LIMIT
        and not plugged
    ):
        alerts.append(
            f"Battery low: {battery}% (not charging)"
        )

    return {
        "cpu": safe_round(cpu_usage),
        "ram": safe_round(ram_usage),
        "disk": safe_round(disk_usage),
        "battery": battery,
        "plugged": plugged,
        "alerts": alerts,
        "metric_status": metric_status,
    }


# =========================================================
# TOP PROCESSES
# =========================================================

def get_top_processes():
    """Return processes sorted by measured CPU usage.

    Process access is read-only. No process is stopped or modified.
    """

    global _process_cpu_previous

    processes = []
    current_samples = {}

    try:
        iterator = psutil.process_iter(
            ["pid", "name", "memory_percent", "cpu_times"]
        )

        for process in iterator:
            try:
                info = process.info
                pid = info.get("pid")

                if pid is None:
                    continue

                cpu_times = info.get("cpu_times")

                cpu_total = 0.0

                if cpu_times is not None:
                    cpu_total = (
                        float(cpu_times.user)
                        + float(cpu_times.system)
                    )

                now = time.monotonic()

                with _process_cpu_lock:
                    previous = _process_cpu_previous.get(pid)

                cpu_usage = 0.0

                if previous is not None:
                    previous_time, previous_cpu = previous
                    elapsed = now - previous_time
                    cpu_delta = cpu_total - previous_cpu

                    if elapsed > 0 and cpu_delta >= 0:
                        cpu_usage = (
                            cpu_delta / elapsed
                        ) * 100

                        logical_count = (
                            psutil.cpu_count(logical=True) or 1
                        )

                        cpu_usage = min(
                            cpu_usage,
                            logical_count * 100,
                        )

                current_samples[pid] = (now, cpu_total)

                memory_usage = (
                    info.get("memory_percent") or 0
                )

                processes.append({
                    "pid": pid,
                    "name": info.get("name") or "Unknown",
                    "memory_percent": safe_round(memory_usage),
                    "cpu_percent": safe_round(cpu_usage),
                    "ram_percent": safe_round(memory_usage),
                })

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
                psutil.ZombieProcess,
            ):
                continue

            except Exception:
                continue

    except Exception:
        return []

    with _process_cpu_lock:
        _process_cpu_previous = current_samples

    processes.sort(
        key=lambda item: item["cpu_percent"],
        reverse=True,
    )

    return processes[:PROCESS_LIMIT]


# =========================================================
# NETWORK INFORMATION
# =========================================================

def _get_network_information():
    """Return cumulative network usage and current transfer rates."""

    global _network_previous

    result = {
        "net_sent": 0.0,
        "net_recv": 0.0,
        "net_sent_speed": 0.0,
        "net_recv_speed": 0.0,
        "network_available": False,
    }

    try:
        counters = psutil.net_io_counters()

        if counters is None:
            return result

        sent = counters.bytes_sent
        received = counters.bytes_recv
        current_time = datetime.now(timezone.utc).timestamp()

        sent_speed = 0.0
        recv_speed = 0.0

        with _network_lock:
            previous = _network_previous

            if previous is not None:
                previous_time, previous_sent, previous_recv = previous
                elapsed = current_time - previous_time

                if elapsed > 0:
                    sent_delta = sent - previous_sent
                    recv_delta = received - previous_recv

                    if sent_delta >= 0:
                        sent_speed = sent_delta / elapsed / MIB

                    if recv_delta >= 0:
                        recv_speed = recv_delta / elapsed / MIB

            _network_previous = (
                current_time,
                sent,
                received,
            )

        result.update({
            "net_sent": safe_round(sent / MIB),
            "net_recv": safe_round(received / MIB),
            "net_sent_speed": safe_round(sent_speed),
            "net_recv_speed": safe_round(recv_speed),
            "network_available": True,
        })

    except Exception:
        pass

    return result


# =========================================================
# SYSTEM INFORMATION
# =========================================================

def get_system_info():
    """Return detailed system information."""

    # RAM information
    try:
        ram = psutil.virtual_memory()
        ram_used = ram.used
        ram_total = ram.total
        ram_available = True
    except Exception:
        ram_used = 0
        ram_total = 0
        ram_available = False

    # System disk information
    try:
        disk = psutil.disk_usage(get_system_disk())
        disk_used = disk.used
        disk_total = disk.total
        disk_available = True
    except Exception:
        disk_used = 0
        disk_total = 0
        disk_available = False

    # Network information
    network = _get_network_information()

    # System load averages
    load_1m = 0
    load_5m = 0
    load_15m = 0
    load_available = False

    try:
        loads = psutil.getloadavg()

        if loads and len(loads) >= 3:
            load_1m, load_5m, load_15m = loads
            load_available = True

    except (
        AttributeError,
        OSError,
        NotImplementedError,
    ):
        pass

    except Exception:
        pass

    device_info = get_device_info()
    cpu_temp = get_cpu_temperature()

    return {
        "ram_used": bytes_to_gb(ram_used),
        "ram_total": bytes_to_gb(ram_total),

        "disk_used": bytes_to_gb(disk_used),
        "disk_total": bytes_to_gb(disk_total),

        "net_sent": network["net_sent"],
        "net_recv": network["net_recv"],

        "cpu_temp": cpu_temp,

        "load_1m": safe_round(load_1m),
        "load_5m": safe_round(load_5m),

        "device_category": device_info["device_category"],
        "platform": device_info["platform"],
        "system": device_info["system"],
        "os_release": device_info["release"],
        "architecture": device_info["architecture"],
        "hostname": device_info["hostname"],
        "processor": device_info["processor"],

        # Additional information; existing keys remain unchanged.
        "net_sent_speed": network["net_sent_speed"],
        "net_recv_speed": network["net_recv_speed"],
        "load_15m": safe_round(load_15m),

        "availability": {
            "ram": _metric_status(ram_available),
            "disk": _metric_status(disk_available),
            "network": _metric_status(
                network["network_available"]
            ),
            "cpu_temperature": _metric_status(
                cpu_temp is not None
            ),
            "system_load": _metric_status(load_available),
        },
    }


# =========================================================
# CPU CORE ANALYSIS
# =========================================================

def get_cpu_core_analysis():
    """Analyze individual CPU core usage."""

    physical_cores = psutil.cpu_count(logical=False) or 0
    logical_cores = psutil.cpu_count(logical=True) or 0

    try:
        core_usages = psutil.cpu_percent(
            interval=0.2,
            percpu=True,
        )
    except Exception:
        core_usages = []

    cores = []

    for index, usage in enumerate(core_usages, start=1):

        if usage >= CPU_CRITICAL_LIMIT:
            status = "Critical"
        elif usage >= CPU_WARNING_LIMIT:
            status = "High"
        else:
            status = "Normal"

        cores.append({
            "core": f"Core {index}",
            "core_number": index,
            "usage": safe_round(usage),
            "status": status,
        })

    if core_usages:
        average_usage = sum(core_usages) / len(core_usages)
        highest_usage = max(core_usages)
        lowest_usage = min(core_usages)

        busiest_index = core_usages.index(highest_usage)
        busiest_core = f"Core {busiest_index + 1}"

    else:
        average_usage = 0
        highest_usage = 0
        lowest_usage = 0
        busiest_core = "Unavailable"

    return {
        "physical_cores": physical_cores,
        "logical_cores": logical_cores,
        "cores": cores,
        "average_usage": safe_round(average_usage),
        "highest_usage": safe_round(highest_usage),
        "lowest_usage": safe_round(lowest_usage),
        "busiest_core": busiest_core,
    }


# =========================================================
# RAM INTELLIGENCE
# =========================================================

def get_ram_intelligence():
    """Analyze physical RAM and virtual memory."""

    try:
        ram = psutil.virtual_memory()
        swap = psutil.swap_memory()
    except Exception:
        return {}

    total = ram.total
    used = ram.used
    available = ram.available
    free = ram.free

    usage_percent = safe_round(ram.percent)

    available_percent = (
        safe_round((available / total) * 100)
        if total > 0 else 0
    )

    used_percent = (
        safe_round((used / total) * 100)
        if total > 0 else 0
    )

    if usage_percent >= RAM_CRITICAL_LIMIT:
        health_status = "Critical"
        health_message = "Memory resources are critically low."

    elif usage_percent >= RAM_WARNING_LIMIT:
        health_status = "High"
        health_message = (
            "Memory usage is high. Monitor active applications."
        )

    else:
        health_status = "Normal"
        health_message = "RAM usage is within the normal range."

    if available_percent <= 5:
        memory_pressure = "Very High"
        pressure_message = (
            "Very little physical memory is available."
        )

    elif available_percent <= 10:
        memory_pressure = "High"
        pressure_message = "Available memory is low."

    elif available_percent <= 20:
        memory_pressure = "Moderate"
        pressure_message = (
            "Memory availability should be monitored."
        )

    else:
        memory_pressure = "Low"
        pressure_message = (
            "Sufficient memory is currently available."
        )

    swap_total = swap.total
    swap_used = swap.used
    swap_free = swap.free
    swap_percent = safe_round(swap.percent)

    if swap_percent >= 80 and swap_total > 0:
        swap_status = "High"
    elif swap_percent >= 50 and swap_total > 0:
        swap_status = "Moderate"
    else:
        swap_status = "Normal"

    return {
        "total_gb": bytes_to_gb(total),
        "used_gb": bytes_to_gb(used),
        "available_gb": bytes_to_gb(available),
        "free_gb": bytes_to_gb(free),

        "usage_percent": usage_percent,
        "used_percent": used_percent,
        "available_percent": available_percent,

        "health_status": health_status,
        "health_message": health_message,

        "memory_pressure": memory_pressure,
        "pressure_message": pressure_message,

        "swap_total_gb": bytes_to_gb(swap_total),
        "swap_used_gb": bytes_to_gb(swap_used),
        "swap_free_gb": bytes_to_gb(swap_free),
        "swap_percent": swap_percent,
        "swap_status": swap_status,
    }


# =========================================================
# STORAGE INTELLIGENCE
# =========================================================

def get_storage_intelligence():
    """Analyze accessible disk partitions."""

    drives = []
    seen_mountpoints = set()

    system_drive = os.path.normcase(
        os.path.abspath(get_system_disk())
    )

    total_capacity = 0
    total_used = 0
    total_free = 0

    try:
        partitions = psutil.disk_partitions(all=False)
    except Exception:
        partitions = []

    for partition in partitions:

        mountpoint = partition.mountpoint

        if not mountpoint:
            continue

        normalized_mountpoint = os.path.normcase(
            os.path.abspath(mountpoint)
        )

        if normalized_mountpoint in seen_mountpoints:
            continue

        seen_mountpoints.add(normalized_mountpoint)

        try:
            usage = psutil.disk_usage(mountpoint)

        except (
            PermissionError,
            OSError,
            psutil.Error,
        ):
            continue

        except Exception:
            continue

        capacity = usage.total
        used = usage.used
        free = usage.free
        usage_percent = safe_round(usage.percent)

        if usage_percent >= DISK_CRITICAL_LIMIT:
            health_status = "Critical"
            health_message = "Storage space is critically low."

        elif usage_percent >= DISK_WARNING_LIMIT:
            health_status = "High"
            health_message = "Storage space is running low."

        elif usage_percent >= 80:
            health_status = "Warning"
            health_message = "Storage utilization is elevated."

        else:
            health_status = "Healthy"
            health_message = (
                "Sufficient storage space is available."
            )

        is_system_drive = (
            normalized_mountpoint == system_drive
        )

        drives.append({
            "drive": mountpoint,
            "mountpoint": mountpoint,
            "file_system": partition.fstype or "Unknown",

            "total_gb": bytes_to_gb(capacity),
            "used_gb": bytes_to_gb(used),
            "free_gb": bytes_to_gb(free),

            "usage_percent": usage_percent,
            "free_percent": safe_round(100 - usage_percent),

            "health_status": health_status,
            "health_message": health_message,

            "is_system_drive": is_system_drive,
        })

        total_capacity += capacity
        total_used += used
        total_free += free

    # System drive first, followed by other drives.
    drives.sort(
        key=lambda item: (
            not item["is_system_drive"],
            item["drive"].lower(),
        )
    )

    overall_usage = (
        safe_round((total_used / total_capacity) * 100)
        if total_capacity > 0 else 0
    )

    if total_capacity <= 0:
        overall_status = "Unavailable"
        overall_message = (
            "No accessible storage drives were found."
        )

    elif overall_usage >= DISK_CRITICAL_LIMIT:
        overall_status = "Critical"
        overall_message = (
            "Overall storage capacity is critically low."
        )

    elif overall_usage >= DISK_WARNING_LIMIT:
        overall_status = "High"
        overall_message = (
            "Overall storage utilization is high."
        )

    elif overall_usage >= 80:
        overall_status = "Warning"
        overall_message = (
            "Overall storage utilization should be monitored."
        )

    else:
        overall_status = "Healthy"
        overall_message = (
            "Overall storage utilization is within a healthy range."
        )

    return {
        "drives": drives,
        "drive_count": len(drives),

        "total_capacity_gb": bytes_to_gb(total_capacity),
        "total_used_gb": bytes_to_gb(total_used),
        "total_free_gb": bytes_to_gb(total_free),

        "overall_usage_percent": overall_usage,
        "overall_status": overall_status,
        "overall_message": overall_message,
    }
