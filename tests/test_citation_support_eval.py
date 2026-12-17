from audit_copilot.evaluate import citation_support_evaluation


def test_human_claim_support_is_separate_from_verbatim_citation_existence():
    result = citation_support_evaluation()
    assert result["pairs"] == 30
    assert result["citation_existence_precision"] == 28 / 30
    support = result["human_labelled_claim_support"]
    assert support["precision"] == 15 / 28
    assert support["recall"] == 1.0
    assert support["f1"] == 2 * (15 / 28) / (1 + 15 / 28)
    assert "not entailment" in result["interpretation"]
