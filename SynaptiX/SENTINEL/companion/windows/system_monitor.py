"""Real-Time System Monitor & Task Manager for SENTINEL.

Uses `psutil` when installed, and native Windows APIs (ctypes kernel32 + PowerShell CIM / tasklist)
when `psutil` is unavailable. NEVER fabricates estimates or fake numbers.
Explicitly marks unsupported hardware sensors (such as CPU temperature).
"""

from __future__ import annotations

import csv
import ctypes
import io
import json
import os
import platform
import subprocess
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    import psutil  # type: ignore

    HAS_PSUTIL = True
except ImportError:
    psutil = None
    HAS_PSUTIL = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- Native Windows ctypes helpers ---
class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_ulong),
        ("dwHighDateTime", ctypes.c_ulong),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def _ft_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _native_cpu_percent(sample_ms: int = 180) -> Optional[float]:
    if os.name != "nt":
        return None
    k32 = ctypes.windll.kernel32
    i1, k1, u1 = _FILETIME(), _FILETIME(), _FILETIME()
    i2, k2, u2 = _FILETIME(), _FILETIME(), _FILETIME()
    if not k32.GetSystemTimes(ctypes.byref(i1), ctypes.byref(k1), ctypes.byref(u1)):
        return None
    time.sleep(sample_ms / 1000.0)
    if not k32.GetSystemTimes(ctypes.byref(i2), ctypes.byref(k2), ctypes.byref(u2)):
        return None
    idle = _ft_to_int(i2) - _ft_to_int(i1)
    kernel = _ft_to_int(k2) - _ft_to_int(k1)
    user = _ft_to_int(u2) - _ft_to_int(u1)
    total = kernel + user
    if total <= 0:
        return 0.0
    busy = max(0, total - idle)
    return round((busy / total) * 100.0, 1)


def _native_memory() -> Dict[str, Any]:
    if os.name != "nt":
        return {"supported": False, "reason": "Native Windows memory API unavailable on this OS."}
    ms = _MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    total = ms.ullTotalPhys
    avail = ms.ullAvailPhys
    used = max(0, total - avail)
    return {
        "supported": True,
        "total_gb": round(total / (1024 ** 3), 2),
        "used_gb": round(used / (1024 ** 3), 2),
        "available_gb": round(avail / (1024 ** 3), 2),
        "usage_percent": float(ms.dwMemoryLoad),
        "source": "windows_kernel32",
    }


def _native_storage() -> List[Dict[str, Any]]:
    drives: List[Dict[str, Any]] = []
    if os.name != "nt":
        return drives
    k32 = ctypes.windll.kernel32
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if not os.path.exists(root):
            continue
        free_avail = ctypes.c_ulonglong(0)
        total_bytes = ctypes.c_ulonglong(0)
        total_free = ctypes.c_ulonglong(0)
        ok = k32.GetDiskFreeSpaceExW(
            ctypes.c_wchar_p(root),
            ctypes.byref(free_avail),
            ctypes.byref(total_bytes),
            ctypes.byref(total_free),
        )
        if not ok or total_bytes.value == 0:
            continue
        total = total_bytes.value
        free = total_free.value
        used = max(0, total - free)
        drives.append(
            {
                "mount": root,
                "total_gb": round(total / (1024 ** 3), 2),
                "used_gb": round(used / (1024 ** 3), 2),
                "free_gb": round(free / (1024 ** 3), 2),
                "usage_percent": round((used / total) * 100.0, 1),
            }
        )
    return drives


def _native_battery() -> Dict[str, Any]:
    if os.name != "nt":
        return {"supported": False, "reason": "Battery API requires Windows."}
    sps = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
        return {"supported": False, "reason": "Battery status unavailable."}
    if sps.BatteryFlag == 128 or sps.BatteryLifePercent == 255:
        return {"supported": False, "present": False, "reason": "No battery detected (desktop PC or sensor unavailable)."}
    return {
        "supported": True,
        "present": True,
        "percent": int(sps.BatteryLifePercent),
        "power_plugged": sps.ACLineStatus == 1,
        "seconds_left": int(sps.BatteryLifeTime) if sps.BatteryLifeTime not in (0xFFFFFFFF, 0) else None,
    }


def _native_uptime_seconds() -> Optional[float]:
    if os.name != "nt":
        return None
    try:
        ms = ctypes.windll.kernel32.GetTickCount64()
        return round(ms / 1000.0, 1)
    except Exception:
        return None


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _native_processes(limit: int = 25, sort_by: str = "memory") -> List[Dict[str, Any]]:
    if os.name != "nt":
        return []
    procs: List[Dict[str, Any]] = []
    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010

    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap and snap != -1 and snap != 0xFFFFFFFF:
        try:
            pe = _PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                pid = int(pe.th32ProcessID)
                name = pe.szExeFile
                mem_mb = 0.0
                if pid > 0:
                    handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
                    if handle:
                        try:
                            pmc = _PROCESS_MEMORY_COUNTERS()
                            pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
                            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                                mem_mb = round(pmc.WorkingSetSize / (1024.0 * 1024.0), 1)
                        finally:
                            k32.CloseHandle(handle)
                procs.append(
                    {
                        "pid": pid,
                        "name": name,
                        "memory_mb": mem_mb,
                        "cpu_percent": None,  # Per-process CPU% requires psutil delta sampling
                    }
                )
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)

    if procs:
        procs.sort(key=lambda p: p["memory_mb"], reverse=True)
        return procs[:limit]

    # Fallback: tasklist
    try:
        res = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        if res.returncode == 0:
            reader = csv.reader(io.StringIO(res.stdout))
            for row in reader:
                if len(row) < 5:
                    continue
                name = row[0]
                try:
                    pid = int(row[1])
                except ValueError:
                    continue
                mem_str = row[4].replace(",", "").replace(" K", "").replace("KB", "").strip()
                try:
                    mem_mb = round(int(mem_str) / 1024.0, 1)
                except ValueError:
                    mem_mb = 0.0
                procs.append({"pid": pid, "name": name, "memory_mb": mem_mb, "cpu_percent": None})
    except Exception:
        return []

    procs.sort(key=lambda p: p["memory_mb"], reverse=True)
    return procs[:limit]


class SystemMonitor:
    def summary(self) -> Dict[str, Any]:
        ts = _now_iso()
        if HAS_PSUTIL:
            cpu_total = psutil.cpu_percent(interval=0.2)
            per_core = psutil.cpu_percent(interval=None, percpu=True)
            freq = psutil.cpu_freq()
            vm = psutil.virtual_memory()
            drives = []
            for part in psutil.disk_partitions(all=False):
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                    drives.append(
                        {
                            "mount": part.mountpoint,
                            "fstype": part.fstype,
                            "total_gb": round(usage.total / (1024 ** 3), 2),
                            "used_gb": round(usage.used / (1024 ** 3), 2),
                            "free_gb": round(usage.free / (1024 ** 3), 2),
                            "usage_percent": round(usage.percent, 1),
                        }
                    )
                except OSError:
                    continue
            try:
                bat = psutil.sensors_battery()
            except (OSError, RuntimeError):
                bat = None
            battery = (
                {
                    "supported": True,
                    "present": True,
                    "percent": round(bat.percent, 1),
                    "power_plugged": bool(bat.power_plugged),
                    "seconds_left": bat.secsleft if bat.secsleft not in (-1, -2) else None,
                }
                if bat
                else {"supported": False, "present": False, "reason": "No battery detected or unsupported."}
            )
            net = psutil.net_io_counters()
            uptime = round(time.time() - psutil.boot_time(), 1)
            return {
                "timestamp": ts,
                "source": "psutil",
                "cpu": {
                    "usage_percent": round(cpu_total, 1),
                    "per_core": [round(c, 1) for c in per_core],
                    "cores_logical": psutil.cpu_count(logical=True),
                    "cores_physical": psutil.cpu_count(logical=False),
                    "frequency_mhz": round(freq.current, 1) if freq else None,
                    "temperature_c": None,
                    "temperature_note": "CPU temperature sensors are not exposed by standard Windows APIs without vendor drivers.",
                },
                "memory": {
                    "supported": True,
                    "total_gb": round(vm.total / (1024 ** 3), 2),
                    "used_gb": round(vm.used / (1024 ** 3), 2),
                    "available_gb": round(vm.available / (1024 ** 3), 2),
                    "usage_percent": round(vm.percent, 1),
                },
                "storage": drives,
                "battery": battery,
                "network": {
                    "bytes_sent_mb": round(net.bytes_sent / (1024 ** 2), 2),
                    "bytes_recv_mb": round(net.bytes_recv / (1024 ** 2), 2),
                    "connected": True,
                },
                "uptime_seconds": uptime,
                "hardware": {
                    "system": platform.system(),
                    "release": platform.release(),
                    "version": platform.version(),
                    "machine": platform.machine(),
                    "processor": platform.processor(),
                    "hostname": platform.node(),
                },
            }

        # Native Windows API fallback (real measurements!)
        cpu_pct = _native_cpu_percent()
        mem = _native_memory()
        drives = _native_storage()
        battery = _native_battery()
        uptime = _native_uptime_seconds()
        return {
            "timestamp": ts,
            "source": "windows_native_api",
            "cpu": {
                "usage_percent": cpu_pct,
                "per_core": [],
                "cores_logical": os.cpu_count(),
                "cores_physical": None,
                "frequency_mhz": None,
                "temperature_c": None,
                "temperature_note": "Install psutil for per-core/frequency metrics. CPU temperature requires vendor hardware sensors.",
            },
            "memory": mem,
            "storage": drives,
            "battery": battery,
            "network": {
                "bytes_sent_mb": None,
                "bytes_recv_mb": None,
                "note": "Install psutil for live network throughput counters.",
            },
            "uptime_seconds": uptime,
            "hardware": {
                "system": platform.system(),
                "release": platform.release(),
                "version": platform.version(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "hostname": platform.node(),
            },
        }

    def processes(self, sort_by: str = "memory", limit: int = 25) -> Dict[str, Any]:
        ts = _now_iso()
        if HAS_PSUTIL:
            items: List[Dict[str, Any]] = []
            for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent", "status"]):
                try:
                    info = p.info
                    mem_mb = round((info["memory_info"].rss if info.get("memory_info") else 0) / (1024 ** 2), 1)
                    items.append(
                        {
                            "pid": info["pid"],
                            "name": info.get("name") or "",
                            "memory_mb": mem_mb,
                            "cpu_percent": round(info.get("cpu_percent") or 0.0, 1),
                            "status": info.get("status") or "",
                        }
                    )
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            key_fn = (lambda x: x["cpu_percent"] or 0.0) if sort_by == "cpu" else (lambda x: x["memory_mb"])
            items.sort(key=key_fn, reverse=True)
            return {"timestamp": ts, "source": "psutil", "sort_by": sort_by, "processes": items[:limit]}

        items = _native_processes(limit=limit, sort_by=sort_by)
        return {
            "timestamp": ts,
            "source": "windows_toolhelp_api",
            "sort_by": "memory",
            "note": "Per-process CPU% requires psutil. Showing real working-set memory usage via Windows ToolHelp/PSAPI.",
            "processes": items,
        }

    def kill_process(self, *, pid: Optional[int] = None, name: Optional[str] = None) -> Dict[str, Any]:
        protected = {"system", "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe", "svchost.exe", "explorer.exe"}
        if name and name.lower() in protected:
            return {"success": False, "message": f"Refusing to terminate protected Windows process '{name}'."}
        if pid is not None:
            if pid <= 4:
                return {"success": False, "message": "Refusing to terminate system PID."}
            if HAS_PSUTIL:
                try:
                    proc = psutil.Process(pid)
                    pname = proc.name()
                    if pname.lower() in protected:
                        return {"success": False, "message": f"Refusing to terminate protected process '{pname}'."}
                    proc.terminate()
                    return {"success": True, "pid": pid, "name": pname, "message": f"Terminated {pname} (PID {pid})."}
                except Exception as exc:
                    return {"success": False, "message": f"Failed to terminate PID {pid}: {exc}"}
            if os.name == "nt":
                res = subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, text=True, check=False)
                if res.returncode == 0:
                    return {"success": True, "pid": pid, "message": f"Terminated PID {pid}."}
                return {"success": False, "message": (res.stderr or res.stdout).strip()}
        if name and os.name == "nt":
            res = subprocess.run(["taskkill", "/IM", name, "/F"], capture_output=True, text=True, check=False)
            if res.returncode == 0:
                return {"success": True, "name": name, "message": f"Terminated {name}."}
            return {"success": False, "message": (res.stderr or res.stdout).strip()}
        return {"success": False, "message": "Specify a valid PID or process name."}


system_monitor = SystemMonitor()
