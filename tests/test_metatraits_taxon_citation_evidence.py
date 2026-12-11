import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from metatraits_taxon_citation_evidence_20261211 import NEUTRAL, delivery  # noqa: E402


def delivery_inputs():
    clock = b"2026-12-11T21:03:01Z\n"
    files = {name: (name + "\n").encode() for name in NEUTRAL}
    groups = [clock + value + clock for value in files.values()]
    flags = {name: False for name in ("original_truncation_observed", "publication_body_read",
                                      "abstract_text_read", "rendered_page_read", "trait_or_genome_analysis")}
    return {**flags, "source_result_utc": "2026-12-11T21:03:01.207Z", "source_groups": 6,
            "text_originals_delivered_whole": 6, "exact_group_bytes_compared": True,
            "input_bytes": [len(x) for x in files.values()], "group_bytes": list(map(len, groups)),
            "group_sha256": [hashlib.sha256(x).hexdigest() for x in groups]}, files


def test_complete_clock_wrapped_source_delivery():
    access, files = delivery_inputs()
    delivery(access, files)


@pytest.mark.parametrize("field,value", [("source_groups", 6.0), ("publication_body_read", 0),
                                          ("source_result_utc", "2026-12-11T21:03:02.207Z")])
def test_extent_changes_reject(field, value):
    access, files = delivery_inputs()
    access[field] = value
    with pytest.raises(ValueError):
        delivery(access, files)


def test_canonical_and_selected_producer_sources_cannot_be_swapped():
    access, files = delivery_inputs()
    files["PRODUCER.tsv"], files["CANONICAL-GTDB.tsv"] = files["CANONICAL-GTDB.tsv"], files["PRODUCER.tsv"]
    with pytest.raises(ValueError):
        delivery(access, files)
