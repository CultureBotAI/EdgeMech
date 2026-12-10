"""Controls for the GTDB physical producer/retained taxonomy comparison (#776)."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_gtdb_historical_inputs_20261210 as audit  # noqa: E402

HEADER = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"
PILOT = b"ncbi.assembly:" + audit.PILOT_ASSEMBLY
SPECIES = b"GTDB:s__Example_alpha"
ROW = b"\t".join((PILOT, audit.OLD[0], SPECIES, audit.OLD[1], audit.SOURCE, b"")) + b"\n"
MEMBERSHIP = {
    "same_species": 1,
    "eligible_occurrences_checked": 1,
    "source_accessions_without_an_eligible_edge": 0,
    "exceptions": [],
    "pilot": {"accession": audit.PILOT_ASSEMBLY.decode(), "released_species": SPECIES.decode()},
}


def compare(rows):
    return audit.compare_edges(
        io.BytesIO(HEADER + rows), {audit.PILOT_ASSEMBLY: (SPECIES,)}, MEMBERSHIP, True
    )


def test_unrelated_source_remains_in_physical_table_only():
    raw, result = compare(ROW.replace(audit.SOURCE, b"infores:other") + ROW)
    assert raw["rows"] == 2
    assert result["selected_distinct_pairs"] == 1
    assert result["physical_pilot"]["producer_data_row"] == 2


@pytest.mark.parametrize(
    "rows",
    [
        ROW + ROW,
        ROW.replace(b"_alpha", b"_beta"),
        ROW.replace(audit.PILOT_ASSEMBLY, b"GCA_000378165.1"),
        ROW.replace(audit.PILOT_ASSEMBLY, b"GCF_000378165.2"),
        ROW.replace(audit.OLD[1], b"RO:0002162"),
    ],
)
def test_duplicate_or_unmatched_assignment_fails(rows):
    with pytest.raises(ValueError):
        compare(rows)
