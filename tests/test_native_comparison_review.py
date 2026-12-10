"""Guard native final-file attribution and the separation of target and comparator."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_comparison_review_20261210 as review  # noqa: E402


def test_file_hash_must_belong_to_exact_name():
    refs = {"READBACK.json": {"sha256": "a" * 64}, "ACCEPTANCE-READBACK.json": {"sha256": "b" * 64}}
    text = "\n".join(f"- {n} {r['sha256']}" for n, r in refs.items())
    review.independent_files(text, refs, refs)
    for changed in (text.replace("READBACK.json ", "MEASURED-READBACK.json "),
                    text.replace("a" * 64, "b" * 64), text + "\n" + text):
        with pytest.raises(ValueError):
            review.independent_files(changed, refs, refs)


def test_two_rows_must_have_opposite_objects_even_with_new_input_hashes():
    data = {"EDGE-HEADER.tsv": b"subject\tpredicate\tobject\n", "NODE-HEADER.tsv": b"id\n",
            "RELEASE-ROW.tsv": b"s\tbiolink:has_phenotype\tMETPO:1000699\n",
            "RELEASE-SUBJECT.tsv": b"s\n", "RELEASE-OBJECT.tsv": b"METPO:1000699\n",
            "COMPARATOR-ONLY-ROW.tsv": b"s\tbiolink:has_phenotype\tMETPO:1000699\n",
            "COMPARATOR-ONLY-OBJECT.tsv": b"METPO:1000699\n"}
    for key in ("EDGE-HEADER.tsv", "RELEASE-ROW.tsv", "COMPARATOR-ONLY-ROW.tsv"):
        tail = [f"col{i}" if key == "EDGE-HEADER.tsv" else "" for i in range(27)]
        data[key] = data[key].rstrip(b"\n") + b"\t" + "\t".join(tail).encode() + b"\n"
    for key in ("NODE-HEADER.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv", "COMPARATOR-ONLY-OBJECT.tsv"):
        tail = [f"col{i}" if key == "NODE-HEADER.tsv" else "" for i in range(12)]
        data[key] = data[key].rstrip(b"\n") + b"\t" + "\t".join(tail).encode() + b"\n"
    inputs = {k: review.core.sha(v) for k, v in data.items()}
    record = {"original_release_row_sha256": inputs["RELEASE-ROW.tsv"]}
    with pytest.raises(ValueError, match="Different signed target or comparator"):
        review.check_pair(data, inputs, {}, record, record, 10)
