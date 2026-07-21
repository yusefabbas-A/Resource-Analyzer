import unittest
from src.analyzers.capacity_analyzer import CapacityAnalyzer

class TestCapacityAnalyzer(unittest.TestCase):
    
    def setUp(self):
        self.thresholds = {
            "underutilized_cpu_pct": 15.0,
            "underutilized_ram_pct": 20.0,
            "low_disk_space_pct": 15.0,
            "unused_index_min_updates": 1000,
            "active_connections_warning": 200
        }
        self.analyzer = CapacityAnalyzer(self.thresholds)
        
    def test_failed_server_status(self):
        input_data = {
            "servers": {
                "FailedServer": {
                    "status": "failed",
                    "error": "Connection timed out",
                    "metrics": {}
                }
            }
        }
        result = self.analyzer.analyze(input_data)
        analysis = result["servers"]["FailedServer"]["analysis"]
        self.assertEqual(analysis["health_status"], "CRITICAL")
        self.assertEqual(analysis["health_score"], 0)
        self.assertIn("Server scan failed", analysis["recommendations"][0])

    def test_healthy_server(self):
        input_data = {
            "servers": {
                "HealthyServer": {
                    "status": "success",
                    "host": "localhost",
                    "metrics": {
                        "cpu": {
                            "status": "success",
                            "data": {
                                "avg_sql_cpu_pct": 25.0,
                                "max_sql_cpu_pct": 45.0,
                                "avg_system_cpu_pct": 30.0,
                                "avg_other_cpu_pct": 5.0
                            }
                        },
                        "ram": {
                            "status": "success",
                            "data": {
                                "free_physical_memory_pct": 10.0,
                                "page_life_expectancy_sec": 450,
                                "buffer_cache_hit_ratio_pct": 99.5
                            }
                        },
                        "storage": {
                            "status": "success",
                            "data": {
                                "volumes": [
                                    {"mount_point": "C:\\", "free_pct": 40.0, "total_mb": 100000, "free_mb": 40000}
                                ]
                            }
                        }
                    }
                }
            }
        }
        result = self.analyzer.analyze(input_data)
        analysis = result["servers"]["HealthyServer"]["analysis"]
        self.assertEqual(analysis["health_status"], "HEALTHY")
        self.assertEqual(analysis["health_score"], 100)
        self.assertEqual(len(analysis["findings"]), 0)

    def test_underutilization_and_warnings(self):
        input_data = {
            "servers": {
                "UnusedServer": {
                    "status": "success",
                    "host": "localhost",
                    "metrics": {
                        "cpu": {
                            "status": "success",
                            "data": {
                                "avg_sql_cpu_pct": 4.5,
                                "max_sql_cpu_pct": 12.0
                            }
                        },
                        "ram": {
                            "status": "success",
                            "data": {
                                "free_physical_memory_pct": 45.0, # Underutilized OS RAM
                                "page_life_expectancy_sec": 120,   # Low PLE (Warning)
                                "buffer_cache_hit_ratio_pct": 98.0
                            }
                        },
                        "storage": {
                            "status": "success",
                            "data": {
                                "volumes": [
                                    {"mount_point": "D:\\", "free_pct": 12.0, "total_mb": 200000, "free_mb": 24000} # Low space (Warning)
                                ]
                            }
                        },
                        "sql_instance": {
                            "status": "success",
                            "data": {
                                "active_connections": 250 # High connections (Warning)
                            }
                        }
                    }
                }
            }
        }
        result = self.analyzer.analyze(input_data)
        analysis = result["servers"]["UnusedServer"]["analysis"]
        
        self.assertNotEqual(analysis["health_score"], 100)
        
        categories = [f["category"] for f in analysis["findings"]]
        self.assertIn("CPU", categories)
        self.assertIn("RAM", categories)
        self.assertIn("Storage", categories)
        self.assertIn("Connections", categories)
        
        recs = analysis["recommendations"]
        self.assertTrue(any("underutilized" in r.lower() for r in recs))
        self.assertTrue(any("disk" in r.lower() or "storage" in r.lower() for r in recs))

if __name__ == "__main__":
    unittest.main()
