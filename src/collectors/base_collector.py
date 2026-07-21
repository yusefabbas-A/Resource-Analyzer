import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, List
import pyodbc

logger = logging.getLogger("SQLResourceAnalyzer")

class BaseCollector(ABC):
    """Abstract base class for all SQL resource collectors."""
    
    def __init__(self, name: str, config_loader: Any):
        self.name = name
        self.config_loader = config_loader
        self.thresholds = config_loader.thresholds
        
    @abstractmethod
    def collect(self, conn: pyodbc.Connection) -> Dict[str, Any]:
        """Runs queries against the target server and retrieves resource metrics.
        
        Args:
            conn: An active pyodbc Connection object.
            
        Returns:
            A dictionary containing collected metrics.
        """
        pass

    def _execute_query(self, conn: pyodbc.Connection, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        """Executes a SQL query and returns rows formatted as dictionaries."""
        cursor = conn.cursor()
        try:
            logger.debug("Executing query for collector %s", self.name)
            cursor.execute(query, params)
            
            # If the query does not return rows (e.g. no results)
            if not cursor.description:
                return []
                
            columns = [column[0] for column in cursor.description]
            results = []
            for row in cursor.fetchall():
                results.append(dict(zip(columns, row)))
            return results
        except Exception as e:
            logger.error("Error executing query in collector %s: %s", self.name, e)
            raise
        finally:
            cursor.close()
