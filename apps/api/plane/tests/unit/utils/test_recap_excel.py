# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import BytesIO

import pytest
from openpyxl import load_workbook

from plane.utils.exporters.recap_excel import generate_recap_workbook


def _sample_recap_data(rows=None):
    rows = rows if rows is not None else [
        {
            "id": "1",
            "identifier": "PLN-1",
            "name": "Implementasi Login SSO",
            "project_id": "p1",
            "project_name": "Core Web",
            "state_name": "Done",
            "state_group": "completed",
            "priority": "high",
            "assignees": "Budi Santoso",
            "labels": "auth, backend",
            "cycle_name": "Sprint 1",
            "modules": "Authentication",
            "start_date": "2026-12-01",
            "target_date": "2026-12-05",
            "completed_at": "2026-12-04 15:30",
            "estimate": "5",
            "description": "Menambahkan login SSO untuk semua user.",
        },
        {
            "id": "2",
            "identifier": "MOB-4",
            "name": '=HYPERLINK("https://evil.test","click")',
            "project_id": "p2",
            "project_name": "Mobile App",
            "state_name": "Done",
            "state_group": "completed",
            "priority": "medium",
            "assignees": "Budi Santoso",
            "labels": "ui",
            "cycle_name": "",
            "modules": "",
            "start_date": "2026-12-02",
            "target_date": "2026-12-06",
            "completed_at": "2026-12-06 10:00",
            "estimate": "3",
            "description": "+1+2",
        },
    ]
    return {
        "workspace_name": "Magang Tech",
        "workspace_slug": "magang-tech",
        "period_start": "2026-12-01",
        "period_end": "2026-12-07",
        "assignee_scope_label": "Budi Santoso",
        "state_groups": ["completed"],
        "is_workspace_admin": True,
        "generated_at": "2026-12-07 14:00",
        "summary": {
            "total_tasks": len(rows),
            "completed_tasks": len(rows),
            "total_projects": len({r["project_id"] for r in rows}),
            "by_project": [
                {"project_id": "p1", "project_name": "Core Web", "count": 1},
                {"project_id": "p2", "project_name": "Mobile App", "count": 1},
            ]
            if rows
            else [],
            "by_priority": {"high": 1, "medium": 1} if rows else {},
            "by_state_group": {"completed": len(rows)} if rows else {},
        },
        "rows": rows,
    }


@pytest.mark.unit
class TestRecapExcelGenerator:
    def test_generates_three_sheets_with_dates(self):
        xlsx_bytes = generate_recap_workbook(_sample_recap_data())
        wb = load_workbook(filename=BytesIO(xlsx_bytes))

        assert wb.sheetnames == ["Ringkasan", "Detail Tugas", "Per Project"]

        detail = wb["Detail Tugas"]
        headers = [detail.cell(row=1, column=col).value for col in range(1, 17)]
        assert "Tanggal Mulai" in headers
        assert "Target Selesai" in headers
        assert "Tanggal Selesai" in headers

        start_col = headers.index("Tanggal Mulai") + 1
        target_col = headers.index("Target Selesai") + 1
        completed_col = headers.index("Tanggal Selesai") + 1

        assert detail.cell(row=2, column=2).value == "PLN-1"
        assert detail.cell(row=2, column=start_col).value == "2026-12-01"
        assert detail.cell(row=2, column=target_col).value == "2026-12-05"
        assert detail.cell(row=2, column=completed_col).value == "2026-12-04 15:30"

    def test_sanitizes_formula_injection_in_detail_and_per_project_sheets(self):
        xlsx_bytes = generate_recap_workbook(_sample_recap_data())
        wb = load_workbook(filename=BytesIO(xlsx_bytes))

        detail = wb["Detail Tugas"]
        name_cell = detail.cell(row=3, column=3)
        desc_cell = detail.cell(row=3, column=16)

        assert name_cell.data_type != "f"
        assert name_cell.value.startswith("'=HYPERLINK")
        assert desc_cell.data_type != "f"
        assert desc_cell.value == "'+1+2"

    def test_handles_empty_rows_gracefully(self):
        xlsx_bytes = generate_recap_workbook(_sample_recap_data(rows=[]))
        wb = load_workbook(filename=BytesIO(xlsx_bytes))

        assert wb.sheetnames == ["Ringkasan", "Detail Tugas", "Per Project"]
        assert wb["Detail Tugas"].max_row == 1
