"""Exercise ordered replay and preservation of citation roles across item-table successors."""

import csv
import gzip
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from extend_external_record_citation_coverage_20261211 import later_items  # noqa: E402


def table(records):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(records[0]), delimiter="\t")
    writer.writeheader()
    writer.writerows(records)
    return gzip.compress(text.getvalue().encode())


def inputs():
    base = {"record_pointer": "/7", "item_pointer": "/7/External links/literature/0",
            "native_role": "bibliography", "pmid": "111", "v4_confirmed_doi": ""}
    crosswalk = {"rows": [{"raw_record_pointer": "/7", "item_pointer": base["item_pointer"],
                           "bacdive_id": 8, "source_role": "bibliography", "pmid": "111"}]}
    return base, crosswalk


def test_addition_and_control_match_and_keep_the_native_role():
    base, crosswalk = inputs()
    new = dict(base, v5_confirmed_doi="10.9999/test", v6_confirmed_doi="10.9999/test")
    data = table([base]), table([new]), crosswalk, []
    result = later_items(*data)
    assert result == later_items(*data, control=base["item_pointer"])
    assert result[0].doi == "10.9999/test"
    assert result[0].role == "bibliography"
    assert result[0].route == "v5_confirmed_doi"


@pytest.mark.parametrize("value", ["", "10.9999/replacement"])
def test_later_versions_cannot_remove_or_replace_a_newly_confirmed_doi(value):
    base, crosswalk = inputs()
    new = dict(base, v5_confirmed_doi="10.9999/test", v6_confirmed_doi=value)
    with pytest.raises(ValueError, match="Existing assignment changed"):
        later_items(table([base]), table([new]), crosswalk, [])


def test_reject_changed_predecessor_role():
    base, crosswalk = inputs()
    new = dict(base, native_role="reference", v5_confirmed_doi="10.9999/test")
    with pytest.raises(ValueError, match="Changed predecessor item"):
        later_items(table([base]), table([new]), crosswalk, [])


def test_reject_unmatched_item_count():
    base, crosswalk = inputs()
    new = dict(base, v5_confirmed_doi="")
    with pytest.raises(ValueError, match="longer"):
        later_items(table([base]), table([new, new]), crosswalk, [])


def test_reject_distinct_dois_for_two_native_positions_with_one_pmid():
    base, crosswalk = inputs()
    second = dict(base, item_pointer="/7/External links/literature/1")
    crosswalk["rows"].append(dict(crosswalk["rows"][0], item_pointer=second["item_pointer"]))
    new = [dict(base, v5_confirmed_doi="10.9999/one"), dict(second, v5_confirmed_doi="10.9999/two")]
    with pytest.raises(ValueError, match="Conflicting article DOI for one PMID"):
        later_items(table([base, second]), table(new), crosswalk, [])
