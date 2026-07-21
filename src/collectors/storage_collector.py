import logging
from typing import Dict, Any, List
import pyodbc
from src.collectors.base_collector import BaseCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class StorageCollector(BaseCollector):
    """Collects storage/volume information and SQL Server database file sizes."""
    
    def __init__(self, config_loader: Any):
        super().__init__("storage", config_loader)
        
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        logger.info("Collecting storage utilization metrics...")
        
        # 1. Volume Stats
        vol_query = self.config_loader.get_query("storage", "volume_stats_query")
        vol_rows = self._execute_query(conn, vol_query)
        
        volumes = []
        for row in vol_rows:
            total = row.get("total_volume_mb", 0) or 0
            free = row.get("free_volume_mb", 0) or 0
            used = total - free
            used_pct = round((used / total * 100.0) if total > 0 else 0.0, 2)
            
            volumes.append({
                "mount_point": row.get("volume_mount_point", ""),
                "volume_name": row.get("volume_name", ""),
                "total_mb": total,
                "free_mb": free,
                "used_mb": used,
                "free_pct": float(row.get("free_volume_pct", 0.0) or 0.0),
                "used_pct": used_pct
            })
            
        # 2. Database Files Info
        files_query = self.config_loader.get_query("storage", "database_files_query")
        files_rows = self._execute_query(conn, files_query)
        
        db_files = []
        for row in files_rows:
            db_files.append({
                "database_name": row.get("database_name", ""),
                "file_logical_name": row.get("file_logical_name", ""),
                "file_type": row.get("file_type", ""),
                "physical_path": row.get("physical_path", ""),
                "size_mb": row.get("size_mb", 0),
                "max_size_mb": row.get("max_size_mb", 0)
            })
            
        return {
            "volumes": volumes,
            "db_files": db_files
        }
