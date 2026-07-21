import os
import logging
from typing import Dict, List, Any
try:
    import tomllib  # Python 3.11+
except ImportError:
    # Fallback for older python, though Python 3.13 is targeted
    import tomli as tomllib

logger = logging.getLogger("SQLResourceAnalyzer")

class ConfigLoader:
    """Loads and validates TOML configuration and query templates."""
    
    def __init__(self, config_path: str = "config/config.toml", queries_path: str = "config/query_templates.toml"):
        self.config_path = config_path
        self.queries_path = queries_path
        self.config: Dict[str, Any] = {}
        self.queries: Dict[str, Any] = {}
        
    def load(self) -> None:
        """Loads both configuration and query template files."""
        self._load_config()
        self._load_queries()
        self._validate_config()
        
    def _load_config(self) -> None:
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
            
        logger.debug("Loading config from %s", self.config_path)
        with open(self.config_path, "rb") as f:
            self.config = tomllib.load(f)
            
    def _load_queries(self) -> None:
        if not os.path.exists(self.queries_path):
            raise FileNotFoundError(f"Query templates file not found: {self.queries_path}")
            
        logger.debug("Loading query templates from %s", self.queries_path)
        with open(self.queries_path, "rb") as f:
            self.queries = tomllib.load(f)
            
    def _validate_config(self) -> None:
        """Validates configuration schema and contents."""
        # Validate global settings
        global_settings = self.config.setdefault("global", {})
        global_settings.setdefault("timeout_seconds", 30)
        global_settings.setdefault("max_workers", 4)
        global_settings.setdefault("output_directory", "./reports")
        global_settings.setdefault("log_level", "INFO")
        
        # Validate thresholds
        thresholds = self.config.setdefault("thresholds", {})
        thresholds.setdefault("underutilized_cpu_pct", 15.0)
        thresholds.setdefault("underutilized_ram_pct", 20.0)
        thresholds.setdefault("low_disk_space_pct", 15.0)
        thresholds.setdefault("unused_index_min_updates", 1000)
        thresholds.setdefault("active_connections_warning", 200)
        
        # Validate servers
        servers = self.config.get("servers", [])
        if not servers:
            logger.warning("No servers defined in configuration file!")
            
        for i, s in enumerate(servers):
            if "name" not in s:
                raise ValueError(f"Server at index {i} is missing a 'name' field.")
            if "host" not in s:
                raise ValueError(f"Server '{s.get('name', i)}' is missing a 'host' field.")
                
            auth_type = s.get("auth_type", "windows").lower()
            s["auth_type"] = auth_type
            
            if auth_type not in ("windows", "sql"):
                raise ValueError(f"Server '{s['name']}' has invalid auth_type '{auth_type}'. Must be 'windows' or 'sql'.")
                
            if auth_type == "sql":
                if "username" not in s or "password" not in s:
                    raise ValueError(f"Server '{s['name']}' specifies SQL Authentication but is missing 'username' or 'password'.")

    @property
    def servers(self) -> List[Dict[str, Any]]:
        return self.config.get("servers", [])

    @property
    def global_settings(self) -> Dict[str, Any]:
        return self.config.get("global", {})

    @property
    def thresholds(self) -> Dict[str, Any]:
        return self.config.get("thresholds", {})

    def get_query(self, category: str, query_key: str) -> str:
        """Retrieves a SQL query string from templates."""
        category_queries = self.queries.get(category, {})
        query = category_queries.get(query_key)
        if not query:
            raise KeyError(f"Query not found for category: '{category}' with key: '{query_key}'")
        return query.strip()
