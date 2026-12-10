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


def test_observed_reads_retain_hash_multiplicity_and_distinct_events():
    from verified_native_structured_observer_20261210 import verify_reads

    inputs = {"old-version.json": "a", "new-version.json": "a", "row.tsv": "b"}
    events = [{"item_id": str(i), "exit_code": 0, "output_bytes": 10, "output_sha256": value}
              for i, value in enumerate(inputs.values())]
    startup = {"order": {"input_read_records": events}}
    verify_reads(startup, inputs)
    for field, replacement in (("item_id", "0"), ("output_sha256", "b"), ("exit_code", 1)):
        changed = events.copy()
        changed[1] = dict(events[1], **{field: replacement})
        with pytest.raises(ValueError):
            verify_reads({"order": {"input_read_records": changed}}, inputs)


@pytest.mark.parametrize("change", ["observer", "turn", "pin", "ordinal", "scope"])
def test_structured_observer_is_bound_through_both_predecessors(change):
    from copy import deepcopy

    from verified_native_structured_observer_20261210 import verify_observers

    cfg = {"prep": "input.json", "start": "started.json", "reviewer": "native-observer"}
    refs = {"input.json": {"sha256": "a" * 64}, "started.json": {"sha256": "b" * 64}}
    prep = {"accepted": True, "reviewer": cfg["reviewer"]}
    start = dict(prep, case=9, status="ACTUAL_STARTUP_ACCEPTANCE_AND_INPUT_READ_VERIFIED_TERMINAL_PENDING",
                 static_review={"path": "/evidence/input.json", "sha256": "a" * 64},
                 session={"id": "s"}, context={"turn_id": "t"})
    final = dict(prep, actual_identity={"uuid": "s", "turn_id": "t"},
                 prior_reviews={"input_caller": "input.json " + "a" * 64, "startup": "started.json " + "b" * 64})
    verify_observers(cfg, refs, prep, start, final, 9)
    start, final = deepcopy(start), deepcopy(final)
    if change == "observer":
        start["reviewer"] = "another"
    elif change == "turn":
        final["actual_identity"]["turn_id"] = "elsewhere"
    elif change == "pin":
        final["prior_reviews"]["startup"] = "started.json " + "a" * 64
    elif change == "ordinal":
        start["case"] = 10
    else:
        final["accepted"] = False
    with pytest.raises(ValueError):
        verify_observers(cfg, refs, prep, start, final, 9)


def test_member_typo_is_scoped_to_its_exact_enrolled_value():
    from verified_native_structured_observer_20261210 import verify_member_cell

    expected = review.core.MEMBER_SHA
    typo = expected[4:]
    receipt = {"edge_member_sha256": typo}
    discrepancy = {"field": "/release/edge_member_sha256", "authored": typo, "verified": expected}
    verify_member_cell(receipt, discrepancy)
    verify_member_cell({"edge_member_sha256": expected}, None)
    with pytest.raises(ValueError):
        verify_member_cell(receipt, None)
    with pytest.raises(ValueError):
        verify_member_cell({"edge_member_sha256": typo[:-1]}, discrepancy)
    with pytest.raises(ValueError):
        verify_member_cell(receipt, dict(discrepancy, verified=typo))


@pytest.mark.parametrize("change", ["read_before_hash", "false_line", "save_after_reopen", "another_first"])
def test_native_input_order_requires_completed_acceptance(change):
    from verified_native_structured_observer_20261210 import check_access_order

    ids = ["save", "reopen", "hash", "read", "read2"]
    indexed = {(name, phase): (i * 3 + offset, {"command": name, "exit_code": 0})
               for i, name in enumerate(ids) for offset, phase in ((1, "item.started"), (2, "item.completed"))}
    observed = {name: {"event_line": indexed[name, "item.completed"][0]} for name in ids[-2:]}
    acceptance = {"save_item": "save", "reopen_item": "reopen", "hash_item": "hash", "first_scientific_item": "read"}
    check_access_order(indexed, observed, acceptance, observed.keys())
    if change == "read_before_hash":
        indexed["read", "item.started"] = (6, indexed["read", "item.started"][1])
    elif change == "false_line":
        observed["read"]["event_line"] += 1
    elif change == "save_after_reopen":
        acceptance.update(save_item="reopen", reopen_item="save")
    else:
        acceptance["first_scientific_item"] = "read2"
    with pytest.raises(ValueError):
        check_access_order(indexed, observed, acceptance, observed.keys())
