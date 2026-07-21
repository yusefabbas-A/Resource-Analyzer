import os
import logging
from typing import Dict, Any
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from src.exporters.base_exporter import BaseExporter

logger = logging.getLogger("SQLResourceAnalyzer")

class ExcelExporter(BaseExporter):
    """Exports scan results as a highly formatted multi-sheet Excel workbook."""
    
    def __init__(self, output_dir: str):
        super().__init__(output_dir)
        
        # Color definitions for themeing
        self.header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid") # Dark Blue
        self.header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        
        self.title_font = Font(name="Segoe UI", size=16, bold=True, color="1F4E78")
        self.subtitle_font = Font(name="Segoe UI", size=10, italic=True, color="595959")
        
        self.bold_font = Font(name="Segoe UI", size=10, bold=True)
        self.regular_font = Font(name="Segoe UI", size=10)
        
        self.border_thin = Border(
            left=Side(style='thin', color='D9D9D9'),
            right=Side(style='thin', color='D9D9D9'),
            top=Side(style='thin', color='D9D9D9'),
            bottom=Side(style='thin', color='D9D9D9')
        )
        
        # Health status colors
        self.fill_healthy = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")  # Soft Green
        self.fill_warning = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")  # Soft Yellow
        self.fill_critical = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid") # Soft Red
        
    def export(self, analysis_results: Dict[str, Any]) -> str:
        timestamp = analysis_results.get("scan_metadata", {}).get("timestamp", "")
        safe_time = timestamp.replace(":", "-").replace(".", "-")
        if not safe_time:
            import time
            safe_time = str(int(time.time()))
            
        filename = f"sql_resource_report_{safe_time}.xlsx"
        filepath = os.path.join(self.output_dir, filename)
        
        logger.info("Exporting Excel report to %s", filepath)
        
        wb = Workbook()
        
        # Remove default sheet
        default_sheet = wb.active
        if default_sheet is not None:
            wb.remove(default_sheet)
            
        # 1. Summary Sheet
        self._build_summary_sheet(wb, analysis_results)
        
        # 2. CPU & RAM Sheet
        self._build_cpu_ram_sheet(wb, analysis_results)
        
        # 3. Storage Sheet
        self._build_storage_sheet(wb, analysis_results)
        
        # 4. SQL Server Instance Sheet
        self._build_sql_instance_sheet(wb, analysis_results)
        
        # 5. Unused Objects Sheet
        self._build_unused_objects_sheet(wb, analysis_results)
        
        # Save workbook
        wb.save(filepath)
        return os.path.abspath(filepath)
        
    def _apply_sheet_styling(self, ws) -> None:
        """Enables gridlines and sets column auto-fit."""
        ws.views.sheetView[0].showGridLines = True
        
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            
            for cell in col:
                # Calculate max length ignoring formulas or titles in row 1-2
                if cell.row > 3 and cell.value:
                    max_len = max(max_len, len(str(cell.value)))
                elif cell.row <= 3 and cell.value:
                    max_len = max(max_len, min(15, len(str(cell.value))))
            
            # Apply padding
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    def _add_title_block(self, ws, title: str, subtitle: str) -> None:
        """Adds a standard styled header block to a sheet."""
        ws.append([title])
        ws.cell(row=1, column=1).font = self.title_font
        ws.append([subtitle])
        ws.cell(row=2, column=1).font = self.subtitle_font
        ws.append([]) # Empty row spacer

    def _build_summary_sheet(self, wb: Workbook, results: Dict[str, Any]) -> None:
        ws = wb.create_sheet(title="Summary")
        self._add_title_block(ws, "SQL Server Resource Analysis Summary", f"Scan Time: {results.get('scan_metadata', {}).get('timestamp', '')}")
        
        headers = ["Server Name", "Host / Instance", "Scan Status", "Health Status", "Health Score", "Recommendations Count"]
        ws.append(headers)
        
        header_row = ws.max_row
        for col_idx, text in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        servers = results.get("servers", {})
        for name, data in servers.items():
            analysis = data.get("analysis", {})
            status = data.get("status", "failed").upper()
            health = analysis.get("health_status", "UNKNOWN")
            score = analysis.get("health_score", 0)
            recs_count = len(analysis.get("recommendations", []))
            
            host_str = f"{data.get('host', '')}\\{data.get('instance', '')}"
            
            ws.append([
                name,
                host_str,
                status,
                health,
                score,
                recs_count
            ])
            
            curr_row = ws.max_row
            # Format and color status cells
            status_cell = ws.cell(row=curr_row, column=3)
            status_cell.alignment = Alignment(horizontal="center")
            if status == "SUCCESS":
                status_cell.font = Font(name="Segoe UI", size=10, bold=True, color="375623")
            else:
                status_cell.font = Font(name="Segoe UI", size=10, bold=True, color="C00000")
                
            health_cell = ws.cell(row=curr_row, column=4)
            health_cell.alignment = Alignment(horizontal="center")
            health_cell.font = self.bold_font
            if health == "HEALTHY":
                health_cell.fill = self.fill_healthy
            elif health == "WARNING":
                health_cell.fill = self.fill_warning
            else:
                health_cell.fill = self.fill_critical
                
            score_cell = ws.cell(row=curr_row, column=5)
            score_cell.alignment = Alignment(horizontal="right")
            score_cell.number_format = '#,##0'
            
            # Apply general borders
            for c in range(1, len(headers) + 1):
                ws.cell(row=curr_row, column=c).border = self.border_thin
                
        # Now list recommendations consolidated
        ws.append([])
        ws.append([])
        ws.append(["Consolidated Recommendations"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        ws.append(["Server", "Recommendation"])
        rec_headers_row = ws.max_row
        for c in (1, 2):
            cell = ws.cell(row=rec_headers_row, column=c)
            cell.font = self.header_font
            cell.fill = self.header_fill
            
        for name, data in servers.items():
            analysis = data.get("analysis", {})
            recs = analysis.get("recommendations", [])
            for r in recs:
                ws.append([name, r])
                curr_r = ws.max_row
                ws.cell(row=curr_r, column=1).border = self.border_thin
                ws.cell(row=curr_r, column=2).border = self.border_thin
                
        self._apply_sheet_styling(ws)

    def _build_cpu_ram_sheet(self, wb: Workbook, results: Dict[str, Any]) -> None:
        ws = wb.create_sheet(title="CPU and Memory")
        self._add_title_block(ws, "Compute Utilization (CPU & RAM)", "Host and Database Engine hardware utilization profiles")
        
        headers = [
            "Server Name", "Avg SQL CPU %", "Max SQL CPU %", "Avg System CPU %", "Avg Other CPU %",
            "Total RAM (MB)", "Free RAM (MB)", "Free RAM %", "SQL RAM in Use (MB)", "SQL RAM %",
            "Page Life Expectancy (s)", "Buffer Cache Hit Ratio %", "Target Memory (MB)", "Total Memory (MB)"
        ]
        
        ws.append(headers)
        header_row = ws.max_row
        for col_idx, text in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
            
        servers = results.get("servers", {})
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
                
            metrics = data.get("metrics", {})
            cpu = metrics.get("cpu", {}).get("data", {})
            ram = metrics.get("ram", {}).get("data", {})
            
            ws.append([
                name,
                cpu.get("avg_sql_cpu_pct", "-"),
                cpu.get("max_sql_cpu_pct", "-"),
                cpu.get("avg_system_cpu_pct", "-"),
                cpu.get("avg_other_cpu_pct", "-"),
                ram.get("total_physical_memory_mb", "-"),
                ram.get("available_physical_memory_mb", "-"),
                ram.get("free_physical_memory_pct", "-"),
                ram.get("sql_physical_memory_in_use_mb", "-"),
                ram.get("sql_memory_utilization_pct", "-"),
                ram.get("page_life_expectancy_sec", "-"),
                ram.get("buffer_cache_hit_ratio_pct", "-"),
                ram.get("target_server_memory_mb", "-"),
                ram.get("total_server_memory_mb", "-")
            ])
            
            curr_row = ws.max_row
            # Format numbers
            for col_idx in range(2, len(headers) + 1):
                cell = ws.cell(row=curr_row, column=col_idx)
                cell.border = self.border_thin
                val = cell.value
                if isinstance(val, (int, float)):
                    if col_idx in [2, 3, 4, 5, 8, 10, 12]:
                        cell.number_format = '0.0'
                    else:
                        cell.number_format = '#,##0'
                cell.alignment = Alignment(horizontal="right")
                
            ws.cell(row=curr_row, column=1).border = self.border_thin
            
        self._apply_sheet_styling(ws)

    def _build_storage_sheet(self, wb: Workbook, results: Dict[str, Any]) -> None:
        ws = wb.create_sheet(title="Storage")
        self._add_title_block(ws, "Storage Utilization Breakdown", "Physical drives and SQL Server database files details")
        
        # Section A: Disk Volumes
        ws.append(["Disk Volume Capacities"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        vol_headers = ["Server Name", "Drive / Mount", "Label", "Total size (MB)", "Free space (MB)", "Used space (MB)", "Free Space %", "Used Space %"]
        ws.append(vol_headers)
        vol_headers_row = ws.max_row
        for col_idx, text in enumerate(vol_headers, 1):
            cell = ws.cell(row=vol_headers_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        servers = results.get("servers", {})
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            storage = metrics.get("storage", {}).get("data", {})
            volumes = storage.get("volumes", [])
            
            for vol in volumes:
                ws.append([
                    name,
                    vol.get("mount_point", ""),
                    vol.get("volume_name", ""),
                    vol.get("total_mb", 0),
                    vol.get("free_mb", 0),
                    vol.get("used_mb", 0),
                    vol.get("free_pct", 0.0),
                    vol.get("used_pct", 0.0)
                ])
                curr_row = ws.max_row
                for col_idx in range(1, len(vol_headers) + 1):
                    cell = ws.cell(row=curr_row, column=col_idx)
                    cell.border = self.border_thin
                    if col_idx >= 4:
                        cell.alignment = Alignment(horizontal="right")
                        if col_idx in (7, 8):
                            cell.number_format = '0.0'
                        else:
                            cell.number_format = '#,##0'
                            
        # Section B: DB Files Breakdown
        ws.append([])
        ws.append([])
        ws.append(["SQL Database Files Allocation"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        file_headers = ["Server Name", "Database Name", "Logical File Name", "Type", "Size (MB)", "Max Size (MB)", "Physical File Path"]
        ws.append(file_headers)
        file_headers_row = ws.max_row
        for col_idx, text in enumerate(file_headers, 1):
            cell = ws.cell(row=file_headers_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            storage = metrics.get("storage", {}).get("data", {})
            db_files = storage.get("db_files", [])
            
            for df in db_files:
                max_sz = df.get("max_size_mb", 0)
                max_sz_str = "Unlimited" if max_sz == -1 else max_sz
                ws.append([
                    name,
                    df.get("database_name", ""),
                    df.get("file_logical_name", ""),
                    df.get("file_type", ""),
                    df.get("size_mb", 0),
                    max_sz_str,
                    df.get("physical_path", "")
                ])
                curr_row = ws.max_row
                for col_idx in range(1, len(file_headers) + 1):
                    cell = ws.cell(row=curr_row, column=col_idx)
                    cell.border = self.border_thin
                    if col_idx in (5, 6) and isinstance(cell.value, (int, float)):
                        cell.alignment = Alignment(horizontal="right")
                        cell.number_format = '#,##0'
                        
        self._apply_sheet_styling(ws)

    def _build_sql_instance_sheet(self, wb: Workbook, results: Dict[str, Any]) -> None:
        ws = wb.create_sheet(title="SQL Instance Statistics")
        self._add_title_block(ws, "SQL Server Engine Stats", "Active connections, compilations, and session allocations")
        
        # Section A: Key Performance Indicators
        headers = ["Server Name", "Active Connections", "Batch Requests /sec", "SQL Compilations /sec", "SQL Re-Compilations /sec"]
        ws.append(headers)
        header_row = ws.max_row
        for col_idx, text in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        servers = results.get("servers", {})
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            sql_inst = metrics.get("sql_instance", {}).get("data", {})
            
            ws.append([
                name,
                sql_inst.get("active_connections", 0),
                sql_inst.get("batch_requests_per_sec", 0),
                sql_inst.get("sql_compilations_per_sec", 0),
                sql_inst.get("sql_recompilations_per_sec", 0)
            ])
            curr_row = ws.max_row
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=curr_row, column=col_idx)
                cell.border = self.border_thin
                if col_idx >= 2:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0'
                    
        # Section B: Session Breakdown
        ws.append([])
        ws.append([])
        ws.append(["User Sessions by Database & Status"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        sess_headers = ["Server Name", "Database Name", "Session Status", "Session Count", "Total CPU Time (ms)", "Total Logical Reads"]
        ws.append(sess_headers)
        sess_headers_row = ws.max_row
        for col_idx, text in enumerate(sess_headers, 1):
            cell = ws.cell(row=sess_headers_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            sql_inst = metrics.get("sql_instance", {}).get("data", {})
            sessions = sql_inst.get("session_stats", [])
            
            for s in sessions:
                ws.append([
                    name,
                    s.get("database_name", ""),
                    s.get("status", ""),
                    s.get("session_count", 0),
                    s.get("total_cpu_ms", 0),
                    s.get("total_logical_reads", 0)
                ])
                curr_row = ws.max_row
                for col_idx in range(1, len(sess_headers) + 1):
                    cell = ws.cell(row=curr_row, column=col_idx)
                    cell.border = self.border_thin
                    if col_idx >= 4:
                        cell.alignment = Alignment(horizontal="right")
                        cell.number_format = '#,##0'
                        
        self._apply_sheet_styling(ws)

    def _build_unused_objects_sheet(self, wb: Workbook, results: Dict[str, Any]) -> None:
        ws = wb.create_sheet(title="Unused Objects")
        self._add_title_block(ws, "Unused Database Objects", "Tables and indexes taking up storage with zero read activities since last startup")
        
        # Section A: Unused Indexes
        ws.append(["Unused Indexes Candidates"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        idx_headers = ["Server Name", "Database Name", "Table Name", "Index Name", "Index Type", "Writes (Updates)", "Reads (Seeks/Scans)", "Size (MB)"]
        ws.append(idx_headers)
        idx_headers_row = ws.max_row
        for col_idx, text in enumerate(idx_headers, 1):
            cell = ws.cell(row=idx_headers_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        servers = results.get("servers", {})
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            unused = metrics.get("unused_objects", {}).get("data", {})
            indexes = unused.get("unused_indexes", [])
            
            for idx in indexes:
                ws.append([
                    name,
                    idx.get("database_name", ""),
                    idx.get("table_name", ""),
                    idx.get("index_name", ""),
                    idx.get("index_type", ""),
                    idx.get("writes", 0),
                    idx.get("reads", 0),
                    idx.get("size_mb", 0)
                ])
                curr_row = ws.max_row
                for col_idx in range(1, len(idx_headers) + 1):
                    cell = ws.cell(row=curr_row, column=col_idx)
                    cell.border = self.border_thin
                    if col_idx in (6, 7, 8):
                        cell.alignment = Alignment(horizontal="right")
                        if col_idx == 8:
                            cell.number_format = '0.0'
                        else:
                            cell.number_format = '#,##0'
                            
        # Section B: Unused Tables
        ws.append([])
        ws.append([])
        ws.append(["Unused Tables Candidates"])
        ws.cell(row=ws.max_row, column=1).font = Font(name="Segoe UI", size=12, bold=True, color="1F4E78")
        
        tbl_headers = ["Server Name", "Database Name", "Table Name", "Row Count", "Size (MB)"]
        ws.append(tbl_headers)
        tbl_headers_row = ws.max_row
        for col_idx, text in enumerate(tbl_headers, 1):
            cell = ws.cell(row=tbl_headers_row, column=col_idx)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = Alignment(horizontal="center")
            
        for name, data in servers.items():
            if data.get("status") == "failed":
                continue
            metrics = data.get("metrics", {})
            unused = metrics.get("unused_objects", {}).get("data", {})
            tables = unused.get("unused_tables", [])
            
            for tbl in tables:
                ws.append([
                    name,
                    tbl.get("database_name", ""),
                    tbl.get("table_name", ""),
                    tbl.get("row_count", 0),
                    tbl.get("size_mb", 0)
                ])
                curr_row = ws.max_row
                for col_idx in range(1, len(tbl_headers) + 1):
                    cell = ws.cell(row=curr_row, column=col_idx)
                    cell.border = self.border_thin
                    if col_idx in (4, 5):
                        cell.alignment = Alignment(horizontal="right")
                        if col_idx == 5:
                            cell.number_format = '0.0'
                        else:
                            cell.number_format = '#,##0'
                            
        self._apply_sheet_styling(ws)
