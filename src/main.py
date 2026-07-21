import os
import sys
import logging
import argparse
from datetime import datetime

# Adjust path to allow imports from workspace root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config_loader import ConfigLoader
from src.collector_manager import CollectorManager
from src.analyzers.capacity_analyzer import CapacityAnalyzer
from src.exporters.json_exporter import JSONExporter
from src.exporters.excel_exporter import ExcelExporter
from src.exporters.html_exporter import HTMLExporter

def setup_logging(log_level_name: str, output_dir: str) -> None:
    """Sets up console and file logging."""
    os.makedirs(output_dir, exist_ok=True)
    log_file = os.path.join(output_dir, "sql_resource_analyzer.log")
    
    # Map string log level to logging constants
    log_level = getattr(logging, log_level_name.upper(), logging.INFO)
    
    logger = logging.getLogger("SQLResourceAnalyzer")
    logger.setLevel(logging.DEBUG)  # Capture all logs internally
    
    # Prevent duplicate handlers if script is re-run in same context
    if logger.handlers:
        return
        
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - [%(threadName)s] - %(message)s')
    
    # Console handler (respects configured log level)
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(log_level)
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    
    # File handler (always captures detailed DEBUG info)
    fh = logging.FileHandler(log_file, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

def main() -> None:
    parser = argparse.ArgumentParser(description="SQL Resource Analyzer - Scan SQL Servers & generate resource optimization recommendations.")
    parser.add_argument("--config", default="config/config.toml", help="Path to the TOML configuration file")
    parser.add_argument("--queries", default="config/query_templates.toml", help="Path to the TOML query templates file")
    parser.add_argument("--out-dir", help="Override output directory for reports")
    args = parser.parse_args()
    
    # Pre-initialize temporary logger for boot configuration errors
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    boot_logger = logging.getLogger("SQLResourceAnalyzer")
    
    try:
        # 1. Load config
        config_loader = ConfigLoader(config_path=args.config, queries_path=args.queries)
        config_loader.load()
        
        # Determine output directory
        output_dir = args.out_dir or config_loader.global_settings.get("output_directory", "./reports")
        output_dir = os.path.abspath(output_dir)
        
        # 2. Setup logging properly
        log_level = config_loader.global_settings.get("log_level", "INFO")
        setup_logging(log_level, output_dir)
        
        boot_logger.info("SQL Resource Analyzer started.")
        boot_logger.info("Configuration loaded successfully from %s", args.config)
        
        # 3. Collect metrics
        manager = CollectorManager(config_loader)
        raw_results = manager.scan_all()
        
        # 4. Analyze metrics
        analyzer = CapacityAnalyzer(config_loader.thresholds)
        analyzed_results = analyzer.analyze(raw_results)
        
        # 5. Export reports
        exporters = [
            JSONExporter(output_dir),
            ExcelExporter(output_dir),
            HTMLExporter(output_dir)
        ]
        
        generated_reports = []
        for exporter in exporters:
            try:
                report_path = exporter.export(analyzed_results)
                generated_reports.append(report_path)
                boot_logger.info("Successfully generated report: %s", report_path)
            except Exception as e:
                boot_logger.error("Failed to export report using %s: %s", exporter.__class__.__name__, e)
                
        boot_logger.info("Analysis run complete. Total reports written: %d", len(generated_reports))
        
    except Exception as e:
        boot_logger.critical("Application failed to run: %s", e, exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
