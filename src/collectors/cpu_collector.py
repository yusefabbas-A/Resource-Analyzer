import logging
from typing import Dict, Any
import pyodbc
from src.collectors.base_collector import BaseCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class CPUCollector(BaseCollector):
    """Collects CPU metrics including historical utilization from ring buffers."""
    
    def __init__(self, config_loader: Any):
        super().__init__("cpu", config_loader)
        
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        logger.info("Collecting CPU utilization metrics...")
        
        query = self.config_loader.get_query("cpu", "cpu_history_query")
        rows = self._execute_query(conn, query)
        
        if not rows:
            logger.warning("No CPU history found in ring buffers.")
            return {
                "avg_sql_cpu_pct": 0.0,
                "max_sql_cpu_pct": 0.0,
                "avg_system_cpu_pct": 0.0,
                "avg_other_cpu_pct": 0.0,
                "history": []
            }
            
        sql_cpus = [row["sql_cpu_pct"] for row in rows if row["sql_cpu_pct"] is not None]
        system_idles = [row["system_idle_pct"] for row in rows if row["system_idle_pct"] is not None]
        other_cpus = [row["other_cpu_pct"] for row in rows if row["other_cpu_pct"] is not None]
        
        avg_sql_cpu = sum(sql_cpus) / len(sql_cpus) if sql_cpus else 0.0
        max_sql_cpu = max(sql_cpus) if sql_cpus else 0.0
        avg_system_cpu = sum(100 - idle for idle in system_idles) / len(system_idles) if system_idles else 0.0
        avg_other_cpu = sum(other_cpus) / len(other_cpus) if other_cpus else 0.0
        
        return {
            "avg_sql_cpu_pct": round(avg_sql_cpu, 2),
            "max_sql_cpu_pct": round(max_sql_cpu, 2),
            "avg_system_cpu_pct": round(avg_system_cpu, 2),
            "avg_other_cpu_pct": round(avg_other_cpu, 2),
            "history": [
                {
                    "sql_cpu_pct": row["sql_cpu_pct"],
                    "system_cpu_pct": 100 - row["system_idle_pct"],
                    "other_cpu_pct": row["other_cpu_pct"]
                }
                for row in rows
            ]
        }
