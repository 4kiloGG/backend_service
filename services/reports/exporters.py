"""Unicode/Amharic-safe report exporters for CSV, Excel (.xlsx), and PDF."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from schemas.reports import ReportColumnMeta, ReportFormat

DEFAULT_ORGANIZATION = "Gibi Gubae Student Fellowship — ጊቢ ጉባኤ"
FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


@dataclass(frozen=True)
class FooterConfig:
    include_stamp_footer: bool = False
    organization: Optional[str] = None
    prepared_by: Optional[str] = None
    approved_by: Optional[str] = None


def _format_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _format_filters(filters: Dict[str, Any]) -> str:
    active = [f"{k}={v}" for k, v in (filters or {}).items() if v is not None and v != ""]
    return ", ".join(active) if active else "None"


def _render_csv(
    *,
    title: str,
    data_source: str,
    columns: List[ReportColumnMeta],
    rows: List[Dict[str, Any]],
    filters: Dict[str, Any],
    generated_at: datetime,
    footer: FooterConfig,
) -> Tuple[bytes, str, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([col.label for col in columns])
    for row in rows:
        writer.writerow([_format_cell(row.get(col.key)) for col in columns])

    if footer.include_stamp_footer:
        writer.writerow([])
        writer.writerow(["Report", title])
        writer.writerow(["Data Source", data_source])
        writer.writerow(["Organization", footer.organization or DEFAULT_ORGANIZATION])
        writer.writerow(["Prepared By", footer.prepared_by or "______________________"])
        writer.writerow(["Approved By", footer.approved_by or "______________________"])
        writer.writerow(["Official Stamp / Signature", "[ Verified Stamp & Signature ]"])
        writer.writerow(["Generated At", generated_at.isoformat()])

    return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"


def _render_xlsx(
    *,
    title: str,
    data_source: str,
    columns: List[ReportColumnMeta],
    rows: List[Dict[str, Any]],
    filters: Dict[str, Any],
    generated_at: datetime,
    footer: FooterConfig,
) -> Tuple[bytes, str, str]:
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"

    header_fill = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
    title_font = Font(bold=True, size=13)
    meta_font = Font(italic=True, size=10, color="555555")
    header_font = Font(bold=True, size=11)

    ws.append([title])
    ws.cell(row=1, column=1).font = title_font

    meta_line = (
        f"Source: {data_source} | Generated: {generated_at.strftime('%Y-%m-%d %H:%M UTC')} | "
        f"Rows: {len(rows)} | Filters: {_format_filters(filters)}"
    )
    ws.append([meta_line])
    ws.cell(row=2, column=1).font = meta_font
    ws.append([])

    header_row_idx = 4
    ws.append([col.label for col in columns])
    for col_idx in range(1, len(columns) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    for row in rows:
        ws.append([_format_cell(row.get(col.key)) for col in columns])

    # Auto-fit column widths (capped at 48 characters)
    for col_idx, col in enumerate(columns, start=1):
        max_len = len(col.label)
        for row in rows:
            val_len = len(_format_cell(row.get(col.key)))
            if val_len > max_len:
                max_len = val_len
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 48)

    if footer.include_stamp_footer:
        ws.append([])
        footer_rows = [
            ("Organization", footer.organization or DEFAULT_ORGANIZATION),
            ("Prepared By", footer.prepared_by or "______________________"),
            ("Approved By", footer.approved_by or "______________________"),
            ("Official Stamp / Signature", "[ Official Stamp ]"),
            ("Generated At", generated_at.strftime("%Y-%m-%d %H:%M UTC")),
        ]
        for label, value in footer_rows:
            row_idx = ws.max_row + 1
            ws.cell(row=row_idx, column=1, value=label).font = Font(bold=True)
            ws.cell(row=row_idx, column=2, value=value)

    out = io.BytesIO()
    wb.save(out)
    return (
        out.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xlsx",
    )


def _configure_pdf_fonts(pdf: FPDF) -> None:
    regular = FONT_DIR / "NotoSans-Regular.ttf"
    bold = FONT_DIR / "NotoSans-Bold.ttf"
    ethiopic_regular = FONT_DIR / "NotoSansEthiopic-Regular.ttf"
    ethiopic_bold = FONT_DIR / "NotoSansEthiopic-Bold.ttf"
    pdf.add_font("NotoSans", "", str(regular))
    pdf.add_font("NotoSans", "B", str(bold))
    pdf.add_font("NotoSansEthiopic", "", str(ethiopic_regular))
    pdf.add_font("NotoSansEthiopic", "B", str(ethiopic_bold))
    pdf.set_fallback_fonts(["NotoSansEthiopic"])


def _render_pdf(
    *,
    title: str,
    data_source: str,
    columns: List[ReportColumnMeta],
    rows: List[Dict[str, Any]],
    filters: Dict[str, Any],
    generated_at: datetime,
    footer: FooterConfig,
) -> Tuple[bytes, str, str]:
    orientation = "L" if len(columns) > 6 else "P"
    pdf = FPDF(orientation=orientation, unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    _configure_pdf_fonts(pdf)
    pdf.add_page()

    # Header block
    pdf.set_font("NotoSans", "B", 15)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, title)
    pdf.set_font("NotoSans", "", 9)
    pdf.set_text_color(80, 80, 80)
    meta = (
        f"Source: {data_source}   |   Generated: {generated_at.strftime('%Y-%m-%d %H:%M UTC')}   |   "
        f"Rows: {len(rows)}   |   Filters: {_format_filters(filters)}"
    )
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 5, meta)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)

    if not rows:
        pdf.set_font("NotoSans", "", 10)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, "No matching records found for the selected filters.")
    else:
        font_size = 7 if len(columns) > 8 else 8
        pdf.set_font("NotoSans", "", font_size)
        with pdf.table(
            borders_layout="ALL",
            cell_fill_color=(248, 250, 252),
            cell_fill_mode="ROWS",
            line_height=5.2,
            padding=1.5,
            repeat_headings=1,
        ) as table:
            header_row = table.row()
            pdf.set_font("NotoSans", "B", font_size)
            for col in columns:
                header_row.cell(col.label)
            pdf.set_font("NotoSans", "", font_size)
            for row in rows:
                data_row = table.row()
                for col in columns:
                    data_row.cell(_format_cell(row.get(col.key)))

    if footer.include_stamp_footer:
        if pdf.get_y() > pdf.h - 55:
            pdf.add_page()
        else:
            pdf.ln(8)
        start_y = pdf.get_y()
        pdf.set_draw_color(120, 120, 120)
        pdf.line(pdf.l_margin, start_y, pdf.w - pdf.r_margin, start_y)
        pdf.ln(3)

        org = footer.organization or DEFAULT_ORGANIZATION
        prepared = footer.prepared_by or "______________________"
        approved = footer.approved_by or "______________________"
        date_str = generated_at.strftime("%Y-%m-%d")

        usable_w = pdf.w - pdf.l_margin - pdf.r_margin
        stamp_w = 48
        left_w = usable_w - stamp_w - 6
        box_y = pdf.get_y()

        pdf.set_font("NotoSans", "B", 10)
        pdf.set_xy(pdf.l_margin, box_y)
        pdf.multi_cell(left_w, 5.5, org)
        pdf.set_font("NotoSans", "", 9)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(left_w, 5.5, f"Prepared By: {prepared}    Signature: ________________")
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(left_w, 5.5, f"Approved By: {approved}    Signature: ________________")
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(left_w, 5.5, f"Date: {date_str}")

        stamp_x = pdf.l_margin + left_w + 6
        pdf.rect(stamp_x, box_y, stamp_w, 26)
        pdf.set_xy(stamp_x, box_y + 9)
        pdf.set_font("NotoSans", "B", 8)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(stamp_w, 5, "OFFICIAL STAMP", align="C")
        pdf.set_text_color(0, 0, 0)

    return bytes(pdf.output()), "application/pdf", "pdf"


def render_report(
    *,
    fmt: ReportFormat,
    title: str,
    data_source: str,
    columns: List[ReportColumnMeta],
    rows: List[Dict[str, Any]],
    filters: Dict[str, Any],
    generated_at: datetime,
    footer: FooterConfig,
) -> Tuple[bytes, str, str]:
    if fmt == "csv":
        return _render_csv(
            title=title,
            data_source=data_source,
            columns=columns,
            rows=rows,
            filters=filters,
            generated_at=generated_at,
            footer=footer,
        )
    if fmt == "xlsx":
        return _render_xlsx(
            title=title,
            data_source=data_source,
            columns=columns,
            rows=rows,
            filters=filters,
            generated_at=generated_at,
            footer=footer,
        )
    if fmt == "pdf":
        return _render_pdf(
            title=title,
            data_source=data_source,
            columns=columns,
            rows=rows,
            filters=filters,
            generated_at=generated_at,
            footer=footer,
        )
    raise ValueError(f"Unsupported report format: {fmt}")
