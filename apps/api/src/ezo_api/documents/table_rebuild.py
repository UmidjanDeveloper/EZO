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
PART_CHARS = 9_000
"""A long sheet is rebuilt in parts of about this size: asked for all of it at once, a
model shortens its answer and drops rows (a 38,000-character sheet came back with a tenth
of its numbers)."""
MAX_CHARS = 100_000
"""Longer extracted text is converted as it is."""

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
    "Write out EVERY row in full, however long the text is: never shorten, summarise or "
    "write '...'.\n"
    "Reply with the Markdown only, no comments and no code fences."
)
PART_NOTE = (
    "\nThis is part {n} of {total} of the file's text. Rebuild only this part. If it "
    "continues a table from an earlier part, start the table again with the same column "
    "names (the start of the file is given for them)."
)


def is_table_source(filename: str | None) -> bool:
    return bool(filename) and str(filename).lower().endswith(TABLE_SOURCE_EXTENSIONS)


def numbers(text: str) -> Counter[str]:
    return Counter(_NUMBER.findall(text))


def split_parts(text: str, size: int = PART_CHARS) -> list[str]:
    """`text` cut at line ends into parts of about `size` characters (numbers stay whole)."""
    parts: list[str] = []
    current: list[str] = []
    length = 0
    for line in text.splitlines(keepends=True):
        if current and length + len(line) > size:
            parts.append("".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line)
    if current:
        parts.append("".join(current))
    return parts


def faithful(source: str, rebuilt: str, context: str = "") -> bool:
    """No number that is not in the source; (almost) every source number kept.

    `context` is text the model was shown only for column names (the start of the file):
    its numbers may appear in a header without counting as invented."""
    found, wanted = numbers(rebuilt), numbers(source)
    if found - (wanted | numbers(context)):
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
