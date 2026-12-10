"""Controls for the September–October GTDB graph comparison."""

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_gtdb_assembly_relations_20261210 as audit

HEADER = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\textra\n"
GENOME = b"ncbi.assembly:GCF_000001.1"
TAXON = b"GTDB:s__Example"


def row(assembly=GENOME, taxon=TAXON, rel=audit.NEW, source=audit.SOURCE, reverse=False):
    subject, obj = (taxon, assembly) if reverse else (assembly, taxon)
    return b"\t".join((subject, rel[0], obj, rel[1], source, b"extra")) + b"\n"


def scan(rows, visit):
    return audit.scan(io.BytesIO(HEADER + b"".join(rows)), visit)


def test_other_sources_directions_and_relations_do_not_count_as_corrections(monkeypatch):
    monkeypatch.setattr(audit, "PILOT", 1)
    graph = audit.Comparison([True, True, False, True], None)
    scan(
        [
            row(rel=audit.OLD),
            row(rel=audit.OLD),
            row(rel=audit.OLD),
            row(rel=audit.OLD, taxon=b"GTDB:s__Missing"),
        ],
        graph.september,
    )
    scan(
        [
            row(),
            row(),
            row(rel=audit.OLD),
            row(reverse=True),
            row(source=b"infores:other"),
            row(rel=(audit.NEW[0], audit.OLD[1])),
            row(taxon=b"GTDB:s__Changed"),
            row(assembly=GENOME + b"0"),
        ],
        graph.october,
    )
    result = graph.report()
    assert result["originals_by_exact_october_count"] == {2: 2, 0: 1}
    assert result["originals_by_any_october_count"] == {6: 2, 0: 1}
    assert result["september_pairs_by_multiplicity"] == {2: 1, 1: 1}
    assert result["excluded_september_family_rows"] == 1
    assert result["originals_with_persisting_old_assertion"] == 2
    assert result["originals_with_nonmatching_october_assertions"] == 2
    assert result["originals_one_to_one_no_extras"] == 0
    assert result["outside_cohort_october_forward_exact"] == {
        "rows": 2,
        "pairs": 2,
        "rows_on_original_assemblies": 1,
    }


def test_single_ordinal_selects_by_physical_occurrence_and_scans_all_october_rows():
    graph = audit.Comparison([True, True], 2)
    scan([row(rel=audit.OLD, taxon=b"GTDB:s__Other"), row(rel=audit.OLD)], graph.september)
    scan([row(taxon=b"GTDB:s__Other"), row()], graph.october)
    report = graph.report()
    assert report["originals_one_to_one_no_extras"] == report["eligible_september_originals"] == 1
    assert (
        report["witness"]["september"]["ordinal"] == report["witness"]["october"][0]["ordinal"] == 2
    )
    assert report["outside_cohort_october_forward_exact"] is None


def test_excluded_or_absent_pilot_cannot_issue_a_positive_report():
    graph = audit.Comparison([False, True], 1)
    scan([row(rel=audit.OLD), row(rel=audit.OLD)], graph.september)
    with pytest.raises(ValueError, match="outside"):
        graph.report()


@pytest.mark.parametrize("change", ["none", "trailing_bytes", "row_count", "duplicate_member"])
def test_archive_binds_consumed_member_manifest_and_complete_compressed_stream(
    tmp_path, monkeypatch, change
):
    source = HEADER + row()
    metadata = {
        "bytes": len(source),
        "rows": 2 if change == "row_count" else 1,
        "sha256": hashlib.sha256(source).hexdigest(),
    }
    manifest = json.dumps({"members": {audit.MEMBER: metadata}}).encode()
    members = [(audit.MEMBER, source), ("manifest.json", manifest)]
    if change == "duplicate_member":
        members.append((audit.MEMBER, source))
    path = tmp_path / "graph.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    monkeypatch.setattr(audit, "OCT", hashlib.sha256(manifest).hexdigest())
    monkeypatch.setattr(audit, "OCT_EDGE", metadata["sha256"])
    monkeypatch.setattr(audit, "ARCHIVE", hashlib.sha256(path.read_bytes()).hexdigest())
    if change == "trailing_bytes":
        with path.open("ab") as stream:
            stream.write(b"trailing bytes")
    rows = []
    if change != "none":
        with pytest.raises(ValueError):
            audit.october(path, lambda *args: rows.append(args))
    else:
        audit.october(path, lambda *args: rows.append(args))
        assert rows == [(1, row(), (GENOME, TAXON), "forward", *audit.NEW, audit.SOURCE)]
