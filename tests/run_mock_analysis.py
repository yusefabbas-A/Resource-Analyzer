import os
import sys
import logging
from unittest.mock import MagicMock, patch

# Ensure workspace root is in path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config_loader import ConfigLoader
from src.collector_manager import CollectorManager
from src.analyzers.capacity_analyzer import CapacityAnalyzer
from src.exporters.json_exporter import JSONExporter
from src.exporters.excel_exporter import ExcelExporter
from src.exporters.html_exporter import HTMLExporter

# Setup basic console logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("MockAnalyzerTest")

class MockCursor:
    def __init__(self):
        self.description = []
        self._rows = []

    def execute(self, query, params=None):
        q = query.lower()
        if "ringbuffercpu" in q or "sys.dm_os_ring_buffers" in q:
            self.description = [("sql_cpu_pct", None), ("system_idle_pct", None), ("other_cpu_pct", None)]
            self._rows = [
                (5.0, 93.0, 2.0),
                (6.5, 91.0, 2.5),
                (4.0, 94.0, 2.0),
                (5.5, 92.5, 2.0),
                (8.0, 89.0, 3.0),
                (4.5, 93.5, 2.0)
            ] * 10
        elif "sys.dm_os_sys_memory" in q:
            self.description = [
                ("total_physical_memory_mb", None),
                ("available_physical_memory_mb", None),
                ("used_physical_memory_mb", None),
                ("free_physical_memory_pct", None)
            ]
            self._rows = [(32768, 26214, 6554, 80.0)]
        elif "sys.dm_os_process_memory" in q:
            self.description = [
                ("sql_physical_memory_in_use_mb", None),
                ("sql_large_pages_mb", None),
                ("sql_locked_pages_mb", None),
                ("sql_virtual_address_space_committed_mb", None),
                ("sql_memory_utilization_pct", None)
            ]
            self._rows = [(8192, 0, 0, 10240, 95)]
        elif "sys.dm_os_performance_counters" in q and "buffer manager" in q:
            self.description = [("counter_name", None), ("cntr_value", None)]
            self._rows = [
                ("Page life expectancy", 280),
                ("Buffer cache hit ratio", 9850),
                ("Buffer cache hit ratio base", 10000),
                ("Target Server Memory (KB)", 16384000),
                ("Total Server Memory (KB)", 12288000)
            ]
        elif "sys.dm_os_volume_stats" in q:
            self.description = [
                ("volume_mount_point", None),
                ("volume_name", None),
                ("total_volume_mb", None),
                ("free_volume_mb", None),
                ("free_volume_pct", None)
            ]
            self._rows = [
                ("C:\\", "System", 102400, 35840, 35.0),
                ("D:\\", "SQLData", 512000, 40960, 8.0)
            ]
        elif "sys.master_files" in q:
            self.description = [
                ("database_name", None),
                ("file_logical_name", None),
                ("file_type", None),
                ("physical_path", None),
                ("size_mb", None),
                ("max_size_mb", None)
            ]
            self._rows = [
                ("master", "master", "ROWS", "C:\\SQLData\\master.mdf", 5, -1),
                ("AdventureWorks", "AdventureWorks_Data", "ROWS", "D:\\SQLData\\AdventureWorks.mdf", 85000, 204800),
                ("AdventureWorks", "AdventureWorks_Log", "LOG", "D:\\SQLLogs\\AdventureWorks.ldf", 12000, -1),
                ("SalesDB", "SalesDB_Data", "ROWS", "D:\\SQLData\\SalesDB.mdf", 145000, -1),
                ("SalesDB", "SalesDB_Log", "LOG", "D:\\SQLLogs\\SalesDB.ldf", 34000, -1)
            ]
        elif "sys.dm_exec_connections" in q:
            self.description = [("active_connections", None)]
            self._rows = [(312,)]
        elif "sys.dm_os_performance_counters" in q and "sql statistics" in q:
            self.description = [("counter_name", None), ("cntr_value", None)]
            self._rows = [
                ("Batch Requests/sec", 1520),
                ("SQL Compilations/sec", 450),
                ("SQL Re-Compilations/sec", 12)
            ]
        elif "sys.dm_exec_sessions" in q:
            self.description = [
                ("database_name", None),
                ("status", None),
                ("session_count", None),
                ("total_cpu_ms", None),
                ("total_logical_reads", None)
            ]
            self._rows = [
                ("master", "running", 2, 450, 10200),
                ("AdventureWorks", "running", 14, 23500, 489000),
                ("AdventureWorks", "sleeping", 45, 1200, 89000),
                ("SalesDB", "running", 22, 54000, 1290000),
                ("SalesDB", "sleeping", 110, 3100, 210000)
            ]
        elif "sys.databases" in q:
            self.description = [("name", None)]
            self._rows = [("AdventureWorks",), ("SalesDB",)]
        elif "sys.dm_db_index_usage_stats" in q:
            self.description = [
                ("database_name", None),
                ("table_name", None),
                ("index_name", None),
                ("index_type", None),
                ("writes", None),
                ("reads", None),
                ("size_mb", None)
            ]
            self._rows = [
                ("AdventureWorks", "SalesOrderHeader", "IX_SalesOrderHeader_ShipDate", "NONCLUSTERED", 14500, 0, 420.0),
                ("AdventureWorks", "Product", "IX_Product_ModifiedDate", "NONCLUSTERED", 2400, 0, 12.5),
                ("SalesDB", "Invoices", "IX_Invoices_BillingAddress", "NONCLUSTERED", 540200, 0, 1850.0)
            ]
        elif "sys.tables" in q:
            self.description = [
                ("database_name", None),
                ("table_name", None),
                ("row_count", None),
                ("size_mb", None)
            ]
            self._rows = [
                ("AdventureWorks", "TempAudit_2025", 850000, 240.0),
                ("SalesDB", "ArchiveTransactions_Draft", 14500000, 4100.0)
            ]
        else:
            self.description = []
            self._rows = []
        return self

    def fetchall(self):
        return self._rows

    def close(self):
        pass

def run_mock_pipeline():
    logger.info("Initializing mock SQL connection pipeline...")
    
    # 1. Load config
    config_loader = ConfigLoader(config_path="config/config.toml", queries_path="config/query_templates.toml")
    config_loader.load()
    
    # Force single worker and configure mock servers for testing
    config_loader.config["global"]["max_workers"] = 1
    config_loader.config["servers"] = [
        {"name": "Production-DB-Server", "host": "prod-sql-01", "auth_type": "windows"},
        {"name": "Reporting-DB-Server", "host": "report-sql-02", "auth_type": "sql", "username": "AnalyzerAgent", "password": "DummyPassword"}
    ]
    
    # Define output directory
    output_dir = os.path.abspath("./reports_test")
    os.makedirs(output_dir, exist_ok=True)
    
    # 2. Patch pyodbc connect to return a mock connection
    mock_conn = MagicMock()
    mock_conn.cursor.side_effect = lambda: MockCursor()
    
    # Override connection manager's connect logic
    with patch("pyodbc.connect", return_value=mock_conn), \
         patch("pyodbc.drivers", return_value=["SQL Server"]):
         
        # Run Collection
        manager = CollectorManager(config_loader)
        
        # Override connection manager's connection retrieval inside manager
        # directly just to be 100% safe
        manager.conn_manager.get_connection = MagicMock(return_value=mock_conn)
        
        raw_results = manager.scan_all()
        
        # Run Analysis
        analyzer = CapacityAnalyzer(config_loader.thresholds)
        analyzed_results = analyzer.analyze(raw_results)
        
        # Export Reports
        exporters = [
            JSONExporter(output_dir),
            ExcelExporter(output_dir),
            HTMLExporter(output_dir, template_path="src/exporters/dashboard_template.html")
        ]
        
        logger.info("Writing reports to: %s", output_dir)
        for exporter in exporters:
            report_path = exporter.export(analyzed_results)
            logger.info("Generated report: %s", report_path)
            
        logger.info("Mock analysis pipeline run complete and successful!")

if __name__ == "__main__":
    run_mock_pipeline()
