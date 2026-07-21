"""
tests/test_server_collector.py

Unit tests for WindowsServerCollector and the ServerInfo / DriveInfo dataclasses.

The tests focus on:
  1. Shape and type correctness of the returned dataclasses.
  2. Derived property calculations (GB conversions, percentages, totals).
  3. Edge-case behaviour (zero memory, empty drive list, no SQL instances).
  4. Fault isolation: a failing sub-collector must not crash the whole run.
  5. Smoke test: run the real collector against the current host and verify
     every field is populated with a sensible value.
"""
from __future__ import annotations

import os
import sys
import unittest
from dataclasses import asdict
from unittest.mock import MagicMock, patch

# Ensure the project root is on sys.path when running directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models.server_info import DriveInfo, ServerInfo
from src.collectors.server_collector import WindowsServerCollector


# ─────────────────────────────────────────────────────────────────────────────
# DriveInfo unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDriveInfo(unittest.TestCase):
    """Tests for DriveInfo dataclass properties."""

    def _drive(self, total: int, free: int) -> DriveInfo:
        return DriveInfo(drive_letter="C:\\", capacity_bytes=total, free_space_bytes=free)

    def test_used_space_bytes(self):
        d = self._drive(1000, 400)
        self.assertEqual(d.used_space_bytes, 600)

    def test_capacity_gb(self):
        d = self._drive(1024 ** 3, 0)
        self.assertAlmostEqual(d.capacity_gb, 1.0)

    def test_free_pct_half(self):
        d = self._drive(200, 100)
        self.assertAlmostEqual(d.free_pct, 50.0)

    def test_used_pct_full(self):
        d = self._drive(200, 0)
        self.assertAlmostEqual(d.used_pct, 100.0)

    def test_free_pct_zero_capacity(self):
        """Drive with zero capacity should not divide by zero."""
        d = self._drive(0, 0)
        self.assertEqual(d.free_pct, 0.0)
        self.assertEqual(d.used_pct, 0.0)

    def test_str_representation(self):
        d = self._drive(100 * 1024 ** 3, 40 * 1024 ** 3)
        text = str(d)
        self.assertIn("C:\\", text)
        self.assertIn("60.0 GB used", text)
        self.assertIn("100.0 GB total", text)

    def test_frozen(self):
        """DriveInfo must be immutable."""
        d = self._drive(100, 50)
        with self.assertRaises((TypeError, AttributeError)):
            d.capacity_bytes = 999  # type: ignore[misc]

    def test_to_dict_via_asdict(self):
        d = self._drive(500, 200)
        result = asdict(d)
        self.assertEqual(result["drive_letter"], "C:\\")
        self.assertEqual(result["capacity_bytes"], 500)
        self.assertEqual(result["free_space_bytes"], 200)


# ─────────────────────────────────────────────────────────────────────────────
# ServerInfo unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestServerInfo(unittest.TestCase):
    """Tests for ServerInfo dataclass properties and helpers."""

    def _make(self, **overrides) -> ServerInfo:
        defaults = dict(
            server_name="TESTSERVER",
            network_name="testserver.corp.local",
            os_version="Windows Server 2022 Datacenter 22H2 Build 20348",
            cpu_model="Intel(R) Xeon(R) Gold 6154",
            physical_cpus=2,
            logical_cpus=36,
            installed_ram_bytes=64 * 1024 ** 3,       # 64 GB
            available_ram_bytes=16 * 1024 ** 3,        # 16 GB free
            drives=[
                DriveInfo("C:\\", 500 * 1024 ** 3, 200 * 1024 ** 3),
                DriveInfo("D:\\", 2000 * 1024 ** 3, 800 * 1024 ** 3),
            ],
            sql_instances=["MSSQLSERVER", "REPORTING"],
        )
        defaults.update(overrides)
        return ServerInfo(**defaults)

    def test_installed_ram_gb(self):
        info = self._make()
        self.assertAlmostEqual(info.installed_ram_gb, 64.0)

    def test_available_ram_gb(self):
        info = self._make()
        self.assertAlmostEqual(info.available_ram_gb, 16.0)

    def test_used_ram_gb(self):
        info = self._make()
        self.assertAlmostEqual(info.used_ram_gb, 48.0)

    def test_ram_used_pct(self):
        info = self._make()
        self.assertAlmostEqual(info.ram_used_pct, 75.0)

    def test_ram_used_pct_zero_installed(self):
        """Zero installed RAM must not cause a ZeroDivisionError."""
        info = self._make(installed_ram_bytes=0, available_ram_bytes=0)
        self.assertEqual(info.ram_used_pct, 0.0)

    def test_total_storage_gb(self):
        info = self._make()
        self.assertAlmostEqual(info.total_storage_gb, 2500.0)

    def test_total_free_storage_gb(self):
        info = self._make()
        self.assertAlmostEqual(info.total_free_storage_gb, 1000.0)

    def test_empty_drives(self):
        info = self._make(drives=[])
        self.assertEqual(info.total_storage_bytes, 0)
        self.assertEqual(info.total_free_storage_bytes, 0)

    def test_no_sql_instances(self):
        info = self._make(sql_instances=[])
        self.assertEqual(info.sql_instances, [])
        self.assertIn("None found", str(info))

    def test_str_contains_key_fields(self):
        info = self._make()
        text = str(info)
        self.assertIn("TESTSERVER", text)
        self.assertIn("Windows Server 2022", text)
        self.assertIn("Intel(R) Xeon", text)
        self.assertIn("MSSQLSERVER", text)
        self.assertIn("REPORTING", text)

    def test_frozen(self):
        info = self._make()
        with self.assertRaises((TypeError, AttributeError)):
            info.server_name = "CHANGED"  # type: ignore[misc]

    def test_to_dict(self):
        info = self._make()
        d = info.to_dict()
        self.assertIsInstance(d, dict)
        self.assertEqual(d["server_name"], "TESTSERVER")
        self.assertIsInstance(d["drives"], list)
        self.assertEqual(len(d["drives"]), 2)


# ─────────────────────────────────────────────────────────────────────────────
# WindowsServerCollector unit tests (mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestWindowsServerCollectorMocked(unittest.TestCase):
    """
    Tests the collector logic with mocked system calls so they run
    on any machine without requiring specific hardware or SQL Server.
    """

    def _build_collector(self) -> WindowsServerCollector:
        return WindowsServerCollector()

    @patch("src.collectors.server_collector.socket.gethostname", return_value="MOCKSERVER")
    @patch("src.collectors.server_collector.socket.getfqdn", return_value="mockserver.lab.local")
    def test_server_and_network_name(self, _fqdn, _host):
        c = self._build_collector()
        self.assertEqual(c._get_server_name(), "MOCKSERVER")
        self.assertEqual(c._get_network_name(), "mockserver.lab.local")

    def test_collect_returns_server_info(self):
        """collect() must always return a ServerInfo instance."""
        c = WindowsServerCollector()
        result = c.collect()
        self.assertIsInstance(result, ServerInfo)

    def test_memory_tuple_types(self):
        """_get_memory() must return (int, int)."""
        c = self._build_collector()
        total, free = c._get_memory()
        self.assertIsInstance(total, int)
        self.assertIsInstance(free, int)
        self.assertGreaterEqual(free, 0)
        self.assertGreaterEqual(total, free)

    def test_get_drives_returns_list_of_drive_info(self):
        """_get_drives() must return a list of DriveInfo instances."""
        c = self._build_collector()
        drives = c._get_drives()
        self.assertIsInstance(drives, list)
        for d in drives:
            self.assertIsInstance(d, DriveInfo)
            self.assertGreater(d.capacity_bytes, 0)
            self.assertGreaterEqual(d.free_space_bytes, 0)
            self.assertLessEqual(d.free_space_bytes, d.capacity_bytes)

    def test_get_logical_cpu_count(self):
        c = self._build_collector()
        count = c._get_logical_cpu_count()
        self.assertIsInstance(count, int)
        self.assertGreater(count, 0)

    def test_get_cpu_model_non_empty(self):
        c = self._build_collector()
        model = c._get_cpu_model()
        self.assertIsInstance(model, str)
        self.assertGreater(len(model), 0)

    def test_get_os_version_non_empty(self):
        c = self._build_collector()
        ver = c._get_os_version()
        self.assertIsInstance(ver, str)
        self.assertGreater(len(ver), 0)

    def test_get_sql_instances_returns_list(self):
        c = self._build_collector()
        instances = c._get_sql_instances()
        self.assertIsInstance(instances, list)

    @patch("src.collectors.server_collector.socket.gethostname", side_effect=OSError("mock failure"))
    def test_server_name_falls_back_on_error(self, _mock):
        """If gethostname() raises, _get_server_name must return 'UNKNOWN'."""
        c = self._build_collector()
        self.assertEqual(c._get_server_name(), "UNKNOWN")

    @patch("src.collectors.server_collector.ctypes.windll")
    def test_memory_falls_back_on_api_failure(self, mock_windll):
        """If GlobalMemoryStatusEx returns 0 (failure), return (0, 0)."""
        mock_windll.kernel32.GlobalMemoryStatusEx.return_value = 0
        mock_windll.kernel32.GetLastError.return_value = 5  # ERROR_ACCESS_DENIED
        c = self._build_collector()
        total, free = c._get_memory()
        self.assertEqual(total, 0)
        self.assertEqual(free, 0)


# ─────────────────────────────────────────────────────────────────────────────
# Live smoke test – runs against the real host
# ─────────────────────────────────────────────────────────────────────────────

class TestWindowsServerCollectorSmoke(unittest.TestCase):
    """
    Smoke test that runs the actual collector on the local host.
    Validates types and basic sanity of every field; does NOT check
    specific values (those differ on every machine).
    """

    @classmethod
    def setUpClass(cls):
        cls.info = WindowsServerCollector().collect()

    def test_server_name_is_string(self):
        self.assertIsInstance(self.info.server_name, str)
        self.assertGreater(len(self.info.server_name), 0)

    def test_network_name_is_string(self):
        self.assertIsInstance(self.info.network_name, str)
        self.assertGreater(len(self.info.network_name), 0)

    def test_os_version_contains_windows(self):
        self.assertIn("Windows", self.info.os_version)

    def test_cpu_model_is_non_empty(self):
        self.assertIsInstance(self.info.cpu_model, str)
        self.assertGreater(len(self.info.cpu_model), 0)

    def test_physical_cpus_at_least_one(self):
        self.assertGreaterEqual(self.info.physical_cpus, 1)

    def test_logical_cpus_at_least_physical(self):
        self.assertGreaterEqual(self.info.logical_cpus, self.info.physical_cpus)

    def test_installed_ram_positive(self):
        self.assertGreater(self.info.installed_ram_bytes, 0)

    def test_available_ram_lte_installed(self):
        self.assertLessEqual(self.info.available_ram_bytes, self.info.installed_ram_bytes)

    def test_at_least_one_drive(self):
        self.assertGreater(len(self.info.drives), 0)

    def test_drive_fields_sane(self):
        for d in self.info.drives:
            with self.subTest(drive=d.drive_letter):
                self.assertGreater(d.capacity_bytes, 0)
                self.assertGreaterEqual(d.free_space_bytes, 0)
                self.assertLessEqual(d.free_space_bytes, d.capacity_bytes)
                self.assertTrue(d.drive_letter.endswith("\\"))
                self.assertGreaterEqual(d.free_pct, 0.0)
                self.assertLessEqual(d.free_pct, 100.0)

    def test_sql_instances_is_list(self):
        self.assertIsInstance(self.info.sql_instances, list)

    def test_to_dict_serialisable(self):
        import json
        d = self.info.to_dict()
        # Must be JSON-serialisable (no custom objects)
        serialised = json.dumps(d)
        self.assertIn(self.info.server_name, serialised)


if __name__ == "__main__":
    unittest.main(verbosity=2)
