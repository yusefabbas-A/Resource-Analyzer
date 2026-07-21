import logging
from typing import Dict, Any
import pyodbc
from src.collectors.base_collector import BaseCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class RAMCollector(BaseCollector):
    """Collects system and SQL process RAM utilization, plus Buffer Pool performance metrics."""
    
    def __init__(self, config_loader: Any):
        super().__init__("ram", config_loader)
        
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        logger.info("Collecting RAM utilization metrics...")
        
        # 1. System Memory Info
        sys_mem_query = self.config_loader.get_query("ram", "sys_memory_query")
        sys_mem_rows = self._execute_query(conn, sys_mem_query)
        sys_mem = sys_mem_rows[0] if sys_mem_rows else {}
        
        # 2. Process Memory Info
        proc_mem_query = self.config_loader.get_query("ram", "process_memory_query")
        proc_mem_rows = self._execute_query(conn, proc_mem_query)
        proc_mem = proc_mem_rows[0] if proc_mem_rows else {}
        
        # 3. Performance Counters
        perf_query = self.config_loader.get_query("ram", "performance_counters_query")
        perf_rows = self._execute_query(conn, perf_query)
        
        counters = {row["counter_name"].strip(): row["cntr_value"] for row in perf_rows}
        
        # Parse Page Life Expectancy (PLE)
        ple = counters.get("Page life expectancy", 0)
        
        # Parse Buffer Cache Hit Ratio
        ratio_val = counters.get("Buffer cache hit ratio", 0)
        base_val = counters.get("Buffer cache hit ratio base", 1)
        hit_ratio_pct = (ratio_val / base_val * 100.0) if base_val > 0 else 0.0
        
        # Parse Target and Total Server Memory
        target_memory_kb = counters.get("Target Server Memory (KB)", 0)
        total_memory_kb = counters.get("Total Server Memory (KB)", 0)
        
        return {
            "total_physical_memory_mb": sys_mem.get("total_physical_memory_mb", 0),
            "available_physical_memory_mb": sys_mem.get("available_physical_memory_mb", 0),
            "used_physical_memory_mb": sys_mem.get("used_physical_memory_mb", 0),
            "free_physical_memory_pct": float(sys_mem.get("free_physical_memory_pct", 0.0)),
            
            "sql_physical_memory_in_use_mb": proc_mem.get("sql_physical_memory_in_use_mb", 0),
            "sql_memory_utilization_pct": proc_mem.get("sql_memory_utilization_pct", 0),
            
            "page_life_expectancy_sec": ple,
            "buffer_cache_hit_ratio_pct": round(hit_ratio_pct, 2),
            "target_server_memory_mb": round(target_memory_kb / 1024, 2),
            "total_server_memory_mb": round(total_memory_kb / 1024, 2)
        }
