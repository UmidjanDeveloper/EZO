"""A Word report on the hokimiyat's projects, with charts.

Every number comes from what Hamroh already holds: a connected platform's published
statistics (indicators and tables) or a plan project's per-person progress. Charts are
drawn by Hamroh's own chart renderer as images, so the file opens the same in any Word.
An optional analysis written by the model sits in its own, labelled section.
"""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from ezo_api.district.platform import fmt
from ezo_api.district.progress import ProjectStatus
from ezo_api.documents.render.png import render_png
from ezo_api.documents.render.primitives import ChartBox, SlidePlan

PALETTE = ["#1F4E79", "#2E86AB", "#F18F01", "#C73E1D", "#3B8B5A", "#6C4E9E", "#8C6D46", "#5C6B73"]
INK, MUTED, GRID = "#1F2937", "#6B7280", "#E5E7EB"
HEAD_FILL = "1F4E79"
MAX_CHART_ROWS = 12
MAX_TABLE_ROWS = 15
MAX_INDICATORS = 60
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SHARE_WORDS = re.compile(r"(yo'nalish|toifa|holat|sabab|bosqich|sinf|jins)", re.IGNORECASE)


@dataclass(slots=True)
class ProjectPart:
    """One project's numbers as Hamroh holds them."""

    name: str
    responsible_org: str = ""
    deadline: date | None = None
    read_at: datetime | None = None
    read_error: str | None = None
    snapshot: dict[str, Any] | None = None
    status: ProjectStatus | None = None
    unit: str = "ta"


@dataclass(slots=True)
class Chart:
    title: str
    kind: str
    categories: list[str]
    values: list[float]
    unit: str
    caption: str
    column: str = ""


@dataclass(slots=True)
class Report:
    title: str
    sender: str
    today: date
    parts: list[ProjectPart]
    analysis: str = ""
    charts: int = field(default=0)


# --- numbers ---------------------------------------------------------------------------------


def _value(value: float, unit: str) -> str:
    if unit == "foiz":
        return f"{fmt(value)}%"
    return f"{fmt(value)} {unit}".strip()


def _numeric_columns(table: dict[str, Any]) -> list[int]:
    rows = table.get("rows") or []
    columns = table.get("columns") or []
    found = []
    for index in range(1, len(columns)):
        cells = [row[index] for row in rows if index < len(row)]
        if cells and all(isinstance(c, int | float) and not isinstance(c, bool) for c in cells):
            found.append(index)
    return found


def table_chart(table: dict[str, Any]) -> Chart | None:
    """The chart a platform table asks for: a line over days, shares for a short list of
    kinds, otherwise bars in the platform's own order (it already ranks its rows)."""
    rows = [r for r in table.get("rows") or [] if r]
    numeric = _numeric_columns(table)
    if not rows or not numeric:
        return None
    columns = table.get("columns") or []
    column = numeric[0]
    header = str(columns[column]) if column < len(columns) else ""
    unit = "%" if "foiz" in header.lower() else ""
    labels = [str(r[0])[:40] for r in rows]
    values = [float(r[column]) for r in rows]
    if all(_DAY.match(label) for label in labels):
        kind = "line"
        pairs = sorted(zip(labels, values, strict=True))
        labels = [label[5:] for label, _ in pairs]  # "11-26"
        values = [v for _, v in pairs]
    elif (
        len(rows) <= 7
        and not unit
        and all(v >= 0 for v in values)
        and sum(values) > 0
        and _SHARE_WORDS.search(
            str(table.get("name") or "") + " " + str(columns[0] if columns else "")
        )
    ):
        kind = "doughnut"
    else:
        kind = "bar"
        labels, values = labels[:MAX_CHART_ROWS], values[:MAX_CHART_ROWS]
    if not any(values):
        return None
    top = max(range(len(values)), key=values.__getitem__)
    low = min(range(len(values)), key=values.__getitem__)
    caption = (
        f"Eng ko'p: {labels[top]} — {fmt(values[top])}{unit}; "
        f"eng kam: {labels[low]} — {fmt(values[low])}{unit}."
        if kind != "line"
        else f"Davr: {labels[0]} — {labels[-1]}; jami {fmt(sum(values))}, "
        f"eng yuqori kun {labels[top]} ({fmt(values[top])})."
    )
    return Chart(
        title=str(table.get("name") or header),
        kind=kind,
        categories=labels,
        values=values,
        unit=unit,
        caption=caption,
        column=header,
    )


def status_chart(status: ProjectStatus) -> Chart | None:
    people = [p for p in status.people if p.target][:MAX_CHART_ROWS]
    if not people:
        return None
    values = [float(p.percent or 0) for p in people]
    labels = [p.name[:40] for p in people]
    low = min(range(len(values)), key=values.__getitem__)
    return Chart(
        title="Bajarilish (rejaga nisbatan, foiz)",
        kind="bar",
        categories=labels,
        values=values,
        unit="%",
        caption=f"Eng orqada: {labels[low]} — {fmt(values[low])}%.",
    )


def chart_png(chart: Chart) -> bytes:
    width = 720.0
    height = 380.0 if chart.kind in ("line", "doughnut") else 60.0 + 30.0 * len(chart.categories)
    box = ChartBox(
        x=16,
        y=16,
        w=width - 32,
        h=height - 32,
        kind=chart.kind,
        categories=chart.categories,
        series=[(chart.column or chart.title, chart.values)],
        colors=PALETTE,
        ink=INK,
        muted=MUTED,
        grid=GRID,
        unit=chart.unit,
    )
    plan = SlidePlan(
        index=0, layout="chart", title=chart.title, width=width, height=height,
        background="#FFFFFF", items=[box],
    )  # fmt: skip
    return render_png(plan, width_px=1440)


# --- the document ----------------------------------------------------------------------------


def _shade(cell: Any, fill: str) -> None:
    props = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    props.append(shading)


def _table(doc: Any, header: list[str], rows: list[list[str]], numeric: set[int]) -> None:
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for index, text in enumerate(header):
        cell = table.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _shade(cell, HEAD_FILL)
    for values in rows:
        cells = table.add_row().cells
        for index, text in enumerate(values[: len(header)]):
            paragraph = cells[index].paragraphs[0]
            run = paragraph.add_run(text)
            run.font.size = Pt(9.5)
            if index in numeric:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    doc.add_paragraph()


def _cell(value: Any) -> str:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return "–" if isinstance(value, float) and math.isnan(value) else fmt(float(value))
    return str(value)


def _picture(doc: Any, chart: Chart) -> None:
    doc.add_picture(io.BytesIO(chart_png(chart)), width=Cm(16.5))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    note = doc.add_paragraph(chart.caption)
    note.runs[0].italic = True
    note.runs[0].font.size = Pt(9.5)


def _platform(doc: Any, report: Report, part: ProjectPart) -> None:
    snapshot = part.snapshot or {}
    indicators = snapshot.get("indicators") or []
    if indicators:
        doc.add_heading("Asosiy ko'rsatkichlar", level=2)
        _table(
            doc,
            ["Ko'rsatkich", "Qiymat"],
            [
                [i["name"], _value(float(i["value"]), i.get("unit") or "")]
                for i in indicators[:MAX_INDICATORS]
            ],
            {1},
        )
    for table in snapshot.get("tables") or []:
        rows = table.get("rows") or []
        if not rows:
            continue
        doc.add_heading(str(table.get("name") or "Jadval"), level=2)
        chart = table_chart(table)
        if chart is not None:
            _picture(doc, chart)
            report.charts += 1
        numeric = set(_numeric_columns(table))
        _table(
            doc,
            [str(c) for c in table.get("columns") or []] or [""],
            [[_cell(c) for c in row] for row in rows[:MAX_TABLE_ROWS]],
            numeric,
        )
        if len(rows) > MAX_TABLE_ROWS:
            doc.add_paragraph(
                f"Jadvalning birinchi {MAX_TABLE_ROWS} qatori ko'rsatildi ({len(rows)} tadan)."
            )


def _plan(doc: Any, report: Report, part: ProjectPart) -> None:
    status = part.status
    if status is None or not status.people:
        doc.add_paragraph("Bu loyiha bo'yicha reja va bajarilish raqamlari hali kiritilmagan.")
        return
    line = f"Bajarildi: {fmt(status.done)} / {fmt(status.target)} {part.unit}"
    if status.percent is not None:
        line += f" ({fmt(status.percent)}%)"
    if status.expected_share is not None:
        line += f"; muddatga ko'ra kutilgan: {fmt(round(status.expected_share * 100))}%"
    if status.days_left is not None:
        line += f"; muddatgacha {status.days_left} kun"
    doc.add_paragraph(line + ".")
    chart = status_chart(status)
    if chart is not None:
        _picture(doc, chart)
        report.charts += 1
    _table(
        doc,
        ["Mas'ul", "Hudud", "Reja", "Bajarildi", "Foiz", "Holat"],
        [
            [
                p.name, p.area, fmt(p.target), fmt(p.done),
                f"{fmt(p.percent)}%" if p.percent is not None else "–",
                "Orqada" if p.behind else "",
            ]
            for p in status.people
        ],
        {2, 3, 4},
    )  # fmt: skip


def render(report: Report) -> bytes:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(1.8)

    if report.sender:
        head = doc.add_paragraph(report.sender.upper())
        head.alignment = WD_ALIGN_PARAGRAPH.CENTER
        head.runs[0].bold = True
    title = doc.add_heading(report.title, level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    when = doc.add_paragraph(f"{report.today:%d.%m.%Y} holatiga")
    when.alignment = WD_ALIGN_PARAGRAPH.CENTER

    if report.analysis.strip():
        doc.add_heading("Qisqacha tahlil", level=1)
        for block in report.analysis.strip().split("\n"):
            text = block.strip().lstrip("-•* ").strip()
            if text:
                style = "List Bullet" if block.strip()[:1] in "-•*" else None
                doc.add_paragraph(text.replace("**", ""), style=style)
        hint = doc.add_paragraph(
            "Tahlilni Hamroh quyidagi raqamlar asosida yozdi; "
            "qarorlar uchun raqamlarning o'zini tekshiring."
        )
        hint.runs[0].italic = True
        hint.runs[0].font.size = Pt(9.5)

    for part in report.parts:
        doc.add_heading(part.name, level=1)
        facts = []
        if part.responsible_org:
            facts.append(f"Mas'ul tashkilot: {part.responsible_org}")
        if part.deadline:
            facts.append(f"Muddat: {part.deadline:%d.%m.%Y}")
        if part.read_at:
            facts.append(f"Ma'lumot olingan vaqt: {part.read_at:%d.%m.%Y %H:%M}")
        if facts:
            doc.add_paragraph("; ".join(facts) + ".")
        if part.read_error:
            warn = doc.add_paragraph(
                f"Diqqat: oxirgi yangilash muvaffaqiyatsiz ({part.read_error}). "
                "Raqamlar eskirgan bo'lishi mumkin."
            )
            warn.runs[0].font.color.rgb = RGBColor(0xC7, 0x3E, 0x1D)
        if part.snapshot is not None:
            _platform(doc, report, part)
        else:
            _plan(doc, report, part)

    foot = doc.add_paragraph(
        "Raqamlar loyiha platformalaridan va Hamrohdagi yozuvlardan avtomatik olindi; "
        "Hamroh ularni o'zgartirmaydi."
    )
    foot.runs[0].italic = True
    foot.runs[0].font.size = Pt(9)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def facts_for_analysis(parts: list[ProjectPart]) -> str:
    """The same numbers as plain text, for the model's short analysis (no personal data)."""
    lines: list[str] = []
    for part in parts:
        lines.append(f"## {part.name}")
        snapshot = part.snapshot or {}
        for item in (snapshot.get("indicators") or [])[:MAX_INDICATORS]:
            lines.append(
                f"- {item['name']}: {_value(float(item['value']), item.get('unit') or '')}"
            )
        for table in snapshot.get("tables") or []:
            chart = table_chart(table)
            if chart is not None:
                lines.append(f"- {chart.title}: {chart.caption}")
        if part.status is not None and part.status.people:
            s = part.status
            lines.append(
                f"- Reja: {fmt(s.done)} / {fmt(s.target)} {part.unit}"
                + (f" ({fmt(s.percent)}%)" if s.percent is not None else "")
                + f"; orqada qolganlar: {len(s.behind)}"
            )
    return "\n".join(lines)
