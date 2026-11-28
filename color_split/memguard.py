# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the split from taking the whole machine's memory.

The split runs inside OrcaSlicer's process, so it cannot be given a memory limit of its own.
Steps whose arrays grow with the paint detail ask ``ensure`` first: when the next allocation
would leave less than ``RESERVE`` of the system's memory free, the split stops with a clear
message while OrcaSlicer and the rest of the system still have room, instead of failing deep
inside NumPy after the system has started paging.
"""
from __future__ import annotations

import ctypes
import logging
import os
import sys

log = logging.getLogger("color_split")

RESERVE_SHARE = 0.10  # of physical memory always left to the system
RESERVE_MIN = 2 * 2**30  # bytes, at least


class MemoryBudgetError(ValueError):
    """The next step would need more memory than the system has free; nothing was written."""


def _windows() -> tuple[int, int] | None:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return int(status.ullAvailPhys), int(status.ullTotalPhys)


def _posix() -> tuple[int, int] | None:
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            info = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
        return info["MemAvailable"], info["MemTotal"]
    except (OSError, KeyError, ValueError, IndexError):
        pass
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        return os.sysconf("SC_AVPHYS_PAGES") * page, os.sysconf("SC_PHYS_PAGES") * page
    except (ValueError, OSError, AttributeError):
        return None


def memory() -> tuple[int, int] | None:
    """(available, total) physical memory in bytes, or None where it cannot be read."""
    try:
        return _windows() if sys.platform == "win32" else _posix()
    except Exception:  # noqa: BLE001 - no reading: no guard, the split runs as before
        return None


def ensure(nbytes: float, what: str) -> None:
    """Raise ``MemoryBudgetError`` if allocating ``nbytes`` more would leave the system short."""
    status = memory()
    if status is None:
        return
    available, total = status
    reserve = max(RESERVE_MIN, RESERVE_SHARE * total)
    if nbytes > available - reserve:
        raise MemoryBudgetError(
            f"{what} would need about {nbytes / 2**30:.1f} GB more memory, but only "
            f"{max(available - reserve, 0) / 2**30:.1f} GB can be spared "
            f"({available / 2**30:.1f} GB free of {total / 2**30:.1f} GB); nothing was written")


def gb(nbytes: float) -> str:
    return f"{nbytes / 2**30:.2f} GB"


def used() -> int | None:
    """This process's committed memory in bytes (Windows) or resident size, None if unknown."""
    try:
        if sys.platform == "win32":
            class PMC(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                    (n, ctypes.c_size_t) for n in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            counters = PMC()
            counters.cb = ctypes.sizeof(counters)
            # private handles: argtypes set here must not change ctypes.windll for other plugins
            k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return int(counters.PagefileUsage)
            return None
        with open("/proc/self/statm", encoding="ascii") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except Exception:  # noqa: BLE001 - diagnostics only
        return None
