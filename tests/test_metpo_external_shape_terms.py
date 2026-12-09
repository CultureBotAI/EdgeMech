"""Reject drift or ambiguous CMPO sources for the #376 term projection."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_metpo_external_shape_terms_20261209 as match


def test_edited_ontology_is_rejected_before_term_extraction(tmp_path):
    path = tmp_path / "omp.obo"
    path.write_text("[Term]\nid: OMP:0000072\nname: changed\n")
    with pytest.raises(ValueError, match="pinned Git blob"):
        match.obo_terms(path, "OMP", {"OMP:0000072"})


@pytest.mark.parametrize("change", ["none", "version", "member", "deprecated", "definition", "multiple",
                                    "boolean-count", "version-bytes", "term-bytes"])
def test_ebi_authority_is_bound_to_release_and_exact_class(tmp_path, monkeypatch, change):
    version = "http://www.ebi.ac.uk/cmpo/releases/2017-12-19/cmpo.owl"
    metadata = {"ontologyId": "cmpo", "config": {"versionIri": version}}
    term = {"label": "Example shape", "definition": "Synthetic description."}
    record = {"iri": "http://www.ebi.ac.uk/cmpo/CMPO_0000365", "label": term["label"],
              "ontology_name": "cmpo", "obo_id": "CMPO:0000365", "is_defining_ontology": True,
              "is_obsolete": False, "description": [term["definition"]]}
    response = {"page": {"totalElements": 1}, "_embedded": {"terms": [record]}}
    if change == "version":
        metadata["config"]["versionIri"] = "other release"
    elif change == "member":
        record["iri"] += "1"
    elif change == "deprecated":
        record["is_obsolete"] = True
    elif change == "definition":
        record["description"] = []
    elif change == "multiple":
        response["page"]["totalElements"] = 2
    elif change == "boolean-count":
        response["page"]["totalElements"] = True
    for name, data in (("version", metadata), ("term", response)):
        original = json.dumps(data).encode()
        monkeypatch.setattr(match, f"EBI_{name.upper()}_SHA256", hashlib.sha256(original).hexdigest())
        (tmp_path / f"cmpo-ebi-{name}.json").write_bytes(original + (b" " if change == f"{name}-bytes" else b""))
    if change == "none":
        assert match.check_ebi_cmpo(tmp_path, term) == {
            "version_iri": version, "version_response_sha256": match.EBI_VERSION_SHA256,
            "term_response_sha256": match.EBI_TERM_SHA256}
    else:
        with pytest.raises(ValueError, match="differs"):
            match.check_ebi_cmpo(tmp_path, term)
