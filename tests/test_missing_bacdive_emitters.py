"""Exercise #307 emitter attribution without retaining source pairs or scientific fields."""

import hashlib
import importlib
from collections import Counter
from pathlib import Path

import pytest


def test_emitters_use_all_four_fields_and_keep_duplicate_rows(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    module = importlib.import_module("trace_missing_bacdive_emitters_20261209")
    header = b"subject\tpredicate\tobject\tprimary_knowledge_source\tpublications\n"
    rows = [
        b"ID-A\tp\tID-B\ts\turl", b"ID-A\tp\tID-B\ts\turl", b"ID-A\tp\tID-B\ts\tother-url",
        b"ID-A\tp\tID-B\twrong-source\turl", b"ID-A\tp\tother-object\ts\turl",
        b"ID-C\tp\tID-B\ts\turl",
    ]
    member = tmp_path / "edges.tsv"
    contents = header + b"\n".join(rows) + b"\n"
    member.write_bytes(contents)
    descriptor = {"bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}
    key = (b"ID-A", b"p", b"ID-B", b"s")
    hits = module.scan_member(member, descriptor, {b"ID-A"}, {key})
    assert hits == Counter({(key, b"url"): 2, (key, b"other-url"): 1})
    targets = Counter({(key, b"url"): 2})
    summary = module.summarize(targets, {"one/edges.tsv": hits, "two/edges.tsv": Counter()})
    assert summary["release_occurrences_by_source_multiplicity"] == {"single_file": 2}
    assert summary["release_occurrences_with_equal_key_multiplicity"] == 0
    assert summary["by_transform_file"]["one/edges.tsv"]["source_rows_with_exact_publications"] == 2
    assert module.summarize(targets, {"one": hits, "two": hits})["release_occurrences_by_source_multiplicity"] == {
        "multiple_files": 2,
    }
    assert module.summarize(targets, {})["release_occurrences_by_source_multiplicity"] == {"no_matching_file": 2}
    with pytest.raises(ValueError, match="content changed"):
        module.scan_member(member, {**descriptor, "sha256": "0" * 64}, {b"ID-A"}, {key})
