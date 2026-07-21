from abc import ABC, abstractmethod
import os
from typing import Dict, Any

class BaseExporter(ABC):
    """Abstract base class for resource analysis exporters."""
    
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        
    @abstractmethod
    def export(self, analysis_results: Dict[str, Any]) -> str:
        """Exports the analysis results to disk.
        
        Args:
            analysis_results: The dictionary containing metrics and recommendations.
            
        Returns:
            The path to the generated output file.
        """
        pass
