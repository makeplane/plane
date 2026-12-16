# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from collections import defaultdict
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from plane.utils.csv_utils import sanitize_csv_value

HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
SECTION_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
ACCENT_FILL = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")

TITLE_FONT = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")

THIN_SIDE = Side(style="thin", color="CBD5E1")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)

DETAIL_HEADERS = [
    "No",
    "Kode Tugas",
    "Judul Tugas",
    "Project",
    "Status",
    "Grup Status",
    "Prioritas",
    "Assignee",
    "Labels",
    "Cycle",
    "Module",
    "Tanggal Mulai",
    "Target Selesai",
    "Tanggal Selesai",
    "Estimasi",
    "Deskripsi",
]

COLUMN_MAX_WIDTHS = {
    1: 6,
    2: 16,
    3: 42,
    4: 24,
    5: 18,
    6: 16,
    7: 14,
    8: 26,
    9: 24,
    10: 20,
    11: 22,
    12: 16,
    13: 16,
    14: 20,
    15: 14,
    16: 50,
}

PRIORITY_LABELS = {
    "urgent": "Urgent",
    "high": "High",
    "medium": "Medium",
    "low": "Low",
    "none": "None",
}

STATE_GROUP_LABELS = {
    "backlog": "Backlog",
    "unstarted": "Unstarted",
    "started": "Started",
    "completed": "Completed",
    "cancelled": "Cancelled",
}


def _safe(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, str):
        return sanitize_csv_value(value)
    return value


def _apply_auto_width(ws, max_widths: dict[int, int] | None = None) -> None:
    limits = max_widths or {}
    for col_idx, column_cells in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in column_cells:
            if cell.value is None:
                continue
            text = str(cell.value)
            longest_line = max((len(line) for line in text.splitlines()), default=0)
            if longest_line > max_len:
                max_len = longest_line
        cap = limits.get(col_idx, 36)
        ws.column_dimensions[get_column_letter(col_idx)].width = max(10, min(max_len + 3, cap))


def _style_table_header(ws, row_idx: int, col_count: int) -> None:
    ws.row_dimensions[row_idx].height = 24
    for col_idx in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center" if col_idx == 1 else "left", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER


def _write_detail_row(ws, row_idx: int, number: int, item: dict[str, Any], zebra: bool) -> None:
    values = [
        number,
        _safe(item.get("identifier", "")),
        _safe(item.get("name", "")),
        _safe(item.get("project_name", "")),
        _safe(item.get("state_name", "")),
        _safe(STATE_GROUP_LABELS.get(item.get("state_group", ""), item.get("state_group", ""))),
        _safe(PRIORITY_LABELS.get(item.get("priority", "none"), item.get("priority", "none"))),
        _safe(item.get("assignees", "")),
        _safe(item.get("labels", "")),
        _safe(item.get("cycle_name", "")),
        _safe(item.get("modules", "")),
        _safe(item.get("start_date", "")),
        _safe(item.get("target_date", "")),
        _safe(item.get("completed_at", "")),
        _safe(item.get("estimate", "")),
        _safe(item.get("description", "")),
    ]
    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=val)
        cell.font = BODY_FONT
        cell.border = CELL_BORDER
        if zebra:
            cell.fill = ZEBRA_FILL
        is_centered = col_idx in (1, 2, 7, 12, 13, 14, 15)
        cell.alignment = Alignment(
            horizontal="center" if is_centered else "left",
            vertical="top",
            wrap_text=col_idx in (3, 8, 9, 11, 16),
        )


def _build_summary_sheet(wb: Workbook, recap_data: dict[str, Any]) -> None:
    ws = wb.active
    ws.title = "Ringkasan"
    ws.views.sheetView[0].showGridLines = True

    # Title banner
    ws.merge_cells("A1:D1")
    title_cell = ws["A1"]
    title_cell.value = _safe(f"Rekap Tugas — {recap_data['workspace_name']}")
    title_cell.font = TITLE_FONT
    title_cell.fill = HEADER_FILL
    title_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 32

    # Metadata block
    period_start = recap_data.get("period_start") or "-"
    period_end = recap_data.get("period_end") or "-"
    state_labels = ", ".join(STATE_GROUP_LABELS.get(sg, sg) for sg in recap_data.get("state_groups", []))
    metadata_rows = [
        ("Workspace", recap_data["workspace_name"]),
        ("Cakupan Member", recap_data["assignee_scope_label"]),
        ("Periode Tanggal", f"{period_start} s/d {period_end}"),
        ("Filter Status", state_labels or "Semua"),
        ("Dibuat Pada", recap_data["generated_at"]),
    ]

    row_cursor = 3
    for label, value in metadata_rows:
        c_label = ws.cell(row=row_cursor, column=1, value=label)
        c_label.font = BOLD_FONT
        c_label.fill = SECTION_FILL
        c_label.border = CELL_BORDER
        ws.merge_cells(start_row=row_cursor, start_column=2, end_row=row_cursor, end_column=4)
        c_val = ws.cell(row=row_cursor, column=2, value=_safe(value))
        c_val.font = BODY_FONT
        c_val.border = CELL_BORDER
        for col in range(3, 5):
            ws.cell(row=row_cursor, column=col).border = CELL_BORDER
        row_cursor += 1

    # KPI overview
    summary = recap_data["summary"]
    row_cursor += 1
    ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=4)
    kpi_title = ws.cell(row=row_cursor, column=1, value="Ringkasan Statistik")
    kpi_title.font = SECTION_FONT
    kpi_title.fill = ACCENT_FILL
    ws.row_dimensions[row_cursor].height = 22
    row_cursor += 1

    kpi_rows = [
        ("Total Tugas Terekap", summary["total_tasks"]),
        ("Tugas Selesai (Completed)", summary["completed_tasks"]),
        ("Jumlah Project Terlibat", summary["total_projects"]),
    ]
    for label, val in kpi_rows:
        c1 = ws.cell(row=row_cursor, column=1, value=label)
        c1.font = BOLD_FONT
        c1.border = CELL_BORDER
        c2 = ws.cell(row=row_cursor, column=2, value=val)
        c2.font = BOLD_FONT
        c2.alignment = Alignment(horizontal="right")
        c2.border = CELL_BORDER
        row_cursor += 1

    # Breakdown by Project
    row_cursor += 1
    ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=4)
    proj_title = ws.cell(row=row_cursor, column=1, value="Breakdown per Project")
    proj_title.font = SECTION_FONT
    proj_title.fill = ACCENT_FILL
    ws.row_dimensions[row_cursor].height = 22
    row_cursor += 1

    for col_idx, text in enumerate(["No", "Project", "Jumlah Tugas", "Persentase"], start=1):
        ws.cell(row=row_cursor, column=col_idx, value=text)
    _style_table_header(ws, row_cursor, 4)
    row_cursor += 1

    total_tasks = summary["total_tasks"] or 0
    for idx, proj in enumerate(summary["by_project"], start=1):
        pct = f"{(proj['count'] / total_tasks * 100):.1f}%" if total_tasks > 0 else "0.0%"
        vals = [idx, _safe(proj["project_name"]), proj["count"], pct]
        for col_idx, val in enumerate(vals, start=1):
            cell = ws.cell(row=row_cursor, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = CELL_BORDER
            if idx % 2 == 0:
                cell.fill = ZEBRA_FILL
            cell.alignment = Alignment(horizontal="center" if col_idx in (1, 3, 4) else "left")
        row_cursor += 1

    if not summary["by_project"]:
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=4)
        empty_cell = ws.cell(row=row_cursor, column=1, value="Tidak ada tugas pada periode & filter ini.")
        empty_cell.font = BODY_FONT
        row_cursor += 1

    # Breakdown by Priority
    row_cursor += 1
    ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=4)
    prio_title = ws.cell(row=row_cursor, column=1, value="Breakdown per Prioritas")
    prio_title.font = SECTION_FONT
    prio_title.fill = ACCENT_FILL
    ws.row_dimensions[row_cursor].height = 22
    row_cursor += 1

    for col_idx, text in enumerate(["No", "Prioritas", "Jumlah Tugas", "Persentase"], start=1):
        ws.cell(row=row_cursor, column=col_idx, value=text)
    _style_table_header(ws, row_cursor, 4)
    row_cursor += 1

    for idx, prio_key in enumerate(["urgent", "high", "medium", "low", "none"], start=1):
        count = summary["by_priority"].get(prio_key, 0)
        pct = f"{(count / total_tasks * 100):.1f}%" if total_tasks > 0 else "0.0%"
        vals = [idx, PRIORITY_LABELS[prio_key], count, pct]
        for col_idx, val in enumerate(vals, start=1):
            cell = ws.cell(row=row_cursor, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = CELL_BORDER
            if idx % 2 == 0:
                cell.fill = ZEBRA_FILL
            cell.alignment = Alignment(horizontal="center" if col_idx in (1, 3, 4) else "left")
        row_cursor += 1

    _apply_auto_width(ws, {1: 28, 2: 34, 3: 18, 4: 16})


def _build_detail_sheet(wb: Workbook, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(title="Detail Tugas")
    ws.views.sheetView[0].showGridLines = True

    for col_idx, header in enumerate(DETAIL_HEADERS, start=1):
        ws.cell(row=1, column=col_idx, value=header)
    _style_table_header(ws, 1, len(DETAIL_HEADERS))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(DETAIL_HEADERS))}{max(len(rows) + 1, 1)}"

    for idx, item in enumerate(rows, start=1):
        _write_detail_row(ws, idx + 1, idx, item, zebra=(idx % 2 == 0))

    _apply_auto_width(ws, COLUMN_MAX_WIDTHS)


def _build_per_project_sheet(wb: Workbook, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(title="Per Project")
    ws.views.sheetView[0].showGridLines = True

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in rows:
        grouped[item.get("project_name") or "Tanpa Project"].append(item)

    row_cursor = 1
    if not grouped:
        ws.cell(row=1, column=1, value="Tidak ada tugas pada periode & filter ini.").font = BODY_FONT
        _apply_auto_width(ws)
        return

    for project_name, project_rows in sorted(grouped.items(), key=lambda x: x[0].lower()):
        ws.merge_cells(
            start_row=row_cursor,
            start_column=1,
            end_row=row_cursor,
            end_column=len(DETAIL_HEADERS),
        )
        banner = ws.cell(
            row=row_cursor,
            column=1,
            value=_safe(f"Project: {project_name} ({len(project_rows)} tugas)"),
        )
        banner.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        banner.fill = SUBHEADER_FILL
        banner.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[row_cursor].height = 24
        row_cursor += 1

        for col_idx, header in enumerate(DETAIL_HEADERS, start=1):
            ws.cell(row=row_cursor, column=col_idx, value=header)
        _style_table_header(ws, row_cursor, len(DETAIL_HEADERS))
        row_cursor += 1

        for idx, item in enumerate(project_rows, start=1):
            _write_detail_row(ws, row_cursor, idx, item, zebra=(idx % 2 == 0))
            row_cursor += 1

        row_cursor += 1

    _apply_auto_width(ws, COLUMN_MAX_WIDTHS)


def generate_recap_workbook(recap_data: dict[str, Any]) -> bytes:
    """Generate a formatted multi-sheet Excel (.xlsx) work recap workbook."""
    wb = Workbook()
    rows = recap_data.get("rows", [])

    _build_summary_sheet(wb, recap_data)
    _build_detail_sheet(wb, rows)
    _build_per_project_sheet(wb, rows)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
