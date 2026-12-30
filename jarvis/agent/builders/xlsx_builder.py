"""Builds a finished Excel workbook: styled header, sensible column widths, frozen header row."""
import re

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import plain, rows


def build(book, path):
    """book: {'sheets': [{'name', 'columns': [...], 'rows': [[...]]}]}. Cells starting with '=' are formulas."""
    wb = Workbook()
    wb.remove(wb.active)
    sheets = [s for s in book.get("sheets") or [] if isinstance(s, dict)]
    for sh in sheets[:8] or [{}]:
        name = re.sub(r"[\[\]:*?/\\]", "-", plain(sh.get("name"))).strip(" '")[:31]      # Excel refuses these in a sheet's name
        ws = wb.create_sheet(name or "Sheet")
        keys = sh.get("columns") if isinstance(sh.get("columns"), list) else []
        first = next((r for r in sh.get("rows") or [] if isinstance(r, dict)), None)
        keys = keys or (list(first) if first else [])
        cols, body = [plain(c) for c in keys], rows(sh.get("rows"), keys)[:2000]
        if cols:
            ws.append(cols)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1B2A41")
                c.alignment = Alignment(vertical="center")
            ws.freeze_panes = "A2"
        for row in body:
            ws.append([_num(v) for v in row])
            for cell, v in zip(ws[ws.max_row], row):
                if isinstance(v, str) and "," in v and isinstance(cell.value, (int, float)):
                    cell.number_format = "#,##0.00" if "." in v else "#,##0"
        for i in range(1, max(len(cols), max((len(r) for r in body), default=0)) + 1):
            width = max([len(str(ws.cell(r, i).value or "")) for r in range(1, min(ws.max_row, 200) + 1)] + [8])
            ws.column_dimensions[get_column_letter(i)].width = min(width + 2, 60)
    wb.save(path)
    return len(wb.sheetnames)


def _num(v):
    """Numbers as numbers, also "1,200". Phone numbers, codes (007) and very long numbers stay as written."""
    if isinstance(v, str) and re.fullmatch(r"-?(?:0|[1-9]\d{0,14}|[1-9]\d{0,2}(?:,\d{3})+)(?:\.\d+)?", v):
        v = v.replace(",", "")
        return float(v) if "." in v else int(v)
    return v


def check(path):
    wb = load_workbook(path)
    data = sum(any(c.value not in (None, "") for c in row) for ws in wb.worksheets for row in ws.iter_rows(min_row=2 if ws.freeze_panes else 1))
    return {"sheets": wb.sheetnames, "rows": sum(ws.max_row for ws in wb.worksheets), "data": data}
