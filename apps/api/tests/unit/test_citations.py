from ezo_api.knowledge.retrieval.citations import format_sources_for_prompt, verify_citations
from ezo_api.knowledge.retrieval.sources import SourceRef, number_sources


def _sources() -> list[SourceRef]:
    return number_sources(
        [
            SourceRef(
                kind="file",
                title="Hisobot",
                excerpt="Sotuv 20% oshdi.",
                source_name="My files · h.pdf",
                page_start=3,
                page_end=3,
                revision_number=2,
                chunk_index=4,
            ),
            SourceRef(
                kind="web",
                title="Stat",
                excerpt="Inflyatsiya 9%.",
                source_name="official",
                url="https://stat.uz/x",
                date="2026-10-01",
                reliability=0.95,
                primary=True,
            ),
        ]
    )


def test_valid_citations_are_kept_and_collected() -> None:
    check = verify_citations("Sotuv oshdi [1]. Inflyatsiya 9% [2][1].", _sources())
    assert check.text == "Sotuv oshdi [1]. Inflyatsiya 9% [2][1]."
    assert [s.n for s in check.cited] == [1, 2]
    assert check.invalid_numbers == []


def test_invented_citations_are_removed() -> None:
    check = verify_citations("Fakt [3]. Boshqa [1, 7].", _sources())
    assert check.text == "Fakt. Boshqa [1]."
    assert check.invalid_numbers == [3, 7]
    assert [s.n for s in check.cited] == [1]


def test_without_sources_every_marker_is_invalid() -> None:
    check = verify_citations("Manba [1] bor deb aytdi.", [])
    assert "[1]" not in check.text
    assert check.invalid_numbers == [1]


def test_prompt_block_has_provenance_and_data_tags() -> None:
    block = format_sources_for_prompt(_sources())
    assert "[1] Hisobot" in block and "p. 3" in block and "revision 2" in block
    assert "https://stat.uz/x" in block and "(primary)" in block
    assert '<source n="2">' in block


def test_metadata_is_serialisable() -> None:
    meta = _sources()[0].to_metadata()
    assert meta["location"] == "p. 3, revision 2, chunk 5"
    assert meta["n"] == 1


def test_code_is_never_treated_as_a_citation() -> None:
    answer = (
        "Ro'yxat [1]:\n\n```python\nitems = [1, 2, 3]\nprint(items[0])\n```\n\n"
        "Qisqasi `items[0]` birinchi element [5]."
    )
    check = verify_citations(answer, _sources())
    assert "items = [1, 2, 3]" in check.text
    assert "print(items[0])" in check.text
    assert "`items[0]`" in check.text
    assert check.text.startswith("Ro'yxat [1]:")
    assert check.text.endswith("birinchi element.")
    assert check.invalid_numbers == [5]


def test_code_without_sources_is_left_intact() -> None:
    answer = "Mana: `x[2] = y[3]` va\n~~~\nz = [7]\n~~~"
    check = verify_citations(answer, [])
    assert check.text == answer
    assert check.invalid_numbers == []


def test_unfinished_fence_keeps_its_code() -> None:
    check = verify_citations("Kod:\n```\na = [9]", [])
    assert check.text == "Kod:\n```\na = [9]"
