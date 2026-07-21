import os
import json
import logging
from typing import Dict, Any
from src.exporters.base_exporter import BaseExporter

logger = logging.getLogger("SQLResourceAnalyzer")

class JSONExporter(BaseExporter):
    """Exports scan results as a structured JSON file."""
    
    def export(self, analysis_results: Dict[str, Any]) -> str:
        # We can extract timestamp from metadata or just generate based on current time
        timestamp = analysis_results.get("scan_metadata", {}).get("timestamp", "")
        # Safe filename replacement
        safe_time = timestamp.replace(":", "-").replace(".", "-")
        if not safe_time:
            import time
            safe_time = str(int(time.time()))
            
        filename = f"sql_analysis_{safe_time}.json"
        filepath = os.path.join(self.output_dir, filename)
        
        logger.info("Exporting JSON report to %s", filepath)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(analysis_results, f, indent=4, default=str)
            
        return os.path.abspath(filepath)
