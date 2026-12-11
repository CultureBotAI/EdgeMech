"""Exercise administrative source ownership and bibliographic boundaries using artificial catalogue entries."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))

from check_bacdive_catalogue_classifications_20261211 import (  # noqa: E402
    PREFIX,
    SOURCE,
    catalogue_owners,
    selected,
)


def test_item_and_enclosing_roles_do_not_inherit_sibling_citations():
    kit = {"kit_name": "Synthetic A", "citation": "PMID:12345", "wells": [
        {"name": "item", "type": ["chemical"], "doi": "10.1234/example"},
        {"name": "sibling", "type": ["enzyme"], "reference": "PMID:98765"}]}
    subject = PREFIX + "Synthetic_A_item"
    owner, = catalogue_owners({"api_kits": [kit]}, {subject})[subject]
    assert owner["item_name_pointer"] == "/api_kits/0/wells/0/name"
    assert owner["item_citations"] == [
        ["/api_kits/0/wells/0/doi", "citation_field"],
        ["/api_kits/0/wells/0/doi", "doi", "10.1234/example", "10.1234/example"]]
    assert owner["enclosing_kit_citations"] == [
        ["/api_kits/0/citation", "citation_field"], ["/api_kits/0/citation", "pmid", "12345"]]


def test_archived_name_collisions_remain_multiple_and_unsupported_items_are_skipped():
    data = {"api_kits": [{"kit_name": "Demo", "wells": [
        {"name": "A B", "type": ["chemical"]}, {"name": "A_B", "type": ["enzyme"]},
        {"name": "A_B", "type": ["other"]}]}]}
    subject = PREFIX + "Demo_A_B"
    assert [c["item_name_pointer"] for c in catalogue_owners(data, {subject})[subject]] == [
        "/api_kits/0/wells/0/name", "/api_kits/0/wells/1/name"]


def test_requires_exact_target_and_source():
    row = dict(subject=PREFIX + "demo", predicate="biolink:subclass_of", object="MICRO:0000903",
               relation="rdfs:subClassOf", primary_knowledge_source=SOURCE)
    assert selected(row)
    assert not selected(dict(row, primary_knowledge_source="infores:other"))
    assert not selected(dict(row, object="MICRO:other"))
