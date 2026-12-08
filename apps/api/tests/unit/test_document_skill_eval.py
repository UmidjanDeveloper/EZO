from ezo_api.evals.document_skill import Case, assess, run


def make_case(case_id: str, split: str) -> Case:
    return Case.model_validate(
        {
            "id": case_id,
            "split": split,
            "question": case_id,
            "excerpts": ["2-band. Muddat 15-yanvar.", "3-band. Muddat 7-fevral."],
            "source": 1,
            "required": ["2-band", "15-yanvar"],
        }
    )


EXACT = '{"status":"answered","source":1,"quote":"2-band. Muddat 15-yanvar."}'
FABRICATED = '{"status":"answered","source":1,"quote":"2-band. Muddat 16-yanvar."}'


def test_checks_literal_quote_and_source() -> None:
    case = make_case("dev", "development")
    assert assess(case, EXACT).failure is None
    assert assess(case, FABRICATED).failure == "quote_not_in_source"
    assert assess(case, EXACT.replace('"source":1', '"source":2')).failure == "wrong_source"
    assert assess(case, EXACT.replace("2-band. ", "")).failure == "missing_required_evidence"


async def test_rejects_development_gain_with_validation_regression() -> None:
    cases = [make_case("dev", "development"), make_case("held-out", "validation")]
    amendment = "Check exact quotations."

    async def complete(system: str, message: str) -> str:
        if message == "dev":
            return EXACT if amendment in system else FABRICATED
        if message == "held-out":
            return FABRICATED if amendment in system else EXACT
        assert "held-out" not in message
        return amendment

    report = await run(cases, complete)
    assert report["development_after"] == [{"case": "dev", "failure": None}]
    assert report["decision"] == "rejected"


def test_missing_evidence_requires_empty_answer() -> None:
    case = make_case("missing", "development").model_copy(update={"source": None, "required": []})
    assert assess(case, '{"status":"insufficient","source":null,"quote":null}').failure is None
    assert assess(case, EXACT).failure == "unsupported_answer"
