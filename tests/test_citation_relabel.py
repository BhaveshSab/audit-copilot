import csv
import json

from tools.citation_support_relabel import PAIRS, agreement_report, prepare_sample


def test_relabel_template_is_blind_and_agreement_script_scores_submitted_csv(tmp_path):
    output = tmp_path / "blind-sample.csv"
    ids = prepare_sample(output, sample_size=30, seed=11)
    assert len(ids) == 30
    with output.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert all(not row["second_labeller_supported"] for row in rows)
    assert "single_labeller_supported" not in rows[0]

    # Test agreement arithmetic with a generated test label file; this is not a
    # second person's relabelling and is not used as evaluation evidence.
    source = {row["id"]: row["single_labeller_supported"] for row in json.loads(PAIRS.read_text())}
    for row in rows:
        row["second_labeller_supported"] = "supported" if source[row["id"]] else "unsupported"
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    result = agreement_report(output)
    assert result["n"] == 30
    assert result["raw_agreement"] == 1.0
    assert result["cohen_kappa"] == 1.0
