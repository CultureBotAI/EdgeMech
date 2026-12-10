"""Finite checks for independently closed native table formats, December 2026."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_table_20261210 as table  # noqa: E402


@pytest.mark.parametrize("mutation", [None, "abbreviated", "missing_caller", "wrong_final_index", "other_handle",
                                      "reversed", "ambiguous", "wrong_date", "swapped_index", "swapped_correction",
                                      "prefix", "suffix", "embedded_filename", "duplicate_digest"])
def test_separate_outer_clock_correction_binds_both_originals(mutation):
    authority = {"caller": 3, "exit_tool": "abcd", "caller_record": "caller.md", "independent_final": "final.md",
                 "outer_window_correction": {"document": "update.md", "index": "index.md",
                                             "window": ["2026-12-10T06:04:46Z", "2026-12-10T06:05:58Z"]}}
    hashes = {name: {"sha256": str(i) * 64} for i, name in enumerate(("caller.md", "index.md", "final.md", "update.md"), 1)}
    index = "\n".join(f"- {name} — SHA256{hashes[name]['sha256']}." for name in ("final.md", "caller.md"))
    lower, upper = authority["outer_window_correction"]["window"]
    update = (f"caller3/toolabcd. The actual exit0 was observed between Root's measured clocks{lower} and{upper}. "
              + " and ".join(f"{name} (SHA256{hashes[name]['sha256']})" for name in ("index.md", "caller.md")))
    if mutation == "abbreviated":
        update = update.replace("and" + upper, "and" + upper.split("T")[1])
    elif mutation == "missing_caller":
        update = update.replace(hashes["caller.md"]["sha256"], "x" * 64)
    elif mutation == "wrong_final_index":
        index = index.replace("final.md", "missing")
    elif mutation == "other_handle":
        update = update.replace("caller3/toolabcd", "caller4/toolabcd")
    elif mutation == "reversed":
        authority["outer_window_correction"]["window"].reverse()
    elif mutation == "ambiguous":
        update += " " + update
    elif mutation == "wrong_date":
        update = update.replace("and2026-12-10", "and2026-12-11")
    elif mutation == "swapped_index":
        index = index.replace("final.md", "placeholder").replace("caller.md", "final.md").replace("placeholder", "caller.md")
    elif mutation == "swapped_correction":
        update = update.replace("index.md", "placeholder").replace("caller.md", "index.md").replace("placeholder", "caller.md")
    elif mutation == "prefix":
        update = update.replace("caller3/", "other-caller3/")
    elif mutation == "suffix":
        update = update.replace("toolabcd", "toolabcde")
    elif mutation == "embedded_filename":
        update = update.replace("index.md", "other-index.md")
    elif mutation == "duplicate_digest":
        update += f" caller.md (SHA256{hashes['caller.md']['sha256']})"
    data = {"index.md": index.encode(), "update.md": update.encode()}
    if mutation not in (None, "abbreviated"):
        with pytest.raises(ValueError):
            table.corrected_outer_window(authority, data, hashes)
    else:
        assert table.corrected_outer_window(authority, data, hashes)["window_utc"] == [lower, upper]


@pytest.mark.parametrize("mutation", [None, "count", "bool_position", "missing", "swapped", "row"])
def test_registered_endpoint_column_counts_preserve_empty_and_multivalued_cells(mutation):
    original = {"object": "B", "subject": "A"}
    data = {"NODE-HEADER.tsv": b"id\tname\txref\n"}
    reading = {"column_schema": "NODE-HEADER.tsv:1, columns 1–3"}
    for role, ident in original.items():
        name = f"released-{role}.tsv"
        data[name] = f"{ident}\t\ta|b\n".encode()
        reading[role] = {"bytes": len(data[name]), "sha256": table.core.sha(data[name]), "exact_row": name + ":1",
                         "populated_columns": [1, 3], "empty_columns": [2]}
    item = reading["object"]
    item["pipe_separated_value_counts_in_column_order"] = [1, 0, 2]
    if mutation == "count":
        item["pipe_separated_value_counts_in_column_order"] = [1, 1, 2]
    elif mutation == "bool_position":
        item["populated_columns"] = [True, 3]
    elif mutation == "missing":
        item["empty_columns"] = []
    elif mutation == "swapped":
        original["object"] = "A"
    elif mutation == "row":
        item["exact_row"] = "released-subject.tsv:1"
    pins = {n: table.core.sha(v) for n, v in data.items()}
    if mutation:
        with pytest.raises(ValueError):
            table.verify_endpoint_cell_counts(reading, data, pins, original)
    else:
        assert table.verify_endpoint_cell_counts(reading, data, pins, original) == set(data)


@pytest.mark.parametrize("mutation", [None, "hash", "extra", "same_name_wrong_bytes", "bool_bytes", "unexpected"])
def test_split_native_artifact_digests_and_sizes(mutation):
    outputs = {"a": {"bytes": 1, "sha256": "a" * 64}, "final": {"bytes": 2, "sha256": "f" * 64}}
    profile = {"saved_tables": {}, "saved_scalar_tables": {
        "hashes": {"omitted": ["final"], "field": "sha256"},
        "sizes": {"omitted": ["final"], "field": "bytes"}}}
    actual = {"hashes": {"a": "a" * 64}, "sizes": {"a": 1}}
    if mutation == "hash":
        actual["hashes"]["a"] = "f" * 64
    elif mutation == "extra":
        actual["sizes"]["extra"] = 1
    elif mutation == "same_name_wrong_bytes":
        actual["sizes"]["a"] = 2
    elif mutation == "bool_bytes":
        actual["sizes"]["a"] = True
    elif mutation == "unexpected":
        profile["saved_scalar_tables"]["sizes"]["omitted"].append("other")
    if mutation:
        with pytest.raises(ValueError):
            table.verify_saved_tables(profile, outputs, actual.__getitem__)
    else:
        table.verify_saved_tables(profile, outputs, actual.__getitem__)


@pytest.mark.parametrize("mutation", [None, "suffix", "duplicate", "replacement", "other_name"])
def test_independent_plain_bullet_output_digests(mutation):
    doc = "- REPORT.md " + "a" * 64
    if mutation == "suffix":
        doc += " as guessed"
    elif mutation == "duplicate":
        doc = doc + "\n" + doc
    elif mutation == "replacement":
        doc = doc.replace("a", "f")
    elif mutation == "other_name":
        doc = doc.replace("REPORT.md", "UNRELATED-REPORT.md")
    outputs = {"REPORT.md": {"sha256": "a" * 64, "bytes": 1}}
    if mutation:
        with pytest.raises(ValueError):
            table.receipt_rows(outputs, doc, simple_bullets=True)
    else:
        table.receipt_rows(outputs, doc, simple_bullets=True)


@pytest.mark.parametrize("mutation", [None, "locator", "paraphrase", "source", "order", "duplicate_term", "literal"])
def test_registered_node_definition_with_separate_authored_paraphrase(mutation):
    original = {"subject": "A", "object": "B"}
    reading = {"header": "NODE-HEADER.tsv line 1"}
    data = {"NODE-HEADER.tsv": b"id\tname\tdescription\n",
            "METPO-TERM.tsv": b"ID\tdefinition\nB\tdefinition B\n"}
    for role, ident in original.items():
        name = f"released-{role}.tsv"
        data[name] = f"{ident}\tname {ident}\tdefinition {ident}\n".encode()
        reading[role] = {"source": name + " line 1", "id": ident, "name": f"name {ident}",
                         "description": f"definition {ident}"}
    reading["object"]["description"] = {"exact_field": "released-object.tsv line 1, column 3",
                                         "interpretation": "assessor's separate wording"}
    changed = deepcopy(reading)
    if mutation == "locator":
        changed["object"]["description"]["exact_field"] = "released-subject.tsv line 1, column 3"
    elif mutation == "paraphrase":
        changed["object"]["description"]["interpretation"] = " "
    elif mutation == "source":
        changed["object"]["source"] = "released-subject.tsv line 1"
    elif mutation == "order":
        changed["subject"] = dict(reversed(changed["subject"].items()))
    elif mutation == "duplicate_term":
        data["METPO-TERM.tsv"] += b"B\tdefinition B\n"
    elif mutation == "literal":
        data["METPO-TERM.tsv"] = b"ID\tdefinition\nB\tother\n"
    pins = {n: table.core.sha(v) for n, v in data.items()}
    if mutation:
        with pytest.raises(ValueError):
            table.verify_located_endpoint_description(changed, data, pins, original)
    else:
        assert table.verify_located_endpoint_description(changed, data, pins, original) == set(data)
        assert changed == reading


@pytest.mark.parametrize("mutation", [None, "size", "missing_size", "unreported_size", "hash", "duplicate"])
def test_compact_named_size_and_digest_table(mutation):
    digest = "b" * 64
    outputs = {"A.json": {"bytes": 23, "sha256": digest}, "final.md": {"bytes": 41, "sha256": digest}}
    text = f"- A.json,23B: {digest}.\n- final.md: {digest}."
    if mutation == "size":
        text = text.replace("23B", "31B")
    elif mutation == "missing_size":
        text = text.replace(",23B", "")
    elif mutation == "unreported_size":
        text = text.replace("final.md:", "final.md,41B:")
    elif mutation == "hash":
        text = text.replace(digest, "c" * 64)
    elif mutation == "duplicate":
        text += "\n" + text.splitlines()[0]
    if mutation:
        with pytest.raises(ValueError):
            table.receipt_rows(outputs, text, sized_bullets=["A.json"])
    else:
        table.receipt_rows(outputs, text, sized_bullets=["A.json"])


@pytest.mark.parametrize("mutation", [None, "role", "declared_id", "column_order", "value"])
def test_authored_endpoint_projection_matches_registered_node_and_edge(mutation):
    original = {"subject": "sample:A", "object": "sample:B"}
    node = {"id": "sample:A", "name": "", "category": "class"}
    profile = {"measured_endpoints": {"subject": "assessment field"}}
    inputs = {"NODE-HEADER.tsv": table.core.sha(table.tsv(node)),
              "released-subject.tsv": table.core.sha(table.tsv(node.values()))}
    if mutation == "role":
        profile["measured_endpoints"] = {"other": "assessment field"}
    elif mutation == "declared_id":
        original["subject"] = "sample:B"
    elif mutation == "column_order":
        node = dict(reversed(node.items()))
    elif mutation == "value":
        node["name"] = "different"
    if mutation:
        with pytest.raises(ValueError):
            table.verify_measured_endpoints(profile, lambda _: node, inputs, original)
    else:
        table.verify_measured_endpoints(profile, lambda _: node, inputs, original)


def test_bullet_digest_and_optional_size_bind_the_named_saved_file():
    digest = "a" * 64
    outputs = {"REPORT.md": {"bytes": 12, "sha256": digest}}
    row = f"- REPORT.md {digest};12 bytes."
    table.receipt_rows(outputs, row, bullets=True)
    table.receipt_rows(outputs, f"- REPORT.md {digest}.", bullets=True)
    for bad in (row.replace("12", "13"), row.replace("REPORT", "REPORT-MEASURED"),
                row.replace(digest, "b" * 64), row + "\n- REPORT.md malformed"):
        with pytest.raises(ValueError):
            table.receipt_rows(outputs, bad, bullets=True)


def test_bullet_pin_count_must_match_verified_controls_and_inputs():
    name, digest = "EVIDENCE-PINS.sha256", "a" * 64
    outputs = {name: {"bytes": 20, "sha256": digest}}
    row = f"- {name} {digest};20 bytes,3 entries."
    table.receipt_rows(outputs, row, bullets=True, entry_counts={name: 3})
    for bad in (row.replace("3 entries", "99 entries"), row.replace(",3 entries", "")):
        with pytest.raises(ValueError, match="entry count"):
            table.receipt_rows(outputs, bad, bullets=True, entry_counts={name: 3})


def test_digest_only_independent_table_requires_exact_enrolled_outputs():
    digest = "7" * 64
    outputs = {"ASSESSMENT.json": {"bytes": 22, "sha256": digest}}
    row = f"| ASSESSMENT.json | {digest} |\n"
    table.receipt_rows(outputs, row, digest_only=True)
    for bad in (row + row, row.replace("ASSESSMENT", "REPORT"), row.replace(digest, "0" * 64)):
        with pytest.raises(ValueError, match="independent output digests"):
            table.receipt_rows(outputs, bad, digest_only=True)


def test_enum_membership_requires_each_reported_axis_to_pass():
    axes = {"claim": "CONFLICTING_EVIDENCE"}
    table.verified_categories({"claim": {"value": axes["claim"], "member": True}}, axes, value_member=True)
    for bad in (False, 1):
        with pytest.raises(ValueError, match="per-axis enum membership"):
            table.verified_categories({"claim": {"value": axes["claim"], "member": bad}}, axes, value_member=True)


def test_sha_first_table_requires_the_correct_size_in_its_own_column():
    digest = "e" * 64
    outputs = {"ASSESSMENT.json": {"bytes": 22, "sha256": digest}}
    row = f"| ASSESSMENT.json | {digest} |22|"
    table.receipt_rows(outputs, row, digest_first=True)
    with pytest.raises(ValueError, match="Different independent artifact table"):
        table.receipt_rows(outputs, row.replace("|22|", "|23|"), digest_first=True)


def test_indexed_exit_binds_one_terminal_and_one_caller_to_the_same_original():
    digest = "f" * 64
    args = (21, "04:15:00Z", "FINAL.md", digest, "caller333, Rootabcdef exit0.")
    lines = f"|21|04:15:00Z|FINAL.md|{digest}|\n-21 caller333, Rootabcdef exit0."
    assert table.indexed_exit(lines, *args)
    for changed in (
        lines.replace("-21", "-22"), lines.replace("|21|", "|22|"),
        lines + "\n-21 caller334, Rootabcdef exit1.",
        lines + f"\n|21|00:00:00Z|OTHER.md|{digest}|",
    ):
        assert not table.indexed_exit(changed, *args)


@pytest.mark.parametrize(
    "fault", ["different-size", "different-digest", "duplicate", "missing", "unmirrored-extra"]
)
def test_final_must_bind_all_observed_files_and_sizes(fault):
    h = "a" * 64
    observed = {"ASSESSMENT.json": {"bytes": 37, "sha256": h}}
    line = f"| ASSESSMENT.json | 37 | {h} |\n"
    final = line + f"| events.jsonl | retained stream | {h} |\n"
    table.receipt_rows(observed, final)
    if fault == "different-size":
        final = final.replace("37", "36")
    elif fault == "different-digest":
        final = final.replace(h, "b" * 64)
    elif fault == "duplicate":
        final += line
    elif fault == "missing":
        final = ""
    else:
        final += line.replace("ASSESSMENT.json", "other.json")
    with pytest.raises(ValueError):
        table.receipt_rows(observed, final)


@pytest.mark.parametrize("fault", ["failed", "repeated", "absent", "wrong"])
def test_writer_category_table_preserves_distinct_authored_decisions(fault):
    axes = {"claim": "INSUFFICIENT_EVIDENCE", "relation": "CORRECT"}
    entries = [{"path": f"axes.{k}.category", "value": v, "valid": True} for k, v in axes.items()]
    table.verified_categories(entries, axes)
    if fault == "failed":
        entries[0]["valid"] = False
    elif fault == "repeated":
        entries.append(entries[0])
    elif fault == "absent":
        entries.pop()
    else:
        entries[1]["value"] = "INCORRECT"
    with pytest.raises(ValueError):
        table.verified_categories(entries, axes)


def test_release_projection_keeps_header_order_and_final_empty_field():
    original = {"first": "a", "second": "b", "last": ""}
    assert table.tsv(original) == b"first\tsecond\tlast\n"
    assert table.tsv(original.values()) == b"a\tb\t\n"


@pytest.mark.parametrize("change", ["invalid", "label", "missing"])
def test_keyed_category_witness_preserves_authored_choice_and_pass_state(change):
    axes = {"claim": "SUPPORTED_AS_STATED", "literature": "PARTIAL"}
    observed = {k: {"category": v, "passed": True} for k, v in axes.items()}
    table.verified_categories(observed, axes)
    if change == "invalid":
        observed["claim"]["passed"] = False
    elif change == "label":
        observed["claim"]["category"] = "INSUFFICIENT_EVIDENCE"
    else:
        del observed["literature"]
    with pytest.raises(ValueError):
        table.verified_categories(observed, axes)


@pytest.mark.parametrize("change", ["value", "locator"])
def test_cited_enum_table_keeps_both_author_category_and_source_lines(change):
    axes = {"claim": "INSUFFICIENT_EVIDENCE", "literature": "PARTIAL"}
    cited = {k: {"value": v, "excerpt_lines": "3, 9"} for k, v in axes.items()}
    table.verified_categories(cited, axes, line_citations=True)
    cited["claim"]["value" if change == "value" else "excerpt_lines"] = "incorrect"
    with pytest.raises(ValueError):
        table.verified_categories(cited, axes, line_citations=True)


@pytest.mark.parametrize("bad", ["session", "turn", "time", "terminal"])
def test_distinct_caller_names_exact_native_run_and_terminal(bad):
    identity = {
        "session": "01a25e08-ac2f-7072-b06d-53dfbe8957ef",
        "turn": "01a25e08-ae84-75f1-a6f5-0fa6c21f47bd",
    }
    time = "03:44:31.156Z"
    witnesses = {**identity, "time": time, "terminal": "turn.completed"}
    final = " ".join(witnesses.values())
    assert table.same_native_terminal(final, final, identity, time)
    assert not table.same_native_terminal(final, final.replace(witnesses[bad], ""), identity, time)


def test_caller_identifies_actual_completion_record_and_time():
    h = "a" * 64
    t = "04:05:18.757Z"
    accepted = f"Native terminal {t}. The actual COMPLETION.json SHA256 {h}."
    assert table.named_completion_receipt(accepted, "COMPLETION.json", h, t)
    assert not table.named_completion_receipt(accepted.replace(t, "04:04:36Z"), "COMPLETION.json", h, t)
    assert not table.named_completion_receipt(
        accepted.replace("COMPLETION.json SHA256", "COMPLETION.json, other.json SHA256"),
        "COMPLETION.json", h, t,
    )


@pytest.mark.parametrize("false_name", ["MEASURED-COMPLETION.json", "old/COMPLETION.json", ".COMPLETION.json"])
def test_false_completion_name_does_not_bind_the_authentic_digest(false_name):
    digest = "9" * 64
    terminal = "04:05:18.757Z"
    caller = f"Native {terminal}. Only {false_name} SHA256 {digest} was measured."
    assert not table.named_completion_receipt(caller, "COMPLETION.json", digest, terminal)


def test_matched_enum_is_required_for_every_native_category():
    categories = {"claim": "CONTRADICTED_AS_STATED"}
    rows = [{"path": "axes.claim.category", "value": "CONTRADICTED_AS_STATED", "matched": True}]
    table.verified_categories(rows, categories, match_key="matched")
    rows[0]["matched"] = False
    with pytest.raises(ValueError):
        table.verified_categories(rows, categories, match_key="matched")


def test_annotated_fields_keep_order_and_blanks_and_reject_repeats():
    fields = [["subject", "s", "subject ID"], ["relation", "", "source blank"]]
    original = table.annotated_fields(fields)
    assert table.tsv(original) == b"subject\trelation\n"
    assert table.tsv(original.values()) == b"s\t\n"
    with pytest.raises(ValueError):
        table.annotated_fields(fields + [fields[0]])


@pytest.mark.parametrize("false_value", ["MEASURED-COMPLETION.json790B", "COMPLETION.json791B"])
def test_compact_completion_binds_exact_name_size_and_digest(false_value):
    digest = "8" * 64
    t = "04:21:41.242Z"
    caller = f"Native terminal{t}. COMPLETION.json790B SHA256{digest}."
    assert table.named_completion_receipt(caller, "COMPLETION.json", digest, t, size=790)
    changed = caller.replace("COMPLETION.json790B", false_value)
    assert not table.named_completion_receipt(changed, "COMPLETION.json", digest, t, size=790)
