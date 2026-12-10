"""Exercise signed endpoint direction, identifier namespaces, exact fields and physical multiplicities."""

import hashlib
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_lpsn_publication_mentions_20261210 as joined  # noqa: E402


def test_compares_both_directions_and_preserves_row_multiplicity(tmp_path):
    new = ("biolink:mentions", "IAO:0000142", "infores:lpsn")
    old = ("biolink:close_match", "skos:closeMatch", "infores:lpsn")
    def row(s, o, fields):
        pred, rel, source = fields
        return "\t".join([s, pred, o, rel, source, "knowledge_assertion", "manual_agent"])

    source = tmp_path / "edges.tsv"
    source.write_text("\n".join(["\t".join(joined.HEADER), row("doi:10.0/A", "lpsn:7", new),
        row("doi:10.0/A", "lpsn:7", new), row("DOI:10.0/a", "lpsn:7", new), row("lpsn:7", "doi:10.0/A", old),
        row("PMID:1", "lpsn:7", (new[0], "WRONG:1", new[2])),
        row("pmid:02", "lpsn:7", (new[0], new[1], "infores:elsewhere")), row("pmid:2", "lpsn:8", new)]) + "\n")
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    forward, reverse, n = joined.native_index(source, checksum)
    assert n == 7
    found = joined.compare_pair("lpsn:7", "doi:10.0/A", forward, reverse)
    assert (found["status"], found["exact_mentions"], found["normalized_only_mentions"]) == ("duplicate_exact", 2, 1)
    assert found["old_exact_close_match_rows"] == 1
    assert [r["row_number"] for r in found["publication_to_taxon"]] == [1, 2, 3]
    assert joined.compare_pair("lpsn:7", "DOI:10.0/A", forward, reverse)["status"] == "multiple_normalized"
    assert joined.compare_pair("lpsn:7", "PMID:1", forward, reverse)["status"] == "different_predicate_relation_or_source"
    assert joined.compare_pair("lpsn:7", "pmid:02", forward, reverse)["status"] == "different_predicate_relation_or_source"
    assert joined.compare_pair("lpsn:7", "pmid:2", forward, reverse)["status"] == "absent"
    assert joined.compare_pair("lpsn:8", "PMID:2", forward, reverse)["status"] == "normalized_only"
    assert joined.compare_pair("lpsn:8", "pmid:2", forward, reverse)["status"] == "exact"
    with pytest.raises(ValueError, match="completed producer"):
        joined.native_index(source, "a" * 64)


def test_private_publication_is_exclusive(tmp_path):
    tmp_path.chmod(0o700)
    out = tmp_path / "comparison.gz"
    receipt = {"summary": {"new_credits": 0}}
    assert joined.publish(out, receipt) == hashlib.sha256(out.read_bytes()).hexdigest()
    assert os.stat(out).st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        joined.publish(out, receipt)
