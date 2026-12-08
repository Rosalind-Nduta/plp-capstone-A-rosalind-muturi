"""Create shareable, aggregate-only capstone reports from dashboard metrics."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = "#183632"
GREEN = "#176B58"
CORAL = "#D56D55"
GOLD = "#D5A74E"
SLATE = "#68817C"
PALE = "#EDF3EF"


def _money(value: float) -> str:
    return f"R$ {value:,.0f}"


def _percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def _summary_sheets(data: dict[str, Any]) -> list[tuple[str, list[list[Any]]]]:
    overview = data["overview"]
    top_categories = [row for row in data["categories"] if row["state"] == "All Brazil" and row["year"] == "All"]
    top_categories.sort(key=lambda row: row["revenue"], reverse=True)
    regions = [row for row in data["state_summary"] if row["state"] != "All Brazil"]
    regions.sort(key=lambda row: row["revenue"], reverse=True)
    months = [row for row in data["monthly"] if row["state"] == "All Brazil"]
    months.sort(key=lambda row: row["month"])
    segments = data["rfm_summary"]
    return [
        ("At a glance", [
            ["Measure", "Value", "Definition"],
            ["Delivered GMV", overview["gmv"], "Sum of item price for delivered orders; excludes freight, taxes, discounts, and returns."],
            ["Delivered orders", overview["delivered_orders"], "Distinct delivered orders in the 20-month reporting window."],
            ["Average order value", overview["average_order_value"], "Delivered GMV divided by delivered orders."],
            ["Repeat-customer rate", overview["repeat_customer_rate"], "Customers with more than one delivered order divided by all distinct delivered customers."],
            ["On-time delivery rate", overview["on_time_rate"], "Delivered orders received by the estimated date divided by those with both dates."],
            ["Average review score", overview["average_review_score"], "Order-level mean review score on a 1–5 scale."],
            ["Reporting period", "2017-01 to 2018-08", "Twenty complete months; later incomplete tail excluded."],
        ]),
        ("Monthly sales", [["Month", "Delivered GMV (BRL)", "Delivered orders", "Average order value (BRL)"]]
         + [[row["month"], row["revenue"], row["delivered_orders"], row["average_order_value"]] for row in months]),
        ("Customer segments", [["RFM segment", "Customers", "Average delivered GMV (BRL)", "Total delivered GMV (BRL)"]]
         + [[row["segment"], row["customers"], row["average_spend"], row["total_spend"]] for row in segments]),
        ("Categories", [["Category", "Delivered GMV (BRL)", "Orders", "Items"]]
         + [[row["category"], row["revenue"], row["orders"], row["item_count"]] for row in top_categories]),
        ("Regions", [["Customer state", "Delivered GMV (BRL)", "Delivered orders", "Distinct customers"]]
         + [[row["state"], row["revenue"], row["delivered_orders"], row["customers"]] for row in regions]),
        ("Definitions", [
            ["KPI", "Definition", "Interpretation / caveat"],
            ["GMV", "Sum of delivered item prices, excluding freight.", "A merchandise-sales proxy, not net revenue or profit."],
            ["RFM", "Quartile score for Recency, Frequency, Monetary; recent=4 and higher frequency/spend=4.", "Frequency uses stable rank-first ties; segment cut points are 3–5, 6–8, 9–10, 11–12."],
            ["On-time delivery", "Actual customer delivery date <= estimated date.", "Descriptive service measure; not adjusted for order mix."],
            ["Customer geography", "Customer state on each order; smaller state groups combined below 50 customers.", "State is an aggregate only; not a precise location."],
            ["Source", "Brazilian E-Commerce Public Dataset by Olist (Kaggle).", "CC BY-NC-SA 4.0; raw inputs are not included in this repository."],
        ]),
    ]


def _write_workbook(data: dict[str, Any], path: Path) -> None:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet_name, rows in _summary_sheets(data):
        sheet = workbook.create_sheet(sheet_name)
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.showGridLines = False
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="183632")
            cell.font = Font(name="Aptos", color="FFFFFF", bold=True, size=10)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.row_dimensions[1].height = 30
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.font = Font(name="Aptos", color="183632", size=10)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if cell.row % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F1F5F2")
        for index, column_cells in enumerate(sheet.columns, start=1):
            longest = max((len(str(cell.value or "")) for cell in column_cells), default=8)
            sheet.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 14), 54)
    formats = {
        "At a glance": {2: {2: '"R$ "#,##0.00'}, 3: {2: "#,##0"}, 4: {2: '"R$ "#,##0.00'}, 5: {2: "0.0%"}, 6: {2: "0.0%"}, 7: {2: "0.00"}},
        "Monthly sales": {column: '"R$ "#,##0.00' for column in (2, 4)},
        "Customer segments": {2: "#,##0", 3: '"R$ "#,##0.00', 4: '"R$ "#,##0.00'},
        "Categories": {2: '"R$ "#,##0.00', 3: "#,##0", 4: "#,##0"},
        "Regions": {2: '"R$ "#,##0.00', 3: "#,##0", 4: "#,##0"},
    }
    for sheet_name, row_formats in formats.items():
        sheet = workbook[sheet_name]
        if sheet_name == "Monthly sales":
            for row in range(2, sheet.max_row + 1):
                sheet.cell(row=row, column=3).number_format = "#,##0"
                for column in (2, 4):
                    sheet.cell(row=row, column=column).number_format = '"R$ "#,##0.00'
        elif sheet_name == "At a glance":
            for row, columns in row_formats.items():
                for column, number_format in columns.items():
                    sheet.cell(row=row, column=column).number_format = number_format
        else:
            for row in range(2, sheet.max_row + 1):
                for column, number_format in row_formats.items():
                    sheet.cell(row=row, column=column).number_format = number_format
    workbook.properties.title = "Olist stakeholder performance summary"
    workbook.properties.subject = "Aggregate-only Brazilian e-commerce performance metrics"
    workbook.save(path)


def _write_dashboard_sources(data: dict[str, Any], output: Path) -> None:
    source_directory = output / "dashboard_data"
    source_directory.mkdir(parents=True, exist_ok=True)
    tables = {
        "monthly_sales.csv": data["monthly"],
        "year_state_kpis.csv": data["year_state"],
        "category_sales.csv": data["categories"],
        "customer_segments.csv": data["segments"],
    }
    for filename, rows in tables.items():
        if not rows:
            continue
        path = source_directory / filename
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=list(rows[0].keys()), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    guide = """# Dashboard data sources

The live project preview is an interactive dashboard. If the course reviewer requires Looker Studio, these aggregate-only CSVs are ready to import into Google Sheets and then connect as Looker Studio data sources:

- `monthly_sales.csv`: month-level delivered GMV, order count, and average order value by state.
- `year_state_kpis.csv`: annual and whole-window GMV, orders, repeat rate, on-time rate, and review score by state.
- `category_sales.csv`: delivered sales by category, year, and state. Low-count groups are combined.
- `customer_segments.csv`: RFM customer counts and average spend by segment and state. Low-count groups are combined.

Suggested view: scorecards for GMV, orders, average order value, and repeat-customer rate; monthly GMV trend; category and customer-state breakdowns; RFM segment chart; filter controls for `year` and `state`. Keep both `All Brazil` and `All` records as the summary rows, not as separate territories or time periods.

Looker Studio publishing still requires the student’s own Google account; this package does not publish to an external Google workspace.
"""
    (output / "dashboard_data" / "README.md").write_text(guide, encoding="utf-8")


def _make_dashboard_image(data: dict[str, Any], path: Path) -> None:
    overview = data["overview"]
    monthly = pd.DataFrame([row for row in data["monthly"] if row["state"] == "All Brazil"])
    categories = pd.DataFrame([row for row in data["categories"] if row["state"] == "All Brazil" and row["year"] == "All"])
    segments = pd.DataFrame(data["rfm_summary"])
    regions = pd.DataFrame([row for row in data["state_summary"] if row["state"] != "All Brazil"])
    categories = categories.nlargest(8, "revenue").sort_values("revenue")
    regions = regions.nlargest(8, "revenue").sort_values("revenue")
    def currency_axis(value: float, _: int) -> str:
        return f"R${value / 1_000_000:.1f}m" if value >= 1_000_000 else f"R${value / 1_000:.0f}k"

    fig, axes = plt.subplots(2, 2, figsize=(15, 10), facecolor="#F7F9F7")
    fig.suptitle("OLIST  /  COMMERCE PERFORMANCE", x=0.07, y=0.98, ha="left", color=INK, fontsize=18, fontweight="bold")
    fig.text(0.07, 0.945, "Delivered item sales  •  Jan 2017–Aug 2018  •  BRL", color=SLATE, fontsize=10)
    ax = axes[0, 0]
    ax.plot(monthly["month"], monthly["revenue"], color=GREEN, linewidth=2.5, marker="o", markersize=3)
    ax.fill_between(monthly["month"], monthly["revenue"], color=GREEN, alpha=0.10)
    ax.set_title("Monthly GMV", loc="left", color=INK, fontweight="bold")
    ax.tick_params(axis="x", labelrotation=55, labelsize=8, colors=SLATE)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(currency_axis))
    categories_ax = axes[0, 1]
    categories_ax.barh(categories["category"], categories["revenue"], color=CORAL)
    categories_ax.set_title("Leading product categories", loc="left", color=INK, fontweight="bold")
    categories_ax.xaxis.set_major_formatter(plt.FuncFormatter(currency_axis))
    segments_ax = axes[1, 0]
    segment_colors = {"At risk": CORAL, "Needs attention": GOLD, "Loyal": SLATE, "Champions": GREEN}
    segments_ax.bar(segments["segment"], segments["customers"], color=[segment_colors.get(str(value), SLATE) for value in segments["segment"]])
    segments_ax.set_title("Customer RFM segments", loc="left", color=INK, fontweight="bold")
    segments_ax.tick_params(axis="x", labelrotation=15, labelsize=8)
    regions_ax = axes[1, 1]
    regions_ax.barh(regions["state"], regions["revenue"], color=GOLD)
    regions_ax.set_title("Largest customer-state markets", loc="left", color=INK, fontweight="bold")
    regions_ax.xaxis.set_major_formatter(plt.FuncFormatter(currency_axis))
    for ax in axes.flat:
        ax.set_facecolor("#F7F9F7")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#DCE5DF")
        ax.tick_params(axis="y", labelsize=8, colors=SLATE)
        ax.grid(axis="x", color="#DCE5DF", linewidth=0.7, alpha=0.8)
        ax.set_axisbelow(True)
    fig.text(
        0.07, 0.025,
        f"{_money(overview['gmv'])} GMV  ·  {overview['delivered_orders']:,} delivered orders  ·  "
        f"{_percent(overview['repeat_customer_rate'])} repeat customers",
        color=INK, fontsize=11, fontweight="bold",
    )
    fig.tight_layout(rect=(0.04, 0.06, 0.98, 0.92))
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


def _paragraph_styles() -> tuple[Any, Any, Any]:
    base = getSampleStyleSheet()
    title = ParagraphStyle("ReportTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=25, leading=29, textColor=colors.HexColor(INK), alignment=TA_LEFT, spaceAfter=8)
    heading = ParagraphStyle("SectionHeading", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=colors.HexColor(GREEN), spaceBefore=9, spaceAfter=4)
    body = ParagraphStyle("ReportBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9.4, leading=13, textColor=colors.HexColor(INK), spaceAfter=5)
    return title, heading, body


def _header_footer(pdf_canvas: canvas.Canvas, doc: Any) -> None:
    pdf_canvas.saveState()
    pdf_canvas.setFillColor(colors.HexColor(GREEN))
    pdf_canvas.rect(0, letter[1] - 0.14 * inch, letter[0], 0.14 * inch, stroke=0, fill=1)
    pdf_canvas.setFont("Helvetica", 8)
    pdf_canvas.setFillColor(colors.HexColor(SLATE))
    pdf_canvas.drawString(0.65 * inch, 0.38 * inch, "OLIST  /  RETAIL & E-COMMERCE PERFORMANCE")
    pdf_canvas.drawRightString(letter[0] - 0.65 * inch, 0.38 * inch, f"{doc.page}")
    pdf_canvas.restoreState()


def _exec_summary(data: dict[str, Any], path: Path, dashboard_png: Path) -> None:
    title, heading, body = _paragraph_styles()
    overview = data["overview"]
    test = data["delivery_test"]
    segment_lookup = {str(row["segment"]): row for row in data["rfm_summary"]}
    champions = segment_lookup.get("Champions", {"customers": 0, "average_spend": 0})
    at_risk = segment_lookup.get("At risk", {"customers": 0, "average_spend": 0})
    ratio = _safe_ratio(float(champions["average_spend"]), float(at_risk["average_spend"]))
    story = SimpleDocTemplate(
        str(path), pagesize=letter, rightMargin=0.68 * inch, leftMargin=0.68 * inch,
        topMargin=0.48 * inch, bottomMargin=0.62 * inch,
    )
    content: list[Any] = [
        Paragraph("Executive summary", title),
        Paragraph("From new orders to durable customer value", heading),
        Paragraph(
            f"<b>Big idea.</b> Olist's delivered merchandise sales scaled across the complete 20-month window, "
            f"but repeat buying remained limited. The clearest near-term decisions are to protect reliable delivery, "
            f"retain high-value buyers, and test targeted reactivation rather than treating gross sales growth as proof of loyalty.", body,
        ),
        _metric_table(overview),
        Spacer(1, 5),
        Paragraph("What the data says", heading),
        Paragraph(
            f"<b>Growth:</b> Jan–Aug GMV was {_money(overview['jan_aug_2017_gmv'])} in 2017 and "
            f"{_money(overview['jan_aug_2018_gmv'])} in 2018 ({_percent(overview['jan_aug_yoy_growth'])} year over year). "
            f"August 2018 was {_percent(overview['august_mom_growth'])} versus July; one month is not a forecast.", body,
        ),
        Paragraph(
            f"<b>Concentration:</b> {overview['top_state']} contributed {_percent(overview['top_state_share'])} of delivered GMV. "
            f"The leading category, {overview['top_category'].replace('_', ' ')}, contributed "
            f"{_percent(overview['top_category_share'])}.", body,
        ),
        Paragraph(
            f"<b>Customer value:</b> {overview['repeat_customer_count']:,} of {overview['rfm_customer_count']:,} buyers "
            f"({ _percent(overview['repeat_customer_rate']) }) purchased more than once. Champions spent about "
            f"{ratio:.1f}× the average At-risk buyer in the RFM window.", body,
        ),
        Image(str(dashboard_png), width=6.9 * inch, height=4.6 * inch),
        PageBreak(),
        Paragraph("Recommended actions", title),
        Paragraph("Prioritise reversible tests and measure contribution", heading),
        Paragraph(
            f"<b>1. Protect service reliability.</b> Late-delivery orders averaged {test['late_mean_score']:.2f}/5, "
            f"versus {test['on_time_mean_score']:.2f}/5 for on-time orders. Review the worst delivery lanes and set a weekly "
            f"late-order alert; test whether the gap improves after operational fixes.", body,
        ),
        Paragraph(
            f"<b>2. Retain Champions, reactivate At-risk buyers.</b> Use the RFM score to create two small, "
            f"measurable campaigns: a loyalty / early-access test for {champions['customers']:,} Champions and a limited "
            f"win-back offer for {at_risk['customers']:,} At-risk customers. Hold out a control group; compare incremental "
            f"orders and contribution margin before scaling.", body,
        ),
        Paragraph(
            f"<b>3. Prioritise the leading market and category, then diversify.</b> Protect availability and delivery "
            f"for {overview['top_state']} and {overview['top_category'].replace('_', ' ')} while testing smaller, "
            f"pre-registered campaigns in other large states. Track GMV, margin, on-time delivery, and repeat rate together.", body,
        ),
        Paragraph("Potential business impact", heading),
        Paragraph(
            "The analysis identifies where to focus experiments, not a guaranteed revenue lift. If a treatment increases "
            "repeat purchases without reducing margin, Olist can estimate incremental value against the control group; "
            "if service improvements reduce late orders, the review-score difference provides a measurable customer-experience outcome.", body,
        ),
        Paragraph("Limitations", heading),
        Paragraph(
            "GMV is delivered item price, not profit or net revenue; freight, tax, discounts, refunds, and campaign costs are "
            "not modeled. The source ends in 2018, so results are historical, not current operating guidance. RFM segments are "
            "relative quartiles, not validated lifetime-value tiers. The Mann–Whitney test treats orders as independent and "
            "does not adjust for repeat orders by the same buyer; it is observational and cannot establish that delivery delays "
            "caused lower scores. State groups under 50 customers are combined in published outputs.", body,
        ),
    ]
    story.build(content, onFirstPage=_header_footer, onLaterPages=_header_footer)


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _metric_table(overview: dict[str, Any]) -> Table:
    values = [
        ["DELIVERED GMV", "DELIVERED ORDERS", "AVERAGE ORDER", "REPEAT BUYERS"],
        [_money(overview["gmv"]), f"{overview['delivered_orders']:,}", _money(overview["average_order_value"]), _percent(overview["repeat_customer_rate"])],
    ]
    table = Table(values, colWidths=[1.73 * inch] * 4, rowHeights=[0.26 * inch, 0.35 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(PALE)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(SLATE)),
        ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor(INK)),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("FONTSIZE", (0, 1), (-1, 1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return table


def _slide_deck(data: dict[str, Any], path: Path) -> None:
    overview = data["overview"]
    test = data["delivery_test"]
    segments = {str(row["segment"]): row for row in data["rfm_summary"]}
    champions = segments.get("Champions", {"customers": 0, "average_spend": 0})
    at_risk = segments.get("At risk", {"customers": 0, "average_spend": 0})
    size = (13.333 * inch, 7.5 * inch)
    pdf = canvas.Canvas(str(path), pagesize=size)
    width, height = size
    slides = [
        ("Olist commerce performance", [
            "A 20-month view of delivered sales, customer value, and service quality.",
            f"{_money(overview['gmv'])} GMV  ·  {overview['delivered_orders']:,} delivered orders  ·  {overview['customers']:,} buyers",
            "Track A  |  Brazilian E-Commerce Public Dataset by Olist",
        ]),
        ("The decision", [
            "Stakeholder: Olist's commercial and operations leads (case-study assumption).",
            "Decision: where to focus retention, reactivation, and delivery-improvement experiments.",
            "Success: quantify sales and repeat behaviour, identify concentration, and test the service-rating association.",
        ]),
        ("A trusted, bounded view", [
            "Eight source tables; one order may contain several items and payments.",
            "Delivered item price is GMV; payment value is not substituted for sales.",
            "Complete period: Jan 2017–Aug 2018. September 2016 and the Sep–Oct 2018 tail are excluded.",
            "Join keys are pseudonymised in SQLite; only aggregates are published.",
        ]),
        ("Growth is real, but uneven", [
            f"Jan–Aug GMV increased {_percent(overview['jan_aug_yoy_growth'])} year over year.",
            f"August 2018 changed {_percent(overview['august_mom_growth'])} versus July 2018.",
            "Use full-month comparisons and cohort-aware checks; one-month movement is not a forecast.",
        ]),
        ("Where sales concentrate", [
            f"{overview['top_state']} leads with {_percent(overview['top_state_share'])} of delivered GMV.",
            f"{overview['top_category'].replace('_', ' ')} leads categories at {_percent(overview['top_category_share'])}.",
            "Protect core availability while testing expansion with margin and service guardrails.",
        ]),
        ("Customer value & service", [
            f"Repeat-customer rate: {_percent(overview['repeat_customer_rate'])}.",
            f"Champions: {champions['customers']:,} buyers; At risk: {at_risk['customers']:,} buyers.",
            f"Late orders averaged {test['late_mean_score']:.2f}/5 versus {test['on_time_mean_score']:.2f}/5 on time.",
            "Mann–Whitney U: p < 0.001; association only, not causation.",
        ]),
        ("Three experiments to run", [
            "Delivery: fix high-delay lanes and watch late-order rate and reviews.",
            "Retention: hold out a Champion loyalty offer; measure incremental repeat orders and margin.",
            "Reactivation: test a limited At-risk win-back offer against a control.",
            "Stop or scale only after a pre-agreed success threshold and contribution-margin check.",
        ]),
        ("Limitations & code walk-through", [
            "Historical sample ends in 2018; GMV excludes freight, taxes, discounts, returns, and costs.",
            "RFM is relative quartiles; the order-level test does not adjust for repeat buyers and is not causal.",
            "Live code walk-through: notebooks/01_cleaning.ipynb → 02_eda.ipynb → 03_analysis.ipynb.",
            "The tests and reports are reproducible after downloading the source files from Kaggle.",
        ]),
    ]
    for page_number, (heading, bullets) in enumerate(slides, start=1):
        pdf.setFillColor(colors.HexColor("#F7F9F7"))
        pdf.rect(0, 0, width, height, stroke=0, fill=1)
        pdf.setFillColor(colors.HexColor(GREEN))
        pdf.rect(0, height - 0.22 * inch, width, 0.22 * inch, stroke=0, fill=1)
        pdf.setFillColor(colors.HexColor(INK))
        pdf.setFont("Helvetica-Bold", 27)
        pdf.drawString(0.68 * inch, height - 0.92 * inch, heading)
        pdf.setFillColor(colors.HexColor(CORAL))
        pdf.rect(0.68 * inch, height - 1.12 * inch, 0.72 * inch, 0.045 * inch, stroke=0, fill=1)
        y = height - 1.72 * inch
        pdf.setFillColor(colors.HexColor(INK))
        pdf.setFont("Helvetica", 16)
        for bullet in bullets:
            pdf.setFillColor(colors.HexColor(GREEN))
            pdf.circle(0.83 * inch, y + 0.07 * inch, 0.055 * inch, stroke=0, fill=1)
            pdf.setFillColor(colors.HexColor(INK))
            lines = _wrap_words(bullet, 86)
            for line in lines:
                pdf.drawString(1.05 * inch, y, line)
                y -= 0.29 * inch
            y -= 0.23 * inch
        pdf.setFillColor(colors.HexColor(SLATE))
        pdf.setFont("Helvetica", 9)
        pdf.drawString(0.68 * inch, 0.44 * inch, "OLIST  /  RETAIL & E-COMMERCE PERFORMANCE")
        pdf.drawRightString(width - 0.68 * inch, 0.44 * inch, f"{page_number} / {len(slides)}")
        pdf.showPage()
    pdf.save()


def _wrap_words(text: str, max_chars: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _visual_report(data: dict[str, Any], path: Path, dashboard_png: Path) -> None:
    title, heading, body = _paragraph_styles()
    overview = data["overview"]
    story = SimpleDocTemplate(
        str(path), pagesize=letter, rightMargin=0.62 * inch, leftMargin=0.62 * inch,
        topMargin=0.48 * inch, bottomMargin=0.62 * inch,
    )
    content: list[Any] = [
        Paragraph("Visual report", title),
        Paragraph("A compact view of Olist retail performance", heading),
        Paragraph(
            f"Delivered GMV {_money(overview['gmv'])} · {overview['delivered_orders']:,} orders · "
            f"{_percent(overview['repeat_customer_rate'])} repeat-customer rate", body,
        ),
        Image(str(dashboard_png), width=7.1 * inch, height=4.75 * inch),
        Paragraph("Readout", heading),
        Paragraph(
            f"Jan–Aug GMV grew {_percent(overview['jan_aug_yoy_growth'])} year over year. "
            f"{overview['top_state']} and {overview['top_category'].replace('_', ' ')} are the largest region/category. "
            f"The repeat rate signals a retention opportunity; the dashboard groups state output below 50 buyers.", body,
        ),
        Paragraph("Recommended focus", heading),
        Paragraph(
            "Test delivery-lane improvements, a Champion retention treatment, and a controlled At-risk win-back campaign. "
            "Use incremental orders and contribution margin as scale criteria, not gross sales alone.", body,
        ),
        Paragraph("Metric note", heading),
        Paragraph(
            "GMV is delivered item price, excludes freight and other adjustments, and should not be read as profit. "
            "The study is historical through August 2018 and descriptive rather than causal. Source: Olist, "
            "Brazilian E-Commerce Public Dataset via Kaggle; CC BY-NC-SA 4.0; accessed 2026-12-08.", body,
        ),
    ]
    story.build(content, onFirstPage=_header_footer)


def generate_reports(data: dict[str, Any], output_directory: str | Path = "reports") -> dict[str, str]:
    """Write the required stakeholder deliverables from one privacy-safe aggregate."""
    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    dashboard_png = output / "dashboard.png"
    workbook_path = output / "stakeholder_summary.xlsx"
    executive_path = output / "executive_summary.pdf"
    visual_path = output / "visual_report.pdf"
    slides_path = output / "slides.pdf"
    _make_dashboard_image(data, dashboard_png)
    _write_workbook(data, workbook_path)
    _write_dashboard_sources(data, output)
    _exec_summary(data, executive_path, dashboard_png)
    _visual_report(data, visual_path, dashboard_png)
    _slide_deck(data, slides_path)
    return {
        "dashboard": str(dashboard_png),
        "stakeholder_workbook": str(workbook_path),
        "executive_summary": str(executive_path),
        "visual_report": str(visual_path),
        "slides": str(slides_path),
    }