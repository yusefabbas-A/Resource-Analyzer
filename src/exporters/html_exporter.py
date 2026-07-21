import os
import json
import logging
from typing import Dict, Any
from jinja2 import Template
from src.exporters.base_exporter import BaseExporter

logger = logging.getLogger("SQLResourceAnalyzer")

class HTMLExporter(BaseExporter):
    """Generates a rich, interactive HTML dashboard using Jinja2 and Chart.js."""
    
    def __init__(self, output_dir: str, template_path: str = "src/exporters/dashboard_template.html"):
        super().__init__(output_dir)
        self.template_path = template_path
        
    def export(self, analysis_results: Dict[str, Any]) -> str:
        """Renders the HTML template with scan results injected."""
        # Find template path dynamically relative to script location if default not found
        tmpl_path = self.template_path
        if not os.path.exists(tmpl_path):
            script_dir = os.path.dirname(os.path.abspath(__file__))
            tmpl_path = os.path.join(script_dir, "dashboard_template.html")
            
        if not os.path.exists(tmpl_path):
            raise FileNotFoundError(f"HTML dashboard template not found at '{self.template_path}' or '{tmpl_path}'")
            
        timestamp = analysis_results.get("scan_metadata", {}).get("timestamp", "")
        safe_time = timestamp.replace(":", "-").replace(".", "-")
        if not safe_time:
            import time
            safe_time = str(int(time.time()))
            
        filename = f"sql_resource_dashboard_{safe_time}.html"
        filepath = os.path.join(self.output_dir, filename)
        
        logger.info("Exporting HTML Dashboard to %s", filepath)
        
        # Read the dashboard template
        with open(tmpl_path, "r", encoding="utf-8") as f:
            template_content = f.read()
            
        # Serialize the results
        json_data = json.dumps(analysis_results, default=str)
        
        # Render template
        template = Template(template_content)
        rendered_html = template.render(DATA_JSON=json_data)
        
        # Write to file
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(rendered_html)
            
        return os.path.abspath(filepath)
