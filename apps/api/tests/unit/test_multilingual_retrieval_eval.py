# ruff: noqa: E501 - labelled passages are kept one per line
"""Uzbek / Russian / English keyword-retrieval quality on a small labelled set (recall@k).

What this measures: the keyword side of hybrid retrieval (the same stems and coverage the
BM25/Postgres search ranks with) for questions asked in the language of the passage, with
the inflections people really type ("maktablarida", "школах", "schools"). Cross-language
questions (Uzbek question, Russian passage) are measured too: keyword search is not
expected to find those; the vector side (embeddings) is what covers them, so the number is
reported, not required.

Run `pytest -s tests/unit/test_multilingual_retrieval_eval.py` to print the table.
"""

from __future__ import annotations

from ezo_api.knowledge.retrieval.keyword import coverage
from ezo_api.memory.scoring import stems

CORPUS = {
    "schools-uz": "Xatirchi tumanida umumta'lim maktablari soni va o'quvchilar haqida hisobot.",
    "schools-ru": "Отчёт о количестве общеобразовательных школ и учащихся в Хатырчинском районе.",
    "schools-en": "Report on the number of general education schools and pupils in Khatyrchi district.",
    "water-uz": "Ichimlik suvi ta'minoti: quvurlar ta'mirlanishi va mahallalarga suv yetkazish rejasi.",
    "water-ru": "Обеспечение питьевой водой: ремонт трубопроводов и план подачи воды в махалли.",
    "water-en": "Drinking water supply: pipeline repairs and the plan for delivering water to mahallas.",
    "jobs-uz": "Bandlik markazi ishsiz yoshlarni kasbga o'qitish va ish o'rinlari yaratish dasturi.",
    "jobs-ru": "Программа центра занятости по профобучению безработной молодёжи и созданию рабочих мест.",
    "jobs-en": "Employment centre programme to train unemployed youth and create new jobs.",
    "law-uz": "Mahalliy davlat hokimiyati to'g'risidagi qonunning 6-moddasi hokim vakolatlari.",
    "law-ru": "Статья 6 закона о местной государственной власти: полномочия хокима.",
    "law-en": "Article 6 of the law on local state authority: the powers of the hokim.",
}
QUERIES = [
    ("uz", "Tuman maktablarida nechta o'quvchi bor?", "schools-uz"),
    ("ru", "Сколько учащихся в школах района?", "schools-ru"),
    ("en", "How many pupils are in the district's schools?", "schools-en"),
    ("uz", "Mahallalarga ichimlik suvi qachon yetkaziladi?", "water-uz"),
    ("ru", "Когда в махалли подадут питьевую воду?", "water-ru"),
    ("en", "When will drinking water reach the mahallas?", "water-en"),
    ("uz", "Ishsiz yoshlar uchun kasb o'qitish dasturi", "jobs-uz"),
    ("ru", "Профобучение для безработной молодёжи", "jobs-ru"),
    ("en", "Training programme for unemployed youth", "jobs-en"),
    ("uz", "Hokimning vakolatlari qaysi moddada?", "law-uz"),
    ("ru", "В какой статье полномочия хокима?", "law-ru"),
    ("en", "Which article sets out the powers of the hokim?", "law-en"),
]
CROSS = [
    ("uz→ru", "Tuman maktablarida nechta o'quvchi bor?", "schools-ru"),
    ("en→uz", "Training programme for unemployed youth", "jobs-uz"),
]


def ranked(query: str) -> list[str]:
    query_stems = stems(query)
    scores = {doc: coverage(query_stems, text) for doc, text in CORPUS.items()}
    return [doc for doc, score in sorted(scores.items(), key=lambda kv: -kv[1]) if score > 0]


def recall_at(k: int, cases: list[tuple[str, str, str]]) -> dict[str, float]:
    by_language: dict[str, list[bool]] = {}
    for language, query, expected in cases:
        by_language.setdefault(language, []).append(expected in ranked(query)[:k])
    return {lang: sum(hits) / len(hits) for lang, hits in by_language.items()}


def test_same_language_recall() -> None:
    at1, at3 = recall_at(1, QUERIES), recall_at(3, QUERIES)
    print("\nkeyword recall@1", at1, "recall@3", at3)
    print("cross-language recall@3 (keyword only)", recall_at(3, CROSS))
    for language in ("uz", "ru", "en"):
        assert at3[language] >= 0.75, (language, at3)
        assert at1[language] >= 0.5, (language, at1)
