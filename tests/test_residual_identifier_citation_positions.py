"""Check that cohort mode keeps the control's actual identifier-reference tuples."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from residual_identifier_citation_positions_20261211 import branch, record_masks


def test_record_masks_collects_the_same_control_pairs_in_both_modes():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE records (bacdive_id INTEGER, record_index INTEGER);
            CREATE TABLE field_reference_links
                (record_index INTEGER, owner_pointer TEXT, ref_pointer TEXT, reference_id TEXT);
            CREATE TABLE doi_occurrences
                (record_index INTEGER, reference_id TEXT, pointer TEXT, normalized_doi TEXT, role TEXT);
            INSERT INTO records VALUES (11, 3), (12, 4);
            INSERT INTO field_reference_links VALUES
                (3, '/3/Name and taxonomic classification/LPSN', '/3/a/@ref', '1'),
                (4, '/4/External links/straininfo link/0', '/4/b/@ref', '2');
            INSERT INTO doi_occurrences VALUES
                (3, '1', '/3/Reference/0/doi~1url', '10.1000/one', 'reference_doi'),
                (4, '2', '/4/Reference/0/doi~1url', '10.1000/two', 'reference_doi');
        """)
        pilot, pilot_pairs = record_masks(db, 11, only_control=True)
        cohort, cohort_pairs = record_masks(db, 11, only_control=False)
    assert pilot == {11: [3, 1]}
    assert cohort == {11: [3, 1], 12: [4, 2]}
    assert (
        cohort_pairs
        == pilot_pairs
        == [
            (
                "/3/Name and taxonomic classification/LPSN",
                "/3/a/@ref",
                "1",
                "/3/Reference/0/doi~1url",
                "10.1000/one",
            ),
        ]
    )
    assert branch(3, "/3/Name and taxonomic classification/LPSN2") == 4
