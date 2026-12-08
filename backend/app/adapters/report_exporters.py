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

    _xlsx_summary_sheet(wb, report)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xlsx_summary_sheet(wb, report: ReportDetail) -> None:
    """Readable summary for the project team: narrative, line-item table and native Excel charts."""
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill

    t = report.totals
    ws = wb.create_sheet("Summary")
    ws["A1"] = f"Summary - {report.summary.report_number}"
    ws["A1"].font = Font(bold=True, size=14, color="800000")
    ws["A2"] = f"{report.project_code} - {report.project_title} | {report.period_label}"
    ws["A2"].font = Font(italic=True, color="666666")
    ws["A3"] = "For the project team; not part of the DOST Form 3-A submission."
    ws["A3"].font = Font(size=9, color="666666")

    row = 5
    for para in [p for p in report.summary_text.split("\n\n") if p.strip()]:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        cell = ws.cell(row=row, column=1, value=para)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = max(30, 15 * (len(para) // 110 + 1))
        row += 1

    row += 1
    for label, value in (("DOST claimed this report", t.dost_this_report), ("Cumulative DOST to date", t.cumulative_dost),
                         ("Approved DOST budget", t.approved_dost_budget), ("Unexpended DOST balance", t.balance_dost),
                         ("CIT-U counterpart (annex)", t.citu_this_report)):
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        c = ws.cell(row=row, column=3, value=float(value))
        c.number_format = MONEY
        row += 1

    row += 1
    header_row = row
    headers = ["Item", "Category", "Approved DOST", "Prior reports", "This report", "Remaining", "% used"]
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="800000")
    for li in report.line_items:
        row += 1
        approved = float(li.approved_dost)
        pct = (float(li.cumulative) / approved * 100) if approved else None
        values = [li.item_code, li.category_name, approved, float(li.prior_dost), float(li.this_report),
                  max(float(li.balance), 0.0), round(pct, 1) if pct is not None else None]
        for col, v in enumerate(values, start=1):
            c = ws.cell(row=row, column=col, value=v)
            if 3 <= col <= 6:
                c.number_format = MONEY
    last_row = row
    for col, width in zip("ABCDEFGH", (12, 30, 16, 16, 16, 16, 10, 4)):
        ws.column_dimensions[col].width = width

    if report.line_items:
        chart = BarChart()
        chart.type = "bar"
        chart.grouping = "stacked"
        chart.overlap = 100
        chart.gapWidth = 60
        chart.title = "DOST budget per line item: used vs. remaining"
        chart.x_axis.title = None
        chart.y_axis.title = "PHP"
        chart.y_axis.majorGridlines = None
        data = Reference(ws, min_col=4, max_col=6, min_row=header_row, max_row=last_row)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=header_row + 1, max_row=last_row))
        for series, color in zip(chart.series, ("84B9F3", "257DE0", "D9E8FB")):
            series.graphicalProperties.solidFill = color
            series.graphicalProperties.line.noFill = True
        chart.height = max(6.0, 1.2 * len(report.line_items) + 3)
        chart.width = 22
        ws.add_chart(chart, f"A{last_row + 3}")

        split_row = last_row + 3
        ws.cell(row=split_row, column=10, value="This report").font = Font(bold=True)
        ws.cell(row=split_row + 1, column=10, value="DOST claimed")
        ws.cell(row=split_row + 1, column=11, value=float(t.dost_this_report)).number_format = MONEY
        ws.cell(row=split_row + 2, column=10, value="CIT-U counterpart")
        ws.cell(row=split_row + 2, column=11, value=float(t.citu_this_report)).number_format = MONEY
        ws.column_dimensions["J"].width = 20
        ws.column_dimensions["K"].width = 16
        split = BarChart()
        split.type = "bar"
        split.title = "This report by funding source"
        split.legend = None
        split.y_axis.majorGridlines = None
        split.add_data(Reference(ws, min_col=11, min_row=split_row + 1, max_row=split_row + 2), titles_from_data=False)
        split.set_categories(Reference(ws, min_col=10, min_row=split_row + 1, max_row=split_row + 2))
        split.series[0].graphicalProperties.solidFill = "257DE0"
        split.series[0].graphicalProperties.line.noFill = True
        split.height, split.width = 5.5, 14
        ws.add_chart(split, f"J{split_row + 4}")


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

    _pdf_summary_page(pdf, report)
    return bytes(pdf.output())


def _rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def _pdf_summary_page(pdf, report: ReportDetail) -> None:
    """Final page for the project team: plain-language summary and two charts drawn natively."""
    t = report.totals
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(128, 0, 0)
    pdf.cell(0, 7, _latin1(f"Summary and charts - {report.summary.report_number}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(102, 102, 102)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.cell(0, 5, _latin1(f"{report.project_code} - {report.project_title} | {report.period_label} | "
                           "for the project team, not part of the DOST Form 3-A submission"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 9)
    for para in [p for p in report.summary_text.split("\n\n") if p.strip()]:
        pdf.multi_cell(0, 4.6, _latin1(para), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    # Key figures
    pdf.ln(1)
    x0 = pdf.l_margin
    figures = (("DOST claimed", t.dost_this_report), ("Cumulative DOST", t.cumulative_dost),
               ("Approved DOST", t.approved_dost_budget), ("Unexpended", t.balance_dost),
               ("CIT-U annex", t.citu_this_report))
    w = (pdf.w - pdf.l_margin - pdf.r_margin) / len(figures)
    y = pdf.get_y()
    for i, (label, value) in enumerate(figures):
        pdf.set_xy(x0 + i * w, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(102, 102, 102)
        pdf.cell(w, 4, _latin1(label))
        pdf.set_xy(x0 + i * w, y + 4.5)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(25, 25, 25)
        pdf.cell(w, 6, _latin1(f"PHP {_money(value)}"))
    pdf.set_y(y + 14)

    # Chart 1: DOST budget per line item (prior reports + this report + remaining)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "DOST budget per line item", new_x="LMARGIN", new_y="NEXT")
    legend = (("Earlier reports", "#84b9f3"), ("This report", "#257de0"), ("Remaining", "#cce3fd"), ("Over budget", "#dc3c3d"))
    lx = x0
    pdf.set_font("Helvetica", "", 7.5)
    for label, color in legend:
        pdf.set_fill_color(*_rgb(color))
        pdf.rect(lx, pdf.get_y() + 1, 3, 3, style="F")
        pdf.set_xy(lx + 4, pdf.get_y())
        pdf.cell(28, 5, label)
        lx += 34
    pdf.ln(7)
    label_w, bar_x, bar_w = 62, x0 + 64, 135
    for li in report.line_items:
        if pdf.get_y() > pdf.h - 30:
            pdf.add_page()
        y = pdf.get_y()
        approved = float(li.approved_dost)
        prior, this = float(li.prior_dost), float(li.this_report)
        pdf.set_xy(x0, y)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(label_w, 5, _latin1(f"{li.item_code}  {li.category_name}"[:42]))
        pdf.set_fill_color(*_rgb("#cce3fd"))
        pdf.rect(bar_x, y + 0.8, bar_w, 3.6, style="F")
        if approved > 0:
            over = prior + this > approved
            if over:
                pdf.set_fill_color(*_rgb("#dc3c3d"))
                pdf.rect(bar_x, y + 0.8, bar_w, 3.6, style="F")
            else:
                pw = bar_w * prior / approved
                tw = bar_w * this / approved
                if pw > 0:
                    pdf.set_fill_color(*_rgb("#84b9f3"))
                    pdf.rect(bar_x, y + 0.8, pw, 3.6, style="F")
                if tw > 0:
                    pdf.set_fill_color(*_rgb("#257de0"))
                    pdf.rect(bar_x + pw, y + 0.8, tw, 3.6, style="F")
            pct = (prior + this) / approved * 100
            note = f"PHP {_money(li.cumulative)} of {_money(li.approved_dost)} ({pct:.0f}%)" + (" - over" if over else "")
        else:
            note = f"PHP {_money(li.cumulative)} (no DOST allotment)"
        pdf.set_xy(bar_x + bar_w + 3, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 5, _latin1(note))
        pdf.set_y(y + 7)

    # Chart 2: this report by funding source
    total = float(t.dost_this_report) + float(t.citu_this_report)
    if total > 0:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "This report by funding source", new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 1
        full_w = pdf.w - pdf.l_margin - pdf.r_margin
        x = x0
        for label, value, color in (("DOST reimbursable", float(t.dost_this_report), "#257de0"),
                                    ("CIT-U counterpart", float(t.citu_this_report), "#f47230")):
            if value <= 0:
                continue
            seg = full_w * value / total
            pdf.set_fill_color(*_rgb(color))
            pdf.rect(x, y, max(seg - 0.6, 0.5), 7, style="F")
            if seg > 40:
                pdf.set_xy(x + 2, y + 1)
                pdf.set_text_color(255, 255, 255)
                pdf.set_font("Helvetica", "B", 8)
                pdf.cell(seg - 4, 5, _latin1(f"{label} {value / total * 100:.0f}%"))
                pdf.set_text_color(0, 0, 0)
            x += seg
        pdf.set_xy(x0, y + 9)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 5, _latin1(f"DOST reimbursable PHP {_money(t.dost_this_report)}  |  "
                               f"CIT-U counterpart PHP {_money(t.citu_this_report)}"), new_x="LMARGIN", new_y="NEXT")
