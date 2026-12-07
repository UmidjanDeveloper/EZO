"""The number check and the parts a long sheet is rebuilt in (no model)."""

from __future__ import annotations

from ezo_api.documents.table_rebuild import faithful, split_parts


def test_parts_cut_at_line_ends_and_keep_everything() -> None:
    text = "".join(f"Tuman {n}\n{100_000 + n}\n" for n in range(2_000))
    parts = split_parts(text, 9_000)
    assert len(parts) > 3
    assert "".join(parts) == text
    assert all(part.endswith("\n") for part in parts)
    assert max(len(part) for part in parts) <= 9_000


def test_a_header_number_from_the_context_is_not_invented() -> None:
    part = "Vobkent\n98300\n"
    table = "| Tuman | 2024 |\n|---|---|\n| Vobkent | 98300 |"
    assert not faithful(part, table)
    assert faithful(part, table, context="Tuman\n2024\nG'ijduvon\n120500\n")
    assert not faithful(part, table.replace("98300", "98301"), context="2024")
