import logging
import threading
from typing import Dict, Any, List, Optional
import pyodbc

logger = logging.getLogger("SQLResourceAnalyzer")

class ConnectionManager:
    """Manages thread-safe creation of SQL Server ODBC connections."""
    
    _lock = threading.Lock()
    _best_driver: Optional[str] = None
    
    @classmethod
    def get_best_driver(cls) -> str:
        """Retrieves and caches the best available SQL Server ODBC driver on this system."""
        with cls._lock:
            if cls._best_driver:
                return cls._best_driver
                
            try:
                drivers = pyodbc.drivers()
            except Exception as e:
                logger.error("Failed to query ODBC drivers: %s", e)
                drivers = []
                
            # Filter for SQL Server drivers
            sql_drivers = [d for d in drivers if "sql server" in d.lower() or "odbc driver" in d.lower()]
            
            if not sql_drivers:
                # Default fallback
                cls._best_driver = "SQL Server"
                logger.warning("No SQL Server ODBC drivers found in system! Defaulting to legacy 'SQL Server' driver.")
                return cls._best_driver
                
            # Prefer modern drivers: ODBC Driver 18, 17, 13, then others
            preferred_order = [
                "ODBC Driver 18 for SQL Server",
                "ODBC Driver 17 for SQL Server",
                "ODBC Driver 13.1 for SQL Server",
                "ODBC Driver 13 for SQL Server",
                "ODBC Driver 11 for SQL Server",
                "SQL Server Native Client 11.0",
                "SQL Server Native Client 10.0",
                "SQL Server"
            ]
            
            for pref in preferred_order:
                for d in sql_drivers:
                    if pref.lower() in d.lower():
                        cls._best_driver = d
                        logger.info("Selected ODBC driver: %s", cls._best_driver)
                        return cls._best_driver
                        
            # If none of the preferred list matched, return the first SQL-related driver
            cls._best_driver = sql_drivers[0]
            logger.info("Selected available ODBC driver: %s", cls._best_driver)
            return cls._best_driver
            
    def __init__(self, global_timeout: int = 30):
        self.global_timeout = global_timeout

    def build_connection_string(self, server_config: Dict[str, Any]) -> str:
        """Builds a connection string based on authentication settings."""
        driver = self.get_best_driver()
        host = server_config["host"]
        port = server_config.get("port")
        instance = server_config.get("instance")
        
        # Format server: host\instance or host,port or just host
        if instance and instance.upper() != "MSSQLSERVER" and not port:
            server_str = f"{host}\\{instance}"
        elif port:
            server_str = f"{host},{port}"
        else:
            server_str = host
            
        auth_type = server_config.get("auth_type", "windows").lower()
        timeout = server_config.get("timeout_seconds", self.global_timeout)
        
        parts = [
            f"Driver={{{driver}}}",
            f"Server={server_str}",
            "Database=master",
            f"Connection Timeout={timeout}"
        ]
        
        # ODBC Driver 18 defaults Encrypt to yes. So we explicitly trust the server cert
        # to avoid SSL handshake issues with self-signed developer/internal certs.
        if "18" in driver:
            parts.append("Encrypt=yes")
            parts.append("TrustServerCertificate=yes")
        else:
            # For older drivers, encrypt is optional but we can add it
            parts.append("TrustServerCertificate=yes")
            
        if auth_type == "sql":
            parts.append(f"UID={server_config['username']}")
            parts.append(f"PWD={server_config['password']}")
        else:
            # Windows Authentication
            parts.append("Trusted_Connection=yes")
            
        conn_str = ";".join(parts)
        # Obfuscate password in debug logs
        log_conn_str = conn_str
        if "PWD=" in conn_str:
            log_conn_str = conn_str.split("PWD=")[0] + "PWD=********;"
        logger.debug("Generated connection string: %s", log_conn_str)
        return conn_str

    def get_connection(self, server_config: Dict[str, Any]) -> pyodbc.Connection:
        """Creates and returns a new pyodbc Connection object."""
        conn_str = self.build_connection_string(server_config)
        try:
            return pyodbc.connect(conn_str)
        except Exception as e:
            logger.error("Failed to connect to server '%s' (%s): %s", server_config['name'], server_config['host'], e)
            raise
