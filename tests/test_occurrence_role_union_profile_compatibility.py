"""Additional synthetic legacy-default/import and environment contrasts."""

import pytest
import test_m5_review_authoring_v4 as authorcase
import test_occurrence_review_v4 as v4case
import test_occurrence_role_union_profile_candidate as candidate
import test_scientific_review_binding_20261201 as packagecase
from kg_microbe_reviews import ReviewError

from edgemech import authority_role_union_witness_composition as union
from edgemech import occurrence_review_v3 as v3

case, mixed, categorical = candidate.case, candidate.mixed, candidate.categorical
binding_module, author = candidate.binding_module, candidate.author


def test_legacy_pending_author_and_external_binding_remain_positive(
    categorical, binding_module, author, monkeypatch
):
    inspected = v4case.inspected.__wrapped__(categorical)
    package = packagecase.package.__wrapped__(binding_module, inspected, monkeypatch)
    authored = authorcase.authored.__wrapped__(package, author)
    authorcase.test_separate_caller_can_validate_whole_pending_draft(authored)
    assert authored["review"]["skill"] == binding_module.local.adapter.PROFILE
    assert all(p["kind"] != v3.UNION_ROLE_STRUCTURED for p in authored["sidecar"]["proofs"])


def test_default_runtime_never_imports_union_or_falls_back(monkeypatch):
    original = v3.runtime_manifest()

    def unavailable():
        raise ReviewError("synthetic unavailable union implementation")

    monkeypatch.setattr(v3, "_union_composition", unavailable)
    assert v3.runtime_manifest() == original
    with pytest.raises(ReviewError, match="unavailable"):
        v3.runtime_manifest(review_profile=v3.UNION_PROFILE)


def test_union_interpreter_mismatch_refuses(monkeypatch):
    runtime = union.runtime_manifest()
    runtime["interpreter"]["synthetic_changed_interpreter"] = True
    monkeypatch.setattr(union, "runtime_manifest", lambda: runtime)
    with pytest.raises(ReviewError, match="environment"):
        v3.runtime_manifest(review_profile=v3.UNION_PROFILE)
