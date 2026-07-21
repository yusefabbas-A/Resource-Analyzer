import unittest
import os
import tempfile
from src.config_loader import ConfigLoader

class TestConfigLoader(unittest.TestCase):
    
    def setUp(self):
        self.temp_config_fd, self.temp_config_path = tempfile.mkstemp(suffix=".toml")
        self.temp_queries_fd, self.temp_queries_path = tempfile.mkstemp(suffix=".toml")
        
    def tearDown(self):
        os.close(self.temp_config_fd)
        os.close(self.temp_queries_fd)
        if os.path.exists(self.temp_config_path):
            os.remove(self.temp_config_path)
        if os.path.exists(self.temp_queries_path):
            os.remove(self.temp_queries_path)
            
    def write_temp_file(self, filepath, content):
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

    def test_valid_loading(self):
        config_content = """
        [global]
        timeout_seconds = 15
        max_workers = 2
        output_directory = "./custom_reports"
        
        [thresholds]
        underutilized_cpu_pct = 10.0
        
        [[servers]]
        name = "TestDB"
        host = "127.0.0.1"
        auth_type = "windows"
        """
        queries_content = """
        [cpu]
        cpu_history_query = "SELECT * FROM cpu"
        """
        self.write_temp_file(self.temp_config_path, config_content)
        self.write_temp_file(self.temp_queries_path, queries_content)
        
        loader = ConfigLoader(self.temp_config_path, self.temp_queries_path)
        loader.load()
        
        self.assertEqual(loader.global_settings["timeout_seconds"], 15)
        self.assertEqual(loader.global_settings["max_workers"], 2)
        self.assertEqual(loader.global_settings["output_directory"], "./custom_reports")
        self.assertEqual(loader.thresholds["underutilized_cpu_pct"], 10.0)
        self.assertEqual(len(loader.servers), 1)
        self.assertEqual(loader.servers[0]["name"], "TestDB")
        self.assertEqual(loader.get_query("cpu", "cpu_history_query"), "SELECT * FROM cpu")

    def test_missing_server_name(self):
        config_content = """
        [[servers]]
        host = "127.0.0.1"
        """
        queries_content = "[cpu]\ncpu_history_query = 'select 1'"
        self.write_temp_file(self.temp_config_path, config_content)
        self.write_temp_file(self.temp_queries_path, queries_content)
        
        loader = ConfigLoader(self.temp_config_path, self.temp_queries_path)
        with self.assertRaises(ValueError):
            loader.load()

    def test_invalid_sql_auth(self):
        config_content = """
        [[servers]]
        name = "SqlDB"
        host = "localhost"
        auth_type = "sql"
        # missing username and password
        """
        queries_content = "[cpu]\ncpu_history_query = 'select 1'"
        self.write_temp_file(self.temp_config_path, config_content)
        self.write_temp_file(self.temp_queries_path, queries_content)
        
        loader = ConfigLoader(self.temp_config_path, self.temp_queries_path)
        with self.assertRaises(ValueError):
            loader.load()

if __name__ == "__main__":
    unittest.main()
