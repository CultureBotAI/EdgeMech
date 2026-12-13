"""Synthetic controls for the ordinary MetaTraits negative acid-formation audit."""

import hashlib
import json
from pathlib import Path
from runpy import run_path

import pytest

MODULE = run_path(str(Path(__file__).parents[1] / "scripts/adhoc/audit_metatraits_negative_acid.py"))
audit = MODULE["audit"]
SHARED = MODULE["SHARED"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path, text):
    path.write_text(text)
    return {"path": path.name, "sha256": sha(path.read_bytes())}


def edge(subject, percentage):
    fields = dict(subject=subject, predicate="METPO:2000028", object="chem:1", relation="RO:0002234",
                  primary_knowledge_source="infores:metatraits", has_percentage=percentage)
    return "\t".join(fields.get(name, "") for name in SHARED) + "\n"


@pytest.fixture
def inputs(tmp_path):
    fields = "\t".join(SHARED) + "\n"
    first, second = edge("tax:2", "0.0"), edge("tax:1", "10.0")
    extra = first.replace("infores:metatraits", "infores:gtdb-metatraits")
    bacdive = first.replace("infores:metatraits", "infores:bacdive").replace("RO:0002234", "RO:0000057")
    rows = [first, second, first, extra, bacdive]
    controls = []
    native = []
    for index, (row, species, percentages, positive) in enumerate((
        (first, "Example two", {"false": 100}, 0),
        (second, "Example one", {"false": 90, "true": 10}, 1),
    )):
        controls.append(dict(ordinal=index + 1, supplier_line=4 - index, native_line=index + 1,
                             summary_index=0, row_sha256=sha(row.encode()),
                             observations=10, databases=1, positive_observations=positive))
        native.append({"tax_name": species, "summaries": [{
            "name": "builds acid from: Example sugar", "is_discrete": True,
            "num_observations": 10, "unique_databases": 1,
            "majority_label": f"false: ({percentages['false']}%)", "percentages": percentages,
        }]})
    manifest = {
        "release": pin(tmp_path / "release", fields + "".join(rows)),
        "supplier": pin(tmp_path / "supplier", fields + "".join((extra, second, first, first))),
        "nodes": pin(tmp_path / "nodes", "id\tname\ntax:2\tExample two\ntax:1\tExample one\n"
                     "chem:1\tExample sugar\n"),
        "native": pin(tmp_path / "native", "".join(json.dumps(r) + "\n" for r in native)),
        "controls": controls, "shared_sha256": sha("".join(sorted(rows[:3])).encode()),
    }
    path = tmp_path / "inputs.json"
    path.write_text(json.dumps(manifest))
    return path


def test_pilot_and_full_preserve_multiplicity(inputs):
    pilot, full = audit(inputs, True), audit(inputs)
    assert pilot["physical_rows"] == pilot["native_controls"]["verified"] == 1
    assert pilot["nonzero_positive_percentage"] == 0
    assert full["relation_counts"] == {"RO:0002234": 3}
    assert full["released_predicate_by_source_relation"] == [
        {"source": "infores:bacdive", "relation": "RO:0000057", "physical_rows": 1},
        {"source": "infores:gtdb-metatraits", "relation": "RO:0002234", "physical_rows": 1},
        {"source": "infores:metatraits", "relation": "RO:0002234", "physical_rows": 3},
    ]
    assert full["zero_positive_percentage"] == 2
    assert full["nonzero_positive_percentage"] == 1
    assert full["native_controls"] == {"verified": 2, "with_minority_positive_percentage": 1}
    assert full["distinct_objects"] == 1 and full["distinct_subjects"] == 2
    assert full["manifest_sha256"] == sha(inputs.read_bytes())


@pytest.mark.parametrize("predicate_first", [True, False])
def test_noncontrol_sources_and_multiset_with_boundary_predicate(inputs, predicate_first):
    manifest = json.loads(inputs.read_text())
    # Keep every ordinary original as a control, so losing another source is
    # invisible to the pinned ordinary multiset.
    for key, duplicate_index in (("release", 3), ("supplier", 4)):
        path = inputs.parent / manifest[key]["path"]
        lines = path.read_text().splitlines(True)
        del lines[duplicate_index]
        manifest[key] = pin(path, "".join(lines))
    release = (inputs.parent / manifest["release"]["path"]).read_text().splitlines(True)
    manifest["shared_sha256"] = sha("".join(sorted(release[1:3])).encode())
    inputs.write_text(json.dumps(manifest))
    original = audit(inputs)
    source_order = list(reversed([i for i, name in enumerate(SHARED) if name != "predicate"]))
    predicate = SHARED.index("predicate")
    order = [predicate, *source_order] if predicate_first else [*source_order, predicate]
    for key in ("release", "supplier"):
        path = inputs.parent / manifest[key]["path"]
        changed = []
        for line in path.read_text().splitlines():
            fields = line.split("\t")
            changed.append("\t".join(fields[i] for i in order) + "\n")
        manifest[key] = pin(path, "".join(changed))
        if key == "release":
            for c in manifest["controls"]:
                c["row_sha256"] = sha(changed[c["ordinal"]].encode())
    inputs.write_text(json.dumps(manifest))
    reordered = audit(inputs)
    assert reordered["released_predicate_by_source_relation"] == original["released_predicate_by_source_relation"]
    assert reordered["shared_multiset_sha256"] == original["shared_multiset_sha256"]


@pytest.mark.parametrize(("failure", "message"), [
    ("digest", "digest mismatch"), ("duplicate_missing", "multisets differ"),
    ("wrong_trait", "Native trait differs"), ("wrong_label", "sign or percentage"),
    ("wrong_count", "control counts differ"), ("wrong_ordinal", "identity mismatch"),
    ("empty_controls", "At least one"), ("negative_index", "coordinate"),
    ("wrong_full_digest", "Full group digest"),
])
def test_mismatched_inputs_rejected(inputs, failure, message):
    manifest = json.loads(inputs.read_text())
    if failure == "digest":
        with (inputs.parent / "native").open("a") as stream:
            stream.write("{}\n")
    elif failure == "duplicate_missing":
        source = inputs.parent / "supplier"
        manifest["supplier"] = pin(source, "".join(source.read_text().splitlines(True)[:-1]))
    elif failure in {"wrong_trait", "wrong_label"}:
        source = inputs.parent / "native"
        text = source.read_text()
        text = (text.replace("Example sugar", "Another sugar", 1) if failure == "wrong_trait"
                else text.replace("false: (90%)", "false: (99%)"))
        manifest["native"] = pin(source, text)
    elif failure == "wrong_count":
        manifest["controls"][1]["observations"] = 5
    elif failure == "wrong_ordinal":
        manifest["controls"][1]["row_sha256"] = "0" * 64
    elif failure == "empty_controls":
        manifest["controls"] = []
    elif failure == "negative_index":
        manifest["controls"][1]["summary_index"] = -1
    elif failure == "wrong_full_digest":
        manifest["shared_sha256"] = "0" * 64
    inputs.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=message):
        audit(inputs)
