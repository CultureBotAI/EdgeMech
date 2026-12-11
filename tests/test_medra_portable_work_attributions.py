"""Preserve source ownership and dated availability on a mEDRA table extension."""

import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_medra_work_attributions_20261211 import (  # noqa: E402
    V4_HEADER,
    attach,
    registry_work,
    work_row,
)

DOI = "10.1234/example"
ITEM = dict(pmid="12", pubmed_response_sha256="b" * 64, openalex_candidate_doi=DOI,
            openalex_status="same_work_doi", disposition="outside_checked_registry",
            v4_confirmed_doi="", native_role="bibliography", record_pointer="/1",
            item_pointer="/1/External links/literature/2")
ROLE = dict(pmid="12", doi=DOI, pubmed_response_sha256="b" * 64, reason="Reviewed fields",
            pubmed_pointer="/result/12", source_member="responses/0.json", source_sha256="a" * 64,
            disposition="primary_article_verified")


def test_unsolved_case_and_existing_assignments_retain_their_own_roles():
    assert attach(ITEM, ROLE)[-1] == DOI
    assert attach(ITEM, {**ROLE, "disposition": "unresolved"})[-1] == ""
    assert attach({**ITEM, "v4_confirmed_doi": DOI}, None)[-1] == DOI
    for field, value in [("pmid", "13"), ("pubmed_response_sha256", "c" * 64),
                         ("openalex_candidate_doi", DOI + "x"), ("v4_confirmed_doi", DOI)]:
        with pytest.raises(ValueError):
            attach({**ITEM, field: value}, ROLE)


def test_existing_cells_and_off_roster_holdings():
    new = work_row(DOI, None, [ITEM], set())
    row = dict(zip(V4_HEADER, new[:len(V4_HEADER)], strict=True))
    assert (row["m1_held"], row["m5_held"]) == ("0", "NA")
    assert new[-2:] == ["0", "1"]
    row["v4_source_routes"] = "native"
    assert work_row(DOI, row, [ITEM], set()) == [*row.values(), "native+medra_pubmed_registration", "12", "0", "1"]
    with pytest.raises(ValueError):
        work_row(DOI, None, [ITEM], {"pmid:12"})


@pytest.mark.parametrize("source_role,locator,valid", [
    ("reference", "/1/Reference", True),
    ("reference", "/1/Reference/2", True),
    ("bibliography", "/1/External links/literature", True),
    ("reference", "/1/External links/literature/2", False),
    ("bibliography", "/1/Reference/2", False),
    ("bibliography", "/1/unrelated/2", False),
    ("bibliography", "/10/External links/literature/2", False),
    ("bibliography", "/1/External links/literature/2/title", False),
])
def test_item_locator_binds_exact_native_role(source_role, locator, valid):
    item = {**ITEM, "native_role": source_role, "item_pointer": locator}
    if valid:
        assert attach(item, ROLE)[-1] == DOI
    else:
        with pytest.raises(ValueError, match="pointer differs"):
            attach(item, ROLE)


@pytest.mark.parametrize("doi,kind", [(DOI.upper(), "article-journal"), (DOI+"x", "article-journal"), (DOI, "dataset")])
def test_returned_registration_requires_own_article_doi(doi, kind):
    raw = json.dumps({"DOI": doi, "type": kind}).encode()
    sha = hashlib.sha256(raw).hexdigest()
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("responses/0.json", raw)
    source = dict(source_member="responses/0.json", requested_doi=DOI, sha256=sha,
                  state="article_metadata", openalex_linked_pmid="12")
    with ZipFile(buf) as z:
        if doi.casefold() == DOI and kind == "article-journal":
            registry_work({**ROLE, "source_sha256": sha}, source, z)
        else:
            with pytest.raises(ValueError):
                registry_work({**ROLE, "source_sha256": sha}, source, z)
