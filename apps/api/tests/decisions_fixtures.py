"""A synthetic LEX.UZ "new in legislation" feed for the decisions tests.

Honest labelling: the structure (title, /uz/docs/-ID link, description with the issuer,
number and dates) follows the public feed at https://lex.uz/uz/rss as read on 2026-12-04;
the items and the act text below are written for the tests, not copied from LEX.UZ.
"""

from __future__ import annotations

import httpx


def item(doc_id: str, title: str, description: str) -> str:
    return (
        f'<item><title>{title}</title><guid isPermaLink="false">/uz/docs/-{doc_id}</guid>'
        f"<link>/uz/docs/-{doc_id}</link><description><![CDATA[{description}]]></description>"
        "<pubDate>Thu, 03 Dec 2026 16:08:31 GMT</pubDate></item>"
    )


PRESIDENT = item(
    "9000001",
    "Mahallalarda aholi bandligini taʼminlash chora-tadbirlari toʻgʻrisida",
    "Oʻzbekiston Respublikasi Prezidentining qarori №PQ-500. Qabul qilingan sana 03.12.2026. "
    "Kuchga kirish sanasi 04.12.2026",
)
CABINET = item(
    "9000002",
    "Ichimlik suvi taʼminotini yaxshilash toʻgʻrisida",
    "Oʻzbekiston Respublikasi Vazirlar Mahkamasining qarori №700. Qabul qilingan sana "
    "02.12.2026. Kuchga kirish sanasi 02.12.2026",
)
OTHER_COUNCIL = item(
    "9000003",
    "Sport maydonchasini taʼmirlash toʻgʻrisida",
    "Xalq deputatlari Jondor tumani Kengashining qarori №VII-34-97-2-35-K/26. Qabul qilingan "
    "sana 01.12.2026. Kuchga kirish sanasi 01.12.2026",
)
LATER = item(
    "9000004",
    "Xatirchi tumanida yangi ish oʻrinlari yaratish toʻgʻrisida",
    "Oʻzbekiston Respublikasi Vazirlar Mahkamasining qarori №701. Qabul qilingan sana "
    "04.12.2026. Kuchga kirish sanasi 04.12.2026",
)


def feed(*items: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>'
        "<title>Qonunchilikdagi yangiliklar lex.uz</title>" + "".join(items) + "</channel></rss>"
    )


def rss(body: str) -> httpx.Response:
    return httpx.Response(
        200, content=body.encode("utf-8"), headers={"content-type": "application/rss+xml"}
    )


ACT_PAGE = """<!doctype html><html lang="uz"><head><meta charset="utf-8">
<title>PQ-500-son 03.12.2026. Mahallalarda aholi bandligini taʼminlash chora-tadbirlari
toʻgʻrisida</title></head><body><main><article>
<h1>Mahallalarda aholi bandligini taʼminlash chora-tadbirlari toʻgʻrisida</h1>
<p>1. Viloyatlar, tumanlar va shaharlar hokimlari 2027-yil 1-martgacha har bir mahallada
bandlik xaritasini tuzsin (illustrative text written for the tests).</p>
<p>2. Kambagʻallikni qisqartirish va bandlik vazirligi har chorakda natijalarni
Vazirlar Mahkamasiga kiritsin (illustrative text).</p>
</article></main></body></html>"""


SCAN_PAGE = """<!doctype html><html lang="uz"><head><meta charset="utf-8">
<title>Ichimlik suvi taʼminotini yaxshilash toʻgʻrisida</title></head><body><main>
<div id="pdfBody"></div><script>PDFObject.embed("/pdffile/9000002", "#pdfBody");</script>
</main></body></html>"""


def scanned_pdf(pages: int) -> bytes:
    """A PDF with no text layer (blank pages), like a scan."""
    import io

    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
