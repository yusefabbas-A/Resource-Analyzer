import logging
from typing import Dict, Any, List
import pyodbc
from src.collectors.base_collector import BaseCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class SQLCollector(BaseCollector):
    """Collects SQL Server instance performance statistics, active connections, and session metrics."""
    
    def __init__(self, config_loader: Any):
        super().__init__("sql_instance", config_loader)
        
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        logger.info("Collecting SQL Server instance utilization metrics...")
        
        # 1. Connection Count
        conn_query = self.config_loader.get_query("sql_instance", "connection_count_query")
        conn_rows = self._execute_query(conn, conn_query)
        active_connections = conn_rows[0].get("active_connections", 0) if conn_rows else 0
        
        # 2. Performance Counters
        perf_query = self.config_loader.get_query("sql_instance", "performance_counters_query")
        perf_rows = self._execute_query(conn, perf_query)
        
        counters = {row["counter_name"].strip(): row["cntr_value"] for row in perf_rows}
        
        batch_requests = counters.get("Batch Requests/sec", 0)
        compilations = counters.get("SQL Compilations/sec", 0)
        recompilations = counters.get("SQL Re-Compilations/sec", 0)
        
        # 3. Session Statistics per database
        session_query = self.config_loader.get_query("sql_instance", "session_stats_query")
        session_rows = self._execute_query(conn, session_query)
        
        sessions = []
        for row in session_rows:
            sessions.append({
                "database_name": row.get("database_name", "system"),
                "status": row.get("status", "").strip(),
                "session_count": row.get("session_count", 0),
                "total_cpu_ms": row.get("total_cpu_ms", 0),
                "total_logical_reads": row.get("total_logical_reads", 0)
            })
            
        return {
            "active_connections": active_connections,
            "batch_requests_per_sec": batch_requests,
            "sql_compilations_per_sec": compilations,
            "sql_recompilations_per_sec": recompilations,
            "session_stats": sessions
        }
