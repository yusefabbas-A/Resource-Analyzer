import logging
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List
import pyodbc

from src.config_loader import ConfigLoader
from src.connection_manager import ConnectionManager
from src.collectors.cpu_collector import CPUCollector
from src.collectors.ram_collector import RAMCollector
from src.collectors.storage_collector import StorageCollector
from src.collectors.sql_collector import SQLCollector
from src.collectors.unused_objects_collector import UnusedObjectsCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class CollectorManager:
    """Orchestrates concurrent execution of metric collectors across multiple servers."""
    
    def __init__(self, config_loader: ConfigLoader):
        self.config_loader = config_loader
        self.conn_manager = ConnectionManager(
            global_timeout=config_loader.global_settings.get("timeout_seconds", 30)
        )
        # Register collector plugins
        self.collectors = [
            CPUCollector(config_loader),
            RAMCollector(config_loader),
            StorageCollector(config_loader),
            SQLCollector(config_loader),
            UnusedObjectsCollector(config_loader)
        ]
        
    def scan_all(self) -> Dict[str, Any]:
        """Scans all configured servers in parallel and returns aggregated results."""
        servers = self.config_loader.servers
        max_workers = self.config_loader.global_settings.get("max_workers", 4)
        
        logger.info("Starting scan for %d servers with %d threads...", len(servers), max_workers)
        start_time = time.time()
        
        results: Dict[str, Any] = {
            "scan_metadata": {
                "timestamp": datetime.now().isoformat(),
                "duration_seconds": 0.0,
                "server_count": len(servers)
            },
            "servers": {}
        }
        
        if not servers:
            return results
            
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_server = {
                executor.submit(self._scan_single_server, server): server["name"]
                for server in servers
            }
            
            for future in as_completed(future_to_server):
                server_name = future_to_server[future]
                try:
                    server_data = future.result()
                    results["servers"][server_name] = server_data
                except Exception as e:
                    logger.error("Unexpected error scanning server '%s': %s", server_name, e)
                    results["servers"][server_name] = {
                        "status": "failed",
                        "error": str(e),
                        "timestamp": datetime.now().isoformat(),
                        "metrics": {}
                    }
                    
        results["scan_metadata"]["duration_seconds"] = round(time.time() - start_time, 2)
        logger.info("Scan completed in %.2f seconds.", results["scan_metadata"]["duration_seconds"])
        return results

    def _scan_single_server(self, server_config: Dict[str, Any]) -> Dict[str, Any]:
        """Scans a single server running all collectors."""
        server_name = server_config["name"]
        logger.info("Scanning server: %s (%s)", server_name, server_config["host"])
        
        server_result = {
            "status": "success",
            "host": server_config["host"],
            "instance": server_config.get("instance", "MSSQLSERVER"),
            "timestamp": datetime.now().isoformat(),
            "error": None,
            "metrics": {}
        }
        
        conn = None
        try:
            conn = self.conn_manager.get_connection(server_config)
            
            for collector in self.collectors:
                try:
                    logger.debug("Running collector '%s' on '%s'", collector.name, server_name)
                    collector_start = time.time()
                    metrics = collector.collect(conn)
                    duration = time.time() - collector_start
                    
                    server_result["metrics"][collector.name] = {
                        "status": "success",
                        "duration_sec": round(duration, 3),
                        "data": metrics,
                        "error": None
                    }
                except Exception as e:
                    logger.error("Collector '%s' failed on '%s': %s", collector.name, server_name, e)
                    server_result["metrics"][collector.name] = {
                        "status": "failed",
                        "duration_sec": 0.0,
                        "data": {},
                        "error": str(e)
                    }
                    
        except Exception as e:
            logger.error("Connection failed for server '%s': %s", server_name, e)
            server_result["status"] = "failed"
            server_result["error"] = str(e)
        finally:
            if conn:
                try:
                    conn.close()
                    logger.debug("Closed connection to server '%s'", server_name)
                except Exception as e:
                    logger.error("Error closing connection for server '%s': %s", server_name, e)
                    
        return server_result
