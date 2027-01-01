import hashlib
import importlib
import json
import sqlite3
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("count_signed_utilization_20261213")


def put(path, content):
    path.write_text(json.dumps(content))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(tmp, audit):
    source = "kgmicrobe.strain:bacdive_1"
    tuples = [(2, "x", "doi:10.1234/A|https://doi.org/10.1234/a"),
              (27, "x", ""), (3, "x", ""), (2, "y", ""), (27, "y", "")]
    raw = [f"{source}\tMETPO:{2000000+p}\t{c}\tinfores:bacdive\t{pub}\n".encode()
           for p, c, pub in tuples]
    member = tmp / "merged-kg_edges.tsv"
    member.write_bytes(b"subject\tpredicate\tobject\tprimary_knowledge_source\tpublications\n" + b"".join(raw))
    edge = audit.file_sha(member)
    manifest = tmp / "manifest"
    manifest_sha = put(manifest, {"members": {member.name: {"sha256": edge, "rows": 5}}})
    scope = tmp / "scope"
    bits = bytes([15])
    compressed = zlib.compress(bits)
    (tmp / "bits").write_bytes(compressed)
    put(scope, {"format": "edgemech-release-eligibility/v1", "rule": "exclude_all_exact_admitted_ontology_tuples",
                "rule_fields": ["subject", "predicate", "object", "primary_knowledge_source"],
                "phase": "full", "occurrences": 5, "eligible": 4, "excluded": 1, "edge_member_sha256": edge,
                "release_manifest_sha256": manifest_sha,
                "partitions": [{"first": 1, "last": 5, "file": "bits", "sha256": audit.sha(compressed),
                                "bitmap_sha256": audit.sha(bits), "eligible": 4, "excluded": 1}]})
    dictionary = tmp / "dictionary"
    dictionary.write_text("ID\tsynonym property and value TUPLES\tassay outcome\tsynonym source\tparent property\n"
                          + "".join(f"METPO:{2000002+i}\t'assay {i%25}'\t{sign}\thttps://bacdive.dsmz.de/\torganism interacts with chemical\n"
                                    for i, sign in enumerate("+"*25+"-"*25)))
    row_sha = audit.sha(raw[0])
    key = audit.occurrence(manifest_sha, edge, 1, row_sha)
    ledger = tmp / "ledger"
    ledger.write_text(f"1\t{key}\t{row_sha}\tm1_only_six_axis\n")
    lookup = tmp / "lookup"
    db = sqlite3.connect(lookup)
    db.executescript("CREATE TABLE pairs(ordinal,doi); CREATE TABLE originals(ordinal,occurrence_id,row_sha256);"
                     "CREATE TABLE lookup(ordinal,doi,sole_or_all,qualification);")
    db.execute("INSERT INTO originals VALUES(?,?,?)", (1, key, row_sha))
    db.execute("INSERT INTO pairs VALUES(1,'10.1234/a')")
    db.execute("INSERT INTO lookup VALUES(1,'10.1234/a',1,'matched_unique_position')")
    db.commit()
    db.close()
    supplement = tmp / "supplement"
    supplement.write_text("ordinal\toccurrence_id\trow_sha256\tdoi\tattribution\n")
    return SimpleNamespace(manifest=manifest, member=member, dictionary=dictionary, scope=scope,
                           ledger=[ledger], pilot=None, lookup=lookup, lookup_sha=audit.file_sha(lookup),
                           supplement=supplement, supplement_sha=audit.file_sha(supplement),
                           scope_sha=audit.file_sha(scope), dictionary_sha=audit.file_sha(dictionary))


def test_opposed_release_and_distinct_source_roles(tmp_path, audit):
    args = fixture(tmp_path, audit)
    result = audit.run(args)
    assert result["population"][0]["opposed_physical_originals"] == 2
    assert result["population"][0]["eligible_originals"] == 4
    assert result["assay_counts"] == [{"assay": "assay 0", "combinations": 1, "physical_originals": 2}]
    assert result["citation"][0]["literal_doi_mentions"] == 2
    assert result["citation"][0]["distinct_lowercase_keys"] == 1
    assert result["citation"][0]["distinct_literal_spellings"] == 2
    assert result["field_role"][0]["pairs"] == 1
    assert result["review"][0]["authored_combinations"] == 1
    assert result["review"][0]["both_signs_individually_authored"] == 0
    args.pilot = ["kgmicrobe.strain:bacdive_1", "y"]
    assert audit.run(args)["population"][0]["opposed_combinations"] == 0


def test_modified_release_and_supplement_rejected(tmp_path, audit):
    args = fixture(tmp_path, audit)
    args.supplement.write_text("different")
    with pytest.raises(ValueError, match="supplement pin"):
        audit.run(args)
    args.supplement_sha = audit.file_sha(args.supplement)
    args.member.write_bytes(args.member.read_bytes().replace(b"doi:10.1234/A", b"doi:10.1234/Z"))
    with pytest.raises(ValueError, match="physical row changed"):
        audit.run(args)


def test_scope_pin_and_excluded_case(tmp_path, audit):
    args = fixture(tmp_path, audit)
    args.scope.write_text(args.scope.read_text() + "\n")
    with pytest.raises(ValueError, match="scope pin"):
        audit.run(args)
    args.scope_sha = audit.file_sha(args.scope)
    fifth = args.member.read_bytes().splitlines(keepends=True)[5]
    h = audit.sha(fifth)
    key = audit.occurrence(audit.file_sha(args.manifest), audit.file_sha(args.member), 5, h)
    args.ledger[0].write_text(f"5\t{key}\t{h}\tauthored\n")
    args.pilot = ["kgmicrobe.strain:bacdive_1", "x"]
    with pytest.raises(ValueError, match="excluded original"):
        audit.run(args)


def test_alternative_field_without_release_literal_and_invalid_flag(tmp_path, audit):
    args = fixture(tmp_path, audit)
    row_sha = audit.sha(args.member.read_bytes().splitlines(keepends=True)[2])
    key = audit.occurrence(audit.file_sha(args.manifest), audit.file_sha(args.member), 2, row_sha)
    with sqlite3.connect(args.lookup) as db:
        db.execute("INSERT INTO originals VALUES(2,?,?)", (key, row_sha))
        db.execute("INSERT INTO pairs VALUES(2,'10.1234/b')")
        db.execute("INSERT INTO lookup VALUES(2,'10.1234/b',0,'some_matching_fields')")
    args.lookup_sha = audit.file_sha(args.lookup)
    result = audit.run(args)
    roles = {r["role"]: r["pairs"] for r in result["field_role"]}
    assert roles["nonqualifying_field_without_release_literal"] == 1
    assert roles["qualified_field_without_release_literal"] == 0
    with sqlite3.connect(args.lookup) as db:
        db.execute("UPDATE lookup SET sole_or_all=1 WHERE ordinal=2")
    args.lookup_sha = audit.file_sha(args.lookup)
    with pytest.raises(ValueError, match="qualification label/flag"):
        audit.run(args)
