"""
src/collectors/server_collector.py

Windows-native host hardware and OS collector.

Retrieves the following metrics entirely from built-in Python
stdlib and Windows APIs (no third-party packages required):

  • Server name            – socket.gethostname()
  • OS version             – HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion
  • CPU model              – HKLM\\HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0
  • Physical CPU sockets   – PowerShell / WMI Win32_Processor
  • Logical CPU count      – os.cpu_count()
  • Installed RAM          – ctypes kernel32.GlobalMemoryStatusEx
  • Available RAM          – ctypes kernel32.GlobalMemoryStatusEx
  • Fixed drives           – os.listdrives() + kernel32.GetDriveTypeW + shutil.disk_usage()
  • Network (FQDN) name    – socket.getfqdn()
  • SQL Server instances   – HKLM\\SOFTWARE\\Microsoft\\Microsoft SQL Server\\Instance Names\\SQL
                             (falls back to Wow6432Node key for 32-bit installs)

Returns a frozen :class:`~src.models.server_info.ServerInfo` dataclass.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import os
import shutil
import socket
import subprocess
import winreg
from typing import List, Optional

from src.models.server_info import DriveInfo, ServerInfo

logger = logging.getLogger("SQLResourceAnalyzer")

# Windows GetDriveTypeW constants
_DRIVE_FIXED = 3        # Ordinary hard-disk / SSD
_DRIVE_REMOVABLE = 2
_DRIVE_REMOTE = 4       # Network share
_DRIVE_CDROM = 5
_DRIVE_RAMDISK = 6
_DRIVE_UNKNOWN = 0
_DRIVE_NO_ROOT_DIR = 1


class _MEMORYSTATUSEX(ctypes.Structure):
    """Maps to Windows MEMORYSTATUSEX struct (kernel32.GlobalMemoryStatusEx)."""
    _fields_ = [
        ("dwLength",                ctypes.wintypes.DWORD),
        ("dwMemoryLoad",            ctypes.wintypes.DWORD),
        ("ullTotalPhys",            ctypes.c_uint64),
        ("ullAvailPhys",            ctypes.c_uint64),
        ("ullTotalPageFile",        ctypes.c_uint64),
        ("ullAvailPageFile",        ctypes.c_uint64),
        ("ullTotalVirtual",         ctypes.c_uint64),
        ("ullAvailVirtual",         ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class WindowsServerCollector:
    """
    Collects host-level hardware, OS, and SQL Server inventory from a
    **local** Windows machine using only stdlib APIs.

    Usage::

        collector = WindowsServerCollector()
        info: ServerInfo = collector.collect()
        print(info)
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def collect(self) -> ServerInfo:
        """
        Runs all individual collection methods and returns a populated,
        immutable :class:`~src.models.server_info.ServerInfo` dataclass.

        Each sub-collector is wrapped in its own try/except so a failure
        in one area does not prevent the rest of the data from being
        gathered.
        """
        logger.info("Starting Windows host collection...")

        server_name   = self._get_server_name()
        network_name  = self._get_network_name()
        os_version    = self._get_os_version()
        cpu_model     = self._get_cpu_model()
        physical_cpus = self._get_physical_cpu_count()
        logical_cpus  = self._get_logical_cpu_count()
        installed_ram, available_ram = self._get_memory()
        drives        = self._get_drives()
        sql_instances = self._get_sql_instances()

        info = ServerInfo(
            server_name=server_name,
            network_name=network_name,
            os_version=os_version,
            cpu_model=cpu_model,
            physical_cpus=physical_cpus,
            logical_cpus=logical_cpus,
            installed_ram_bytes=installed_ram,
            available_ram_bytes=available_ram,
            drives=drives,
            sql_instances=sql_instances,
        )

        logger.info("Host collection complete for '%s'.", server_name)
        return info

    # ------------------------------------------------------------------
    # Private collectors – each returns a safe default on failure
    # ------------------------------------------------------------------

    def _get_server_name(self) -> str:
        """Short NetBIOS / DNS hostname."""
        try:
            name = socket.gethostname()
            logger.debug("Server name: %s", name)
            return name
        except Exception as exc:
            logger.warning("Could not retrieve server name: %s", exc)
            return "UNKNOWN"

    def _get_network_name(self) -> str:
        """Fully-qualified domain name (FQDN) of the local host."""
        try:
            fqdn = socket.getfqdn()
            logger.debug("Network name (FQDN): %s", fqdn)
            return fqdn
        except Exception as exc:
            logger.warning("Could not retrieve network name: %s", exc)
            return self._get_server_name()

    def _get_os_version(self) -> str:
        """
        Reads OS product name, display version, and build number from the
        Windows registry.  Example result:
        ``"Windows Server 2022 Datacenter 22H2 Build 20348"``
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            )
            try:
                product_name = winreg.QueryValueEx(key, "ProductName")[0]
            except OSError:
                product_name = "Windows"

            try:
                display_version = winreg.QueryValueEx(key, "DisplayVersion")[0]
            except OSError:
                # Older Windows Server builds may not have DisplayVersion
                try:
                    display_version = winreg.QueryValueEx(key, "ReleaseId")[0]
                except OSError:
                    display_version = ""

            try:
                build = winreg.QueryValueEx(key, "CurrentBuild")[0]
            except OSError:
                build = ""

            winreg.CloseKey(key)

            parts = [product_name]
            if display_version:
                parts.append(display_version)
            if build:
                parts.append(f"Build {build}")

            version_str = " ".join(parts)
            logger.debug("OS version: %s", version_str)
            return version_str

        except Exception as exc:
            logger.warning("Could not retrieve OS version: %s", exc)
            return "Unknown OS"

    def _get_cpu_model(self) -> str:
        """
        Reads CPU model string from the Windows registry.
        Example: ``"Intel(R) Xeon(R) Gold 6154 CPU @ 3.00GHz"``
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            model = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
            winreg.CloseKey(key)
            logger.debug("CPU model: %s", model)
            return model
        except Exception as exc:
            logger.warning("Could not retrieve CPU model: %s", exc)
            return "Unknown CPU"

    def _get_physical_cpu_count(self) -> int:
        """
        Queries the number of distinct physical processor sockets via
        PowerShell + WMI (``Win32_Processor``).  Falls back to ``1`` on
        any error.
        """
        try:
            result = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "(Get-CimInstance Win32_Processor | Measure-Object).Count",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0:
                count = int(result.stdout.strip())
                logger.debug("Physical CPU sockets: %d", count)
                return count
            logger.warning(
                "PowerShell Win32_Processor query failed (rc=%d): %s",
                result.returncode, result.stderr.strip(),
            )
        except Exception as exc:
            logger.warning("Could not retrieve physical CPU count: %s", exc)

        # Fallback: every unique value in HKLM\...\CentralProcessor indicates
        # one physical processor.
        return self._get_physical_cpu_count_from_registry()

    def _get_physical_cpu_count_from_registry(self) -> int:
        """
        Registry fallback: counts sub-keys under
        ``HKLM\\HARDWARE\\DESCRIPTION\\System\\CentralProcessor``.
        Each sub-key is a logical processor; this is not the socket count
        but it is better than returning 0.
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor",
            )
            count = winreg.QueryInfoKey(key)[0]  # number of sub-keys
            winreg.CloseKey(key)
            # Heuristic: if logical count known, deduce sockets.
            # Otherwise just return the raw count (≥1).
            return max(1, count)
        except Exception:
            return 1

    def _get_logical_cpu_count(self) -> int:
        """Total logical CPU count from ``os.cpu_count()``."""
        count = os.cpu_count() or 1
        logger.debug("Logical CPUs: %d", count)
        return count

    def _get_memory(self) -> tuple[int, int]:
        """
        Returns ``(installed_bytes, available_bytes)`` using the Win32
        ``GlobalMemoryStatusEx`` API for byte-accurate readings.
        """
        try:
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            success = ctypes.windll.kernel32.GlobalMemoryStatusEx(
                ctypes.byref(stat)
            )
            if not success:
                raise OSError(
                    f"GlobalMemoryStatusEx failed "
                    f"(error {ctypes.windll.kernel32.GetLastError()})"
                )
            logger.debug(
                "RAM – installed: %d bytes, available: %d bytes",
                stat.ullTotalPhys, stat.ullAvailPhys,
            )
            return int(stat.ullTotalPhys), int(stat.ullAvailPhys)
        except Exception as exc:
            logger.warning("Could not retrieve memory info: %s", exc)
            return 0, 0

    def _get_drives(self) -> List[DriveInfo]:
        """
        Enumerates all fixed (local non-removable) drives using
        ``os.listdrives()`` + ``kernel32.GetDriveTypeW``, then reads
        capacity and free space with ``shutil.disk_usage()``.

        Network shares, CD-ROM drives, and removable media are excluded.
        """
        drives: List[DriveInfo] = []
        try:
            all_drives = os.listdrives()
        except AttributeError:
            # Python < 3.12 fallback: scan A–Z
            all_drives = [
                f"{letter}:\\"
                for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if os.path.exists(f"{letter}:\\")
            ]

        for drive_root in all_drives:
            try:
                drive_type = ctypes.windll.kernel32.GetDriveTypeW(drive_root)
                if drive_type != _DRIVE_FIXED:
                    logger.debug(
                        "Skipping drive %s (type=%d)", drive_root, drive_type
                    )
                    continue

                usage = shutil.disk_usage(drive_root)
                # Normalise to uppercase letter form, e.g. "C:\"
                letter = drive_root.upper()

                drive_info = DriveInfo(
                    drive_letter=letter,
                    capacity_bytes=usage.total,
                    free_space_bytes=usage.free,
                )
                drives.append(drive_info)
                logger.debug(
                    "Drive %s – total: %d B, free: %d B",
                    letter, usage.total, usage.free,
                )
            except Exception as exc:
                logger.warning(
                    "Could not read drive info for '%s': %s", drive_root, exc
                )

        return drives

    def _get_sql_instances(self) -> List[str]:
        """
        Reads installed SQL Server instance names from the Windows registry.

        Checks both the native (64-bit) registry hive and the Wow6432Node
        hive (used by 32-bit SQL Server installs on 64-bit Windows).

        Returns a sorted, deduplicated list of instance names, e.g.::

            ["MSSQLSERVER", "NAMED1"]

        Returns an empty list if no SQL Server is installed.
        """
        registry_paths = [
            r"SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL",
            r"SOFTWARE\Wow6432Node\Microsoft\Microsoft SQL Server\Instance Names\SQL",
        ]
        found: set[str] = set()

        for reg_path in registry_paths:
            try:
                key = winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    reg_path,
                    access=winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
                )
                idx = 0
                while True:
                    try:
                        name, _value, _type = winreg.EnumValue(key, idx)
                        found.add(name.upper())
                        idx += 1
                    except OSError:
                        break
                winreg.CloseKey(key)
            except FileNotFoundError:
                # Key does not exist — SQL Server not installed (for this hive)
                pass
            except PermissionError as exc:
                logger.warning(
                    "Permission denied reading SQL instance registry key '%s': %s",
                    reg_path, exc,
                )
            except Exception as exc:
                logger.warning(
                    "Unexpected error reading SQL instance registry key '%s': %s",
                    reg_path, exc,
                )

        instances = sorted(found)
        if instances:
            logger.debug("SQL Server instances found: %s", instances)
        else:
            logger.debug("No SQL Server instances found on this host.")

        return instances
