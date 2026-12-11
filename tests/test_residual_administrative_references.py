"""Exercise the administrative field index with synthetic record-local references."""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import group_residual_administrative_references_20261211 as paths  # noqa: E402


def test_group_preserves_scope_and_ignores_array_coordinates():
    assert paths.group("/7/External links/straininfo link/2", 7) == "straininfo_link"
    assert paths.group("/7/External links", 7) == "external_links_parent"
    assert paths.group("/7/General/strain history/0", 7) == "strain_history"
    assert paths.group("/7/Sequence information/Genome sequences/2", 7) == "sequence_database_record"
    assert paths.group("/7/Sequence information/GC content/2", 7) == "other_source"
    assert paths.group("/7/Name and taxonomic classification", 7) == "name_and_classification_parent"
    assert paths.group("/7/General/NCBI tax id", 7) == "numeric_taxon_identifier"
    assert paths.group("/7/External links/culture collection no.", 7) == "collection_accession"
    assert paths.group("/7/Citations/PubMed ID", 7) == "publication_identifier"
    with pytest.raises(ValueError):
        paths.group("/8/External links", 7)


def test_unique_reference_owners_and_bibliography_have_separate_multiplicities():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
          CREATE TABLE doi_occurrences(record_index,role,reference_id,reference_pointer,normalized_doi);
          CREATE TABLE reference_entries(record_index,pointer,reference_id);
          CREATE TABLE field_reference_links(record_index,owner_pointer,ref_pointer,reference_id);
          INSERT INTO doi_occurrences VALUES (1,'reference_doi','7','/1/Reference/0','literal'),
            (1,'reference_doi','7','/1/Reference/0','literal'),
            (2,'reference_doi','7','/2/Reference/0','literal'),
            (3,'reference_doi','7','/3/Reference/0','literal'),
            (1,'bibliography_doi',NULL,NULL,'literal'), (1,'record_doi',NULL,NULL,'literal');
          INSERT INTO reference_entries VALUES (1,'/1/Reference/0','7'),
            (2,'/2/Reference/0','7'), (2,'/2/Reference/1','7'), (3,'/3/Reference/0','7');
          INSERT INTO field_reference_links VALUES (1,'/1/External links','/1/External links/@ref','7'),
            (1,'/1/General','/1/General/@ref','7'), (2,'/2/General','/2/General/@ref','7');
        """)
        expected = {"field_status": "unmapped", "raw_mentions": {"unique_field_link": 2, "bibliography": 1,
                    "ambiguous_field_link": 1, "unlinked_reference": 1}, "in_dated_42_text_gap": True}
        row = paths.trace(db, "literal", expected, "corrected")
        assert row["owner_link_counts"] == {"external_links_parent": 1, "general_record_parent": 1}
        assert row["resolved_work"] == "corrected" and row["literal_key"] == "literal"
        assert row["raw_mentions"] == expected["raw_mentions"]
        with pytest.raises(ValueError, match="Already present"):
            paths.trace(db, "literal", dict(expected, field_status="direct_or_single"), "corrected")
