"""Tables back from text extracted out of a spreadsheet or slide deck.

iLovePDF reads an Excel file on its own servers (Excel → PDF → text). The text keeps
every value but loses the grid: cells come one per line. Converting that text to Word
as it is gives a long column of numbers. A model rebuilds the tables as Markdown, and
`faithful` checks the result: every number it contains must be in the extracted text
(nothing invented or recalculated) and nearly all of the text's numbers must be there
(nothing dropped). A rebuild that fails the check is not used.
"""

from __future__ import annotations

import re
from collections import Counter

TABLE_SOURCE_EXTENSIONS = (".xlsx", ".xls", ".ods", ".csv", ".pptx", ".ppt", ".odp")
MIN_KEPT = 0.97
"""Share of the extracted text's numbers the rebuild must keep."""

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

REBUILD_SYSTEM = (
    "You restore the layout of a document whose text was extracted from {kind}. The "
    "extraction lost the grid: table cells come one per line, row by row or column by "
    "column, with headers and titles mixed in.\n"
    "Rebuild the original as Markdown: a '# ' title if there is one, then each table as a "
    "Markdown table with its header row, then any other text as paragraphs.\n"
    "Rules: use ONLY values that appear in the text, each exactly as written (same digits, "
    "separators and spelling). Never add, compute, total, round, translate or drop a "
    "value. Keep every value once. If you cannot tell how values form rows, write them "
    "as a '-' bullet list in their original order instead of guessing. Do not number "
    "rows or list items yourself.\n"
    "Reply with the Markdown only, no comments and no code fences."
)


def is_table_source(filename: str | None) -> bool:
    return bool(filename) and str(filename).lower().endswith(TABLE_SOURCE_EXTENSIONS)


def numbers(text: str) -> Counter[str]:
    return Counter(_NUMBER.findall(text))


def faithful(source: str, rebuilt: str) -> bool:
    """No number that is not in the source; (almost) every source number kept."""
    found, wanted = numbers(rebuilt), numbers(source)
    if found - wanted:
        return False
    total = sum(wanted.values())
    if total == 0:
        return bool(rebuilt.strip())
    return sum((found & wanted).values()) / total >= MIN_KEPT


def clean(reply: str) -> str:
    """The model's Markdown without a stray code fence around it."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()
