"""
src/models/server_info.py

Defines the dataclasses that represent the structured output of the
WindowsServerCollector. All fields are immutable (frozen=True).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class DriveInfo:
    """Represents a single fixed local storage volume."""

    #: Drive letter in the form ``C:\\``
    drive_letter: str

    #: Total capacity of the volume in bytes.
    capacity_bytes: int

    #: Free (available) space on the volume in bytes.
    free_space_bytes: int

    # ------------------------------------------------------------------
    # Convenience properties (computed, not stored)
    # ------------------------------------------------------------------

    @property
    def used_space_bytes(self) -> int:
        """Bytes currently in use on this volume."""
        return self.capacity_bytes - self.free_space_bytes

    @property
    def capacity_gb(self) -> float:
        """Total capacity in gigabytes, rounded to two decimal places."""
        return round(self.capacity_bytes / (1024 ** 3), 2)

    @property
    def free_space_gb(self) -> float:
        """Free space in gigabytes, rounded to two decimal places."""
        return round(self.free_space_bytes / (1024 ** 3), 2)

    @property
    def used_space_gb(self) -> float:
        """Used space in gigabytes, rounded to two decimal places."""
        return round(self.used_space_bytes / (1024 ** 3), 2)

    @property
    def free_pct(self) -> float:
        """Percentage of the volume that is free (0–100)."""
        if self.capacity_bytes == 0:
            return 0.0
        return round(100.0 * self.free_space_bytes / self.capacity_bytes, 2)

    @property
    def used_pct(self) -> float:
        """Percentage of the volume that is used (0–100)."""
        if self.capacity_bytes == 0:
            return 0.0
        return round(100.0 - self.free_pct, 2)

    def __str__(self) -> str:
        return (
            f"Drive {self.drive_letter}  "
            f"{self.used_space_gb:.1f} GB used / {self.capacity_gb:.1f} GB total "
            f"({self.free_pct:.1f}% free)"
        )


@dataclass(frozen=True)
class ServerInfo:
    """
    Represents the consolidated hardware, OS, network, and SQL Server
    profile of a single Windows host.

    All byte-valued fields store raw bytes; use the convenience
    ``*_gb`` properties for human-readable gigabyte values.
    """

    # ── Identity ──────────────────────────────────────────────────────
    #: Short hostname as returned by ``socket.gethostname()``.
    server_name: str

    #: Fully-qualified domain name (or hostname if no FQDN is resolvable).
    network_name: str

    # ── Operating System ──────────────────────────────────────────────
    #: Human-readable OS product string, e.g. "Windows Server 2022 Datacenter 22H2 Build 20348".
    os_version: str

    # ── CPU ───────────────────────────────────────────────────────────
    #: CPU model string as reported by the Windows registry, e.g.
    #: "Intel(R) Xeon(R) Gold 6154 CPU @ 3.00GHz".
    cpu_model: str

    #: Number of physical processor sockets present on the host.
    physical_cpus: int

    #: Total logical processor count (sockets × cores × threads),
    #: equivalent to the value seen in Task Manager.
    logical_cpus: int

    # ── Memory ────────────────────────────────────────────────────────
    #: Total physical RAM installed on the host, in bytes.
    installed_ram_bytes: int

    #: Physical RAM currently available to the OS, in bytes.
    available_ram_bytes: int

    # ── Storage ───────────────────────────────────────────────────────
    #: One :class:`DriveInfo` per fixed local volume (CD-ROMs, network
    #: drives and removable media are excluded).
    drives: List[DriveInfo] = field(default_factory=list)

    # ── SQL Server ────────────────────────────────────────────────────
    #: Names of all SQL Server instances installed on this host
    #: (e.g. ``["MSSQLSERVER", "NAMED1"]``).  Empty list if none found.
    sql_instances: List[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Convenience properties
    # ------------------------------------------------------------------

    @property
    def installed_ram_gb(self) -> float:
        """Total installed RAM in gigabytes."""
        return round(self.installed_ram_bytes / (1024 ** 3), 2)

    @property
    def available_ram_gb(self) -> float:
        """Available RAM in gigabytes."""
        return round(self.available_ram_bytes / (1024 ** 3), 2)

    @property
    def used_ram_bytes(self) -> int:
        """RAM currently consumed by processes and the OS, in bytes."""
        return self.installed_ram_bytes - self.available_ram_bytes

    @property
    def used_ram_gb(self) -> float:
        """RAM currently in use, in gigabytes."""
        return round(self.used_ram_bytes / (1024 ** 3), 2)

    @property
    def ram_used_pct(self) -> float:
        """Percentage of installed RAM that is currently in use (0–100)."""
        if self.installed_ram_bytes == 0:
            return 0.0
        return round(100.0 * self.used_ram_bytes / self.installed_ram_bytes, 2)

    @property
    def total_storage_bytes(self) -> int:
        """Sum of capacity across all fixed drives, in bytes."""
        return sum(d.capacity_bytes for d in self.drives)

    @property
    def total_free_storage_bytes(self) -> int:
        """Sum of free space across all fixed drives, in bytes."""
        return sum(d.free_space_bytes for d in self.drives)

    @property
    def total_storage_gb(self) -> float:
        """Aggregate storage capacity in gigabytes."""
        return round(self.total_storage_bytes / (1024 ** 3), 2)

    @property
    def total_free_storage_gb(self) -> float:
        """Aggregate free storage in gigabytes."""
        return round(self.total_free_storage_bytes / (1024 ** 3), 2)

    def __str__(self) -> str:
        lines = [
            "=" * 60,
            f"Server     : {self.server_name}",
            f"Network    : {self.network_name}",
            f"OS         : {self.os_version}",
            f"CPU        : {self.cpu_model}",
            f"Sockets    : {self.physical_cpus}   Logical CPUs: {self.logical_cpus}",
            f"RAM        : {self.used_ram_gb:.1f} GB used / "
            f"{self.installed_ram_gb:.1f} GB installed "
            f"({self.ram_used_pct:.1f}% used)",
            f"Drives ({len(self.drives)}):",
        ]
        for d in self.drives:
            lines.append(f"  {d}")
        lines.append(
            f"SQL Instances ({len(self.sql_instances)}): "
            + (", ".join(self.sql_instances) if self.sql_instances else "None found")
        )
        lines.append("=" * 60)
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """Serialise to a plain dictionary (JSON-safe values)."""
        return dataclasses.asdict(self)
