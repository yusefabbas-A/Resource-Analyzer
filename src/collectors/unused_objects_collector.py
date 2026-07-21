import logging
from typing import Dict, Any, List
import pyodbc
from src.collectors.base_collector import BaseCollector

logger = logging.getLogger("SQLResourceAnalyzer")

class UnusedObjectsCollector(BaseCollector):
    """Identifies unused databases, tables, and indexes across all online user databases."""
    
    def __init__(self, config_loader: Any):
        super().__init__("unused_objects", config_loader)
        
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        logger.info("Collecting unused SQL objects (indexes and tables)...")
        
        # 1. Get all active user databases
        db_query = self.config_loader.get_query("unused_objects", "user_databases_query")
        db_rows = self._execute_query(conn, db_query)
        user_dbs = [row["name"] for row in db_rows if row.get("name")]
        
        unused_indexes: List[Dict[str, Any]] = []
        unused_tables: List[Dict[str, Any]] = []
        
        cursor = conn.cursor()
        try:
            for db in user_dbs:
                logger.debug("Scanning database '%s' for unused objects", db)
                try:
                    # Switch database context safely
                    cursor.execute(f"USE [{db}]")
                except Exception as ex:
                    logger.error("Failed to switch database context to '%s': %s", db, ex)
                    continue
                
                # Query unused indexes
                idx_query = self.config_loader.get_query("unused_objects", "database_unused_indexes_query")
                try:
                    cursor.execute(idx_query)
                    columns = [col[0] for col in cursor.description]
                    for row in cursor.fetchall():
                        unused_indexes.append(dict(zip(columns, row)))
                except Exception as ex:
                    logger.error("Failed to collect unused indexes for database '%s': %s", db, ex)
                
                # Query unused tables
                tbl_query = self.config_loader.get_query("unused_objects", "database_unused_tables_query")
                try:
                    cursor.execute(tbl_query)
                    columns = [col[0] for col in cursor.description]
                    for row in cursor.fetchall():
                        unused_tables.append(dict(zip(columns, row)))
                except Exception as ex:
                    logger.error("Failed to collect unused tables for database '%s': %s", db, ex)
                    
            # Reset connection context back to master
            try:
                cursor.execute("USE [master]")
            except Exception:
                pass
                
        finally:
            cursor.close()
            
        return {
            "unused_indexes": unused_indexes,
            "unused_tables": unused_tables
        }
