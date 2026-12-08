"""
Excel (openpyxl) and PDF (fpdf2) exporters for the compiled DOST Form 3-A
(SDD ExcelExportAdapter / ReportExportToolbar, REQ-401).
"""
import io
from decimal import Decimal
from typing import List

from backend.app.schemas.report import ReportDetail, ReportItemRead

MONEY = '#,##0.00'


def _money(value: Decimal) -> str:
    return f"{Decimal(value):,.2f}"


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def export_xlsx(report: ReportDetail) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    bold = Font(bold=True)
    title_font = Font(bold=True, size=14, color="800000")
    head_fill = PatternFill("solid", fgColor="800000")
    head_font = Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="999999")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    link_font = Font(color="0563C1", underline="single")

    def header_block(ws, title: str) -> int:
        s = report.summary
        ws["A1"] = title
        ws["A1"].font = title_font
        rows = [
            ("Report No.", s.report_number),
            ("Project", f"{report.project_code} - {report.project_title}"),
            ("Funding Agency", report.funding_agency),
            ("Implementing Agency", report.implementing_agency),
            ("Project Duration", f"{report.project_start.isoformat()} to {report.project_end.isoformat()}"),
            ("Reporting Period", f"{s.period_start.isoformat()} to {s.period_end.isoformat()}"),
            ("Generated", f"{s.generated_at:%Y-%m-%d %H:%M} by {s.generated_by or '-'}"),
        ]
        for i, (k, v) in enumerate(rows, start=3):
            ws.cell(row=i, column=1, value=k).font = bold
            ws.cell(row=i, column=2, value=v)
        return 3 + len(rows) + 1

    def table(ws, start_row: int, headers: List[str], widths: List[int]) -> int:
        for c, (h, w) in enumerate(zip(headers, widths), start=1):
            cell = ws.cell(row=start_row, column=c, value=h)
            cell.font, cell.fill, cell.border = head_font, head_fill, box
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(c)].width = w
        return start_row + 1

    def item_rows(ws, row: int, items: List[ReportItemRead], brought_forward: Decimal | None) -> int:
        if brought_forward is not None:
            ws.cell(row=row, column=5, value="Balance brought forward from prior reports").font = Font(italic=True)
            c = ws.cell(row=row, column=8, value=float(brought_forward))
            c.number_format = MONEY
            row += 1
        for it in items:
            values = [it.seq, it.expense_date.isoformat(), it.or_number or "", it.payee, it.particulars,
                      it.line_item_code or "", float(it.amount), float(it.cumulative)]
            for col, v in enumerate(values, start=1):
                cell = ws.cell(row=row, column=col, value=v)
                cell.border = box
                if col in (7, 8):
                    cell.number_format = MONEY
            link_cell = ws.cell(row=row, column=9, value="Open receipt" if it.drive_url else "-")
            link_cell.border = box
            if it.drive_url:
                link_cell.hyperlink = it.drive_url
                link_cell.font = link_font
            row += 1
        return row

    headers = ["No.", "Date", "OR / Invoice No.", "Payee", "Particulars", "Line Item",
               "Amount (PHP)", "Cumulative Total (PHP)", "Receipt (Google Drive)"]
    widths = [6, 12, 18, 30, 36, 12, 16, 20, 22]

    # Sheet 1: DOST Form 3-A
    ws = wb.active
    ws.title = "Form 3-A (DOST)"
    row = header_block(ws, "DOST Form 3-A - Liquidation Report (DOST Reimbursable)")
    row = table(ws, row, headers, widths)
    row = item_rows(ws, row, report.dost_items, report.totals.prior_cumulative_dost)
    t = report.totals
    for label, value in (
        ("Total this report", t.dost_this_report),
        ("Prior cumulative disbursements", t.prior_cumulative_dost),
        ("Cumulative disbursements to date", t.cumulative_dost),
        ("Approved DOST budget (line items)", t.approved_dost_budget),
        ("Unexpended balance", t.balance_dost),
    ):
        ws.cell(row=row, column=6, value=label).font = bold
        c = ws.cell(row=row, column=7, value=float(value))
        c.number_format, c.font = MONEY, bold
        row += 1
    row += 2
    for c, label in ((1, "Prepared by:"), (4, "Certified correct:"), (7, "Noted by:")):
        ws.cell(row=row, column=c, value=label).font = bold
    row += 3
    for c, label in ((1, report.summary.generated_by or "________________"), (4, "Project Leader"), (7, "Accountant / Head of Agency")):
        ws.cell(row=row, column=c, value=label)
    ws.freeze_panes = "A12"  # keep the column headings (row 11) visible

    # Sheet 2: line-item summary
    ws2 = wb.create_sheet("Line-Item Summary")
    row = header_block(ws2, "DOST Disbursements by Line Item")
    row = table(ws2, row, ["Item Code", "Category", "Approved DOST (PHP)", "Prior Reports (PHP)",
                           "This Report (PHP)", "Cumulative (PHP)", "Balance (PHP)"], [12, 34, 18, 18, 18, 18, 18])
    for li in report.line_items:
        for col, v in enumerate([li.item_code, li.category_name, float(li.approved_dost), float(li.prior_dost),
                                 float(li.this_report), float(li.cumulative), float(li.balance)], start=1):
            cell = ws2.cell(row=row, column=col, value=v)
            cell.border = box
            if col >= 3:
                cell.number_format = MONEY
        row += 1

    # Sheet 3: CIT-U annex
    ws3 = wb.create_sheet("CIT-U Annex")
    row = header_block(ws3, "Annex - CIT-U Counterpart Expenses (not claimed from DOST)")
    row = table(ws3, row, headers, widths)
    row = item_rows(ws3, row, report.citu_items, None)
    ws3.cell(row=row, column=6, value="Total CIT-U counterpart").font = bold
    c = ws3.cell(row=row, column=7, value=float(t.citu_this_report))
    c.number_format, c.font = MONEY, bold

    if report.warnings:
        ws4 = wb.create_sheet("Notes")
        ws4["A1"] = "Items to check before submission"
        ws4["A1"].font = title_font
        ws4.column_dimensions["A"].width = 120
        for i, w in enumerate(report.warnings, start=3):
            ws4.cell(row=i, column=1, value=w)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _latin1(text) -> str:
    """Core PDF fonts are Latin-1 only; replace anything else (e.g. the peso sign)."""
    return str(text if text is not None else "").replace("₱", "PHP ").replace("–", "-").replace("—", "-") \
        .encode("latin-1", "replace").decode("latin-1")


def export_pdf(report: ReportDetail) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    s, t = report.summary, report.totals

    class Form3APdf(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "I", 7)
            self.cell(0, 8, _latin1(f"{s.report_number}  |  Generated by Liquidio  |  Page {self.page_no()}/{{nb}}"), align="C")

    pdf = Form3APdf(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(10, 10, 10)
    head = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=(128, 0, 0))

    def header(title: str):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(128, 0, 0)
        pdf.cell(0, 7, _latin1(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 8.5)
        for k, v in (
            ("Report No.", s.report_number),
            ("Project", f"{report.project_code} - {report.project_title}"),
            ("Funding / Implementing Agency", f"{report.funding_agency} / {report.implementing_agency}"),
            ("Reporting Period", f"{s.period_start.isoformat()} to {s.period_end.isoformat()}"),
        ):
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(48, 5, _latin1(k))
            pdf.set_font("Helvetica", "", 8.5)
            pdf.cell(0, 5, _latin1(v), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    def items_table(items: List[ReportItemRead], brought_forward: Decimal | None):
        pdf.set_font("Helvetica", "", 7.5)
        widths = (9, 19, 27, 45, 70, 17, 25, 28, 37)
        with pdf.table(col_widths=widths, headings_style=head, line_height=4.5,
                       text_align=("CENTER", "LEFT", "LEFT", "LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT", "LEFT")) as table:
            table.row(["No.", "Date", "OR / Invoice No.", "Payee", "Particulars", "Line Item",
                       "Amount (PHP)", "Cumulative (PHP)", "Receipt"])
            if brought_forward is not None:
                r = table.row()
                for v in ("", "", "", "", "Balance brought forward from prior reports", "", "", _money(brought_forward), ""):
                    r.cell(_latin1(v))
            for it in items:
                r = table.row()
                for v in (it.seq, it.expense_date.isoformat(), it.or_number or "-", it.payee, it.particulars,
                          it.line_item_code or "", _money(it.amount), _money(it.cumulative)):
                    r.cell(_latin1(v))
                if it.drive_url:
                    r.cell("Google Drive", link=it.drive_url)
                else:
                    r.cell("-")

    # DOST Form 3-A
    header("DOST Form 3-A - Liquidation Report (DOST Reimbursable)")
    items_table(report.dost_items, t.prior_cumulative_dost)
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 8.5)
    for label, value in (
        ("Total this report", t.dost_this_report),
        ("Prior cumulative disbursements", t.prior_cumulative_dost),
        ("Cumulative disbursements to date", t.cumulative_dost),
        ("Approved DOST budget (line items)", t.approved_dost_budget),
        ("Unexpended balance", t.balance_dost),
    ):
        pdf.set_x(150)
        pdf.cell(80, 5, _latin1(label))
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(40, 5, _latin1(_money(value)), align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.5)

    pdf.ln(10)
    y = pdf.get_y()
    for x, label, name in ((10, "Prepared by:", report.summary.generated_by or ""),
                           (105, "Certified correct:", "Project Leader"),
                           (200, "Noted by:", "Accountant / Head of Agency")):
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(80, 5, _latin1(label))
        pdf.set_xy(x, y + 14)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(80, 5, "_______________________________")
        pdf.set_xy(x, y + 19)
        pdf.cell(80, 5, _latin1(name))

    # Line-item summary
    header("DOST Disbursements by Line Item")
    pdf.set_font("Helvetica", "", 8)
    with pdf.table(col_widths=(25, 80, 35, 35, 35, 35, 32), headings_style=head, line_height=5,
                   text_align=("LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT")) as table:
        table.row(["Item Code", "Category", "Approved DOST", "Prior Reports", "This Report", "Cumulative", "Balance"])
        for li in report.line_items:
            table.row([_latin1(v) for v in (li.item_code, li.category_name, _money(li.approved_dost), _money(li.prior_dost),
                                            _money(li.this_report), _money(li.cumulative), _money(li.balance))])

    # CIT-U annex
    header("Annex - CIT-U Counterpart Expenses (not claimed from DOST)")
    if report.citu_items:
        items_table(report.citu_items, None)
    else:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "No CIT-U counterpart items in this report.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 6, _latin1(f"Total CIT-U counterpart: PHP {_money(t.citu_this_report)}"), new_x="LMARGIN", new_y="NEXT")

    if report.warnings:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 6, "Items to check before submission", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8)
        for w in report.warnings:
            pdf.multi_cell(0, 4.5, _latin1(f"- {w}"), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
