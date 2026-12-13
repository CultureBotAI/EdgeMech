import gzip
import hashlib
import importlib
import json
import zlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("audit_metatraits_iron_projection")


def make_fixture(tmp, audit):
    paths = {}

    def add(name, content):
        path = tmp / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        paths[name] = path
        return path

    header = (
        "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tknowledge_level\t"
        "agent_type\thas_percentage\toriginal_object\toriginal_subject\tpublications\tunit\tvalue\n"
    )
    row = "X\tP\tCHEBI:82664\tR\tinfores:metatraits\tobs\tagent\t80.0\t\t\t\t\t\n"
    release = add("release", header + row * 2)
    manifest = add(
        "manifest",
        json.dumps(
            {"members": {"merged-kg_edges.tsv": {"sha256": audit.file_sha(release), "rows": 2}}}
        ),
    )
    compressed = zlib.compress(bytes([1]))
    (tmp / "bits").write_bytes(compressed)
    add(
        "scope",
        json.dumps(
            {
                "format": "edgemech-release-eligibility/v1",
                "rule": "exclude_all_exact_admitted_ontology_tuples",
                "phase": "full",
                "occurrences": 2,
                "eligible": 1,
                "excluded": 1,
                "rule_fields": ["subject", "predicate", "object", "primary_knowledge_source"],
                "release_manifest_sha256": audit.file_sha(manifest),
                "edge_member_sha256": audit.file_sha(release),
                "partitions": [
                    {
                        "first": 1,
                        "last": 2,
                        "sha256": hashlib.sha256(compressed).hexdigest(),
                        "file": "bits",
                        "bitmap_sha256": hashlib.sha256(bytes([1])).hexdigest(),
                        "eligible": 1,
                        "excluded": 1,
                    }
                ],
            }
        ),
    )
    add(
        "sssom",
        "subject_label\tobject_label\tobject_id\nIron\tIron\tCHEBI:82664\nFe(0)\tiron(0)\tCHEBI:82664\n",
    )
    add("dictionary", "ID\tsynonym property and value TUPLES\tassay outcome\nP\t'x'\t+\n")
    add("ordinary_producer", header + row)
    add("ordinary_nodes", "id\tname\nX\tfirst\n")
    add("gtdb_producer", header.replace("original_object\toriginal_subject\t", ""))
    add("gtdb_nodes", "id\tname\n")
    summaries = [
        {"name": "x: " + term, "majority_label": "true: (80%)", "percentages": {"true": 80}}
        for term in ["iron", "Fe(0)", "ferric ion"]
    ]
    summaries.append(
        {"name": "x: iron", "majority_label": "No robust majority", "percentages": {"true": 80}}
    )
    add("ordinary_raw", json.dumps({"tax_name": "first", "summaries": summaries}) + "\n")
    gtdb_raw = {"tax_name": "unlinked", "summaries": [summaries[1]]}
    add("gtdb_raw", gzip.compress((json.dumps(gtdb_raw) + "\n").encode()))
    row_sha = hashlib.sha256(row.encode()).hexdigest()
    identity = audit.occurrence(audit.file_sha(manifest), audit.file_sha(release), 1, row_sha)
    add("census", "1\t" + identity + "\t" + row_sha + "\tm1_only_six_axis\n")
    return paths


def config(tmp, audit, paths):
    inventory = tmp / "config.json"
    inventory.write_text(
        json.dumps(
            {
                "inputs": {
                    k: {"path": str(p), "sha256": audit.file_sha(p)} for k, p in paths.items()
                },
                "ledgers": ["census"],
            }
        )
    )
    return inventory


def test_source_candidates_qualification_and_multiplicity(tmp_path, audit):
    paths = make_fixture(tmp_path, audit)
    pin = config(tmp_path, audit, paths)
    pilot, full = (audit.run(pin, p) for p in (1, None))
    assert (
        pilot["physical"]
        == full["physical"]
        == [
            {
                "source": "infores:metatraits",
                "predicate": "P",
                "route": "multiple_compatible_native_positions",
                "compound_class": "generic|zero_or_metal",
                "count": 1,
            }
        ]
    )
    assert full["reviewed"][0]["count"] == 1
    for result in [pilot, full]:
        assert [
            v for v in result["native_vocabulary"] if v["source"] == "infores:gtdb-metatraits"
        ] == [
            {
                "source": "infores:gtdb-metatraits",
                "literal_summary_name": "x: Fe(0)",
                "exact_target_alias": True,
                "count": 1,
            }
        ]
    assert {
        v["literal_summary_name"] for v in full["native_vocabulary"] if not v["exact_target_alias"]
    } == {"x: ferric ion"}
    with pytest.raises(ValueError, match="outside eligible"):
        audit.run(pin, 2)
    paths["ordinary_raw"].write_text("{}")
    with pytest.raises(ValueError, match="pin mismatch"):
        audit.run(pin, None)


def test_unresolved_name_and_missing_producer(tmp_path, audit):
    paths = make_fixture(tmp_path, audit)
    paths["ordinary_nodes"].write_text("id\tname\nX\tOther\n")
    assert (
        audit.run(config(tmp_path, audit, paths), 1)["physical"][0]["route"]
        == "unresolved_exact_route"
    )
    paths["ordinary_producer"].write_text(
        paths["ordinary_producer"].read_text().splitlines()[0] + "\n"
    )
    with pytest.raises(ValueError, match="producer tuple"):
        audit.run(config(tmp_path, audit, paths), 1)


@pytest.mark.parametrize("missing_or_duplicate", ["missing", "duplicate"])
def test_incomplete_producer_schema(tmp_path, audit, missing_or_duplicate):
    paths = make_fixture(tmp_path, audit)
    if missing_or_duplicate == "missing":
        paths["ordinary_producer"].write_text(
            "object\tprimary_knowledge_source\nCHEBI:82664\tinfores:metatraits\n"
        )
    else:
        original = paths["ordinary_producer"].read_text()
        paths["ordinary_producer"].write_text(
            original.replace("subject\tpredicate", "subject\tsubject\tpredicate", 1)
        )
    with pytest.raises(ValueError, match="unexpected producer schema"):
        audit.run(config(tmp_path, audit, paths), 1)
