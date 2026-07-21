import logging
from typing import Dict, Any, List

logger = logging.getLogger("SQLResourceAnalyzer")

class CapacityAnalyzer:
    """Processes collected metrics to identify underutilization and generate recommendations."""
    
    def __init__(self, thresholds: Dict[str, Any]):
        self.thresholds = thresholds
        
    def analyze(self, scan_results: Dict[str, Any]) -> Dict[str, Any]:
        """Runs heuristic analysis on raw collector outputs."""
        logger.info("Analyzing collected metrics...")
        
        servers_data = scan_results.get("servers", {})
        for name, data in list(servers_data.items()):
            if data.get("status") == "failed":
                data["analysis"] = {
                    "health_status": "CRITICAL",
                    "health_score": 0,
                    "recommendations": ["Server scan failed. Check connections, host visibility, and credentials."],
                    "findings": []
                }
                continue
                
            metrics = data.get("metrics", {})
            findings: List[Dict[str, Any]] = []
            recommendations: List[str] = []
            
            # Start score at 100, deduct for issues
            health_score = 100
            
            # 1. Analyze CPU
            cpu_data = metrics.get("cpu", {}).get("data", {})
            if cpu_data:
                avg_cpu = cpu_data.get("avg_sql_cpu_pct", 0.0)
                cpu_threshold = self.thresholds.get("underutilized_cpu_pct", 15.0)
                
                if avg_cpu < cpu_threshold:
                    findings.append({
                        "category": "CPU",
                        "severity": "LOW",
                        "metric": f"Average CPU: {avg_cpu}%",
                        "description": f"SQL Server CPU usage is low (Avg: {avg_cpu}%, Threshold: {cpu_threshold}%)."
                    })
                    recommendations.append(
                        f"CPU is underutilized (Avg: {avg_cpu}%). Consider downsizing vCPUs or consolidating databases."
                    )
                    health_score -= 10
                elif avg_cpu > 80.0:
                    findings.append({
                        "category": "CPU",
                        "severity": "HIGH",
                        "metric": f"Average CPU: {avg_cpu}%",
                        "description": "SQL Server CPU usage is high."
                    })
                    recommendations.append(
                        f"CPU usage is high (Avg: {avg_cpu}%). Consider scaling up compute resources or optimizing heavy queries."
                    )
                    health_score -= 20
                    
            # 2. Analyze RAM
            ram_data = metrics.get("ram", {}).get("data", {})
            if ram_data:
                free_ram_pct = ram_data.get("free_physical_memory_pct", 0.0)
                ram_threshold = self.thresholds.get("underutilized_ram_pct", 20.0)
                
                # Check for physical over-provisioning
                if free_ram_pct > ram_threshold:
                    findings.append({
                        "category": "RAM",
                        "severity": "LOW",
                        "metric": f"OS Free RAM: {free_ram_pct}%",
                        "description": f"OS physical memory is underutilized (Free: {free_ram_pct}%, Threshold: {ram_threshold}%)."
                    })
                    recommendations.append(
                        f"OS RAM has high free overhead ({free_ram_pct}% free). The host may be over-provisioned."
                    )
                    health_score -= 5
                elif free_ram_pct < 5.0:
                    findings.append({
                        "category": "RAM",
                        "severity": "WARNING",
                        "metric": f"OS Free RAM: {free_ram_pct}%",
                        "description": "OS is running extremely low on physical memory."
                    })
                    recommendations.append("OS physical memory is critically low (<5%). Re-evaluate host sizing or other applications on the box.")
                    health_score -= 15
                    
                # Check SQL Buffer Cache Hit Ratio & PLE
                ple = ram_data.get("page_life_expectancy_sec", 9999)
                cache_hit = ram_data.get("buffer_cache_hit_ratio_pct", 100.0)
                
                if ple < 300:
                    findings.append({
                        "category": "RAM",
                        "severity": "WARNING",
                        "metric": f"PLE: {ple}s",
                        "description": f"SQL Server Page Life Expectancy is low ({ple} seconds). SQL Server is clearing memory cache frequently."
                    })
                    recommendations.append(
                        f"Page Life Expectancy is low ({ple}s). Increase SQL Server 'Max Server Memory' allocation or add RAM to the host."
                    )
                    health_score -= 15
                    
                if cache_hit < 95.0:
                    findings.append({
                        "category": "RAM",
                        "severity": "HIGH",
                        "metric": f"Cache Hit Ratio: {cache_hit}%",
                        "description": f"SQL Buffer Cache Hit Ratio is below healthy threshold ({cache_hit}%)."
                    })
                    recommendations.append(
                        f"Buffer Cache Hit Ratio is poor ({cache_hit}%). SQL Server is reading too much from disk. Increase memory allocation immediately."
                    )
                    health_score -= 20
                    
            # 3. Analyze Storage
            storage_data = metrics.get("storage", {}).get("data", {})
            if storage_data:
                volumes = storage_data.get("volumes", [])
                low_disk_threshold = self.thresholds.get("low_disk_space_pct", 15.0)
                
                for vol in volumes:
                    free_pct = vol.get("free_pct", 100.0)
                    mount = vol.get("mount_point", "")
                    
                    if free_pct < low_disk_threshold:
                        severity = "HIGH" if free_pct < 5.0 else "WARNING"
                        findings.append({
                            "category": "Storage",
                            "severity": severity,
                            "metric": f"Free Space on {mount}: {free_pct}%",
                            "description": f"Volume '{mount}' ({vol.get('volume_name', '')}) has low free space: {free_pct}% remaining."
                        })
                        recommendations.append(
                            f"Volume '{mount}' is running out of space ({free_pct}% free). Add storage capacity, shrink logs, or clean unused databases."
                        )
                        health_score -= (20 if severity == "HIGH" else 10)
                        
            # 4. Analyze SQL Instance Connections
            sql_data = metrics.get("sql_instance", {}).get("data", {})
            if sql_data:
                connections = sql_data.get("active_connections", 0)
                conn_threshold = self.thresholds.get("active_connections_warning", 200)
                
                if connections > conn_threshold:
                    findings.append({
                        "category": "Connections",
                        "severity": "WARNING",
                        "metric": f"Active Connections: {connections}",
                        "description": f"Active connection count ({connections}) exceeds recommended warning threshold of {conn_threshold}."
                    })
                    recommendations.append(
                        f"High active connections count ({connections}). Check if connection pooling is implemented properly in apps."
                    )
                    health_score -= 5
                    
            # 5. Analyze Unused Objects
            unused_data = metrics.get("unused_objects", {}).get("data", {})
            if unused_data:
                unused_idx = unused_data.get("unused_indexes", [])
                unused_tbl = unused_data.get("unused_tables", [])
                
                # Filter unused indexes by minimum updates threshold to avoid flagging fresh/rarely used tables
                min_updates = self.thresholds.get("unused_index_min_updates", 1000)
                filtered_idx = [i for i in unused_idx if i.get("writes", 0) >= min_updates]
                
                total_idx_size_mb = sum(i.get("size_mb", 0) or 0 for i in filtered_idx)
                total_tbl_size_mb = sum(t.get("size_mb", 0) or 0 for t in unused_tbl)
                
                if filtered_idx:
                    findings.append({
                        "category": "Database Indexes",
                        "severity": "LOW",
                        "metric": f"{len(filtered_idx)} Unused Indexes",
                        "description": f"Found {len(filtered_idx)} unused indexes (with high writes >={min_updates}) occupying {total_idx_size_mb:.2f} MB."
                    })
                    recommendations.append(
                        f"Reclaim up to {total_idx_size_mb:.2f} MB by dropping the {len(filtered_idx)} unused indexes that only process writes."
                    )
                    
                if unused_tbl:
                    findings.append({
                        "category": "Database Tables",
                        "severity": "LOW",
                        "metric": f"{len(unused_tbl)} Unused Tables",
                        "description": f"Found {len(unused_tbl)} tables with zero reads since startup, occupying {total_tbl_size_mb:.2f} MB."
                    })
                    recommendations.append(
                        f"Review {len(unused_tbl)} unused tables occupying {total_tbl_size_mb:.2f} MB. Archive or drop them if no longer needed."
                    )
            
            # Normalize health score
            health_score = max(0, health_score)
            if health_score >= 85:
                status = "HEALTHY"
            elif health_score >= 60:
                status = "WARNING"
            else:
                status = "CRITICAL"
                
            # If no warnings/issues found
            if not recommendations:
                recommendations.append("No underutilization or resource constraints detected. Server is operating efficiently.")
                
            data["analysis"] = {
                "health_status": status,
                "health_score": health_score,
                "recommendations": recommendations,
                "findings": findings
            }
            
        return scan_results
