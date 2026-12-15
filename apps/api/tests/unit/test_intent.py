import pytest

from ezo_api.core.intent import Intent, classify_intent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Xatirchi bo‘yicha oxirgi qabul qilingan qarorlar", Intent.DECISIONS),
        ("Охирги қарорларни айт", Intent.DECISIONS),
        ("Xatirchi uchun 60-sonli qarorni ko‘rsat", Intent.LEGAL_RESEARCH),
        ("4-modda nima deydi?", Intent.LEGAL_RESEARCH),
        ("PQ-60 haqida ayt", Intent.LEGAL_RESEARCH),
        # Examples from the Hamroh specification.
        ("Ezo, 15 slide presentation tayyorla.", Intent.PRESENTATION),
        ("Ezo, GitHub projectimdagi bugni top.", Intent.DEVELOPER),
        ("Ezo, oxirgi prezident qarorini tushuntirib ber.", Intent.LEGAL_RESEARCH),
        # More languages and agents.
        ("Сделай презентацию на 10 слайдов", Intent.PRESENTATION),
        ("Объясни новый указ президента", Intent.LEGAL_RESEARCH),
        ("Bu PDF hujjatni qisqacha mazmunini yoz", Intent.DOCUMENT),
        ("Biznes g'oyamni SWOT tahlil qil", Intent.BUSINESS),
        ("Kompaniyam uchun logotip yaratib ber", Intent.VISUAL),
        ("Ezo, shu PDF asosida taqdimot tayyorla.", Intent.PRESENTATION),
        ("Shu biznes rejamdan investor pitch deck qil", Intent.PRESENTATION),
        ("Shu faylni ingliz tiliga tarjima qil", Intent.DOCUMENT),
        ("Oylik hisobot tayyorla excel jadval bilan", Intent.DOCUMENT),
        ("Bu ikki hujjatni solishtir", Intent.DOCUMENT),
        # What LEX.UZ published lately is the new-acts feed; one act is legal research.
        ("lex.uz dagi eng oxirgi yangiliklar", Intent.DECISIONS),
        ("LEX.UZ da nima yangi?", Intent.DECISIONS),
        ("oxirgi qabul qilingan hujjatlar", Intent.DECISIONS),
        ("что нового на lex.uz", Intent.DECISIONS),
        ("последние новости lex.uz", Intent.DECISIONS),
        ("latest on lex.uz", Intent.DECISIONS),
        ("lex.uz dagi Mehnat kodeksining oxirgi tahriri", Intent.LEGAL_RESEARCH),
        ("Mehnat kodeksi 77-modda lex.uz", Intent.LEGAL_RESEARCH),
        ("bugungi yangiliklar", Intent.RESEARCH),
        ("Salom, qalaysan?", Intent.GENERAL),
        ("What should I cook tonight?", Intent.GENERAL),
    ],
)
def test_classify_intent(text: str, expected: Intent) -> None:
    assert classify_intent(text).intent == expected


def test_word_boundaries_prevent_false_matches() -> None:
    # "kodeks" is legal, not code; "kod" must not fire inside it.
    result = classify_intent("Mehnat kodeksi bo'yicha savol")
    assert result.intent == Intent.LEGAL_RESEARCH
    assert "developer" not in result.scores


def test_result_records_signals_and_confidence() -> None:
    result = classify_intent("Ezo, GitHub projectimdagi bugni top.")
    assert result.signals
    assert 0 < result.confidence <= 1
    assert result.scores["developer"] > 0
