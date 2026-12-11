"""Exercise the separately attributed public completion format with synthetic returns."""

import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from enroll_one_public_ordinary_20261211 import source_owner_completion  # noqa: E402


@pytest.fixture
def bundle():
    row = {"ordinal": 5, "occurrence_id": "synthetic-row", "row_sha256": "1" * 64}
    pins = {
        name: {"bytes": 10, "sha256": char * 64}
        for name, char in zip(
            ("ASSESSMENT.json", "COMPLETION.json", "NATIVE-FINAL.md"), "234", strict=True
        )
    }

    def receipt(name, value):
        return {"path": "/test/" + name, "sha256": value * 64, "bytes": 12}

    runtime = receipt("runtime", "5")
    start, finish, observed = (f"2000-01-01T00:00:0{n}Z" for n in range(3))
    zero = dict.fromkeys(("scientific", "formal", "calibration", "production"), 0)
    report = {
        "task": 9,
        "original": 5,
        "classification": "PUBLIC_FINITE_SOURCE_ARTIFACT_COMPLETION_NO_RATINGS",
        "disposition": "PASS_BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE",
        "public_boundary": {"ratings_included": False, "private_scientific_prose_included": False},
        "contract": {
            "categorical_axes": 6,
            "required_nonempty_details": 19,
            "allowed_categories_checked": True,
            "saved_category_detail_readback_matches": True,
        },
        "credits": zero,
        "actual_source_access": {"article_or_abstract_contents_read": 0, "image_payloads": 0},
        "times": {
            "exact_outer_exit_utc": None,
            "actual_native_completion_utc_attributed_to_independent_runtime": finish,
            "saved_completion_measurement_utc": finish,
        },
        "artifacts": [{"file": name, **pin} for name, pin in pins.items()],
        "recorded_at_utc": observed,
        "independent_runtime_receipt": {"file": "runtime", "bytes": 12, "sha256": "5" * 64},
    }
    case = {
        "ordinal": 5,
        "scope_count": 1,
        "six_axis_count": 6,
        "required_detail_count": 19,
        "identity": {
            "row_number": "5",
            "occurrence_id": row["occurrence_id"],
            "row_sha256": row["row_sha256"],
            "physical_sha": row["row_sha256"],
            "bytes": "17",
        },
        "status": "SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS",
        "cumulative_totals": "NOT_RECOMPUTED",
        "actual_reader_extent": {"publication_content_access": False, "images_viewed": 0},
        "scientific_approval": False,
        "credits_added": {**zero, "quoted_words": 0},
        "outer": {
            "exit_code": 0,
            "root_receipt_sha256": "8" * 64,
            "invocation_count_as_attributed": 1,
            "exact_exit_utc": "UNKNOWN",
            "pinned_receipt_observed_utc": observed,
        },
        "actual_start_utc": start,
        "saved_completion_utc": finish,
        "native_completion_utc": finish,
        "runtime_independent": runtime,
        "source_independent": receipt("source", "6"),
        "source_owner_public_readback": report,
        "output_pins": pins,
    }
    owner = {
        "visibility": "PUBLIC",
        "task": 9,
        "recorded_utc": observed,
        "case": case,
        "state": "ORDINARY_CASE_COMPLETED_AND_TWO_OPERATOR_REGISTRATIONS_RECEIVED",
        "root_acceptance_receipt": receipt("root", "7"),
        "preservation": {
            "additional_cases_or_comparators_assigned": 0,
            "global_accounting_rerun": False,
        },
    }
    install_registrations(owner, 2, "TWO")
    return owner, row


def install_registrations(owner, count, label):
    def receipt(name):
        return {"path": "/test/" + name, "bytes": 8, "sha256": sha256(name.encode()).hexdigest()}

    section = {
        "status": f"{label}_REGISTRATIONS_AND_SAME_OWNER_READBACKS_COMPLETE",
        "coordinator_readback": receipt("joined-ROOT-ACCEPTANCE-01.json"),
    }
    receipts = [section["coordinator_readback"]]
    for index in range(count):
        pair = {
            "registration": receipt(f"item-{index}-UPTAKE-01.json"),
            "owner_readback": receipt(f"item-{index}-OWNER-READBACK-01.json"),
        }
        section[f"item{index}"] = pair
        receipts.extend(pair.values())
    owner["inventory_registration"] = section
    owner["public_receipts"] = {Path(r["path"]).name: deepcopy(r) for r in receipts}
    owner["state"] = f"ORDINARY_CASE_COMPLETED_AND_{label}_OPERATOR_REGISTRATIONS_RECEIVED"


def test_three_administrative_receipts_still_enroll_one_original(bundle):
    owner, row = bundle
    install_registrations(owner, 3, "THREE")
    assert source_owner_completion(owner, 9, row)["ordinary_evidence"]["ordinal"] == 5


@pytest.fixture
def indexed_return(bundle):
    owner, row = bundle
    install_registrations(owner, 4, "FOUR")
    section = owner["inventory_registration"]
    pairs = {key: section.pop(key) for key in list(section) if key.startswith("item")}
    section["items"] = pairs
    section["owner"] = "registrar"
    section["actual_registration_details"] = {
        "artifacts": [deepcopy(r) for pair in pairs.values() for r in pair.values()],
        "formal_credit": 0,
        "new_acquisitions": 0,
        "scheduler_mutation": False,
        "visibility": "PUBLIC",
        "owner": "registrar",
        "task": 9,
    }
    del owner["public_receipts"]["joined-ROOT-ACCEPTANCE-01.json"]
    case = owner["case"]
    case["identity"] = {k: row[k] for k in ("occurrence_id", "row_sha256")}
    outer = case["outer"]
    outer["root_receipt_recorded_utc"] = outer.pop("pinned_receipt_observed_utc")
    report = case["source_owner_public_readback"]
    report["contract"]["saved_category_readback_matches"] = report["contract"].pop(
        "saved_category_detail_readback_matches"
    )
    report["actual_source_access"] = {
        "abstract_characters_read": 0,
        "article_pages_read": 0,
        "tables_read": 0,
        "image_payloads": 0,
    }
    case["actual_reader_extent"].update(abstract_characters=0, article_pages=0, tables=0)
    return owner, row


def test_indexed_source_owner(indexed_return):
    owner, row = indexed_return
    assert source_owner_completion(owner, 9, row, indexed=True)["physical_identity"] == row


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("case", "identity", "row_number"), "99"),
        (("case", "actual_reader_extent", "tables"), 1),
        (("case", "actual_reader_extent", "abstract_characters"), False),
        (
            ("case", "source_owner_public_readback", "actual_source_access", "article_pages_read"),
            1.0,
        ),
        (
            ("case", "source_owner_public_readback", "contract", "saved_category_readback_matches"),
            False,
        ),
        (("case", "outer", "pinned_receipt_observed_utc"), "2000-01-01T00:00:01Z"),
        (("inventory_registration", "actual_registration_details", "owner"), "other"),
        (("inventory_registration", "actual_registration_details", "artifacts", 0, "bytes"), 8.0),
        (
            ("inventory_registration", "actual_registration_details", "artifacts", 0, "sha256"),
            "a" * 64,
        ),
        (("inventory_registration", "coordinator_readback", "sha256"), "bad"),
        (("inventory_registration", "items", "extra"), {}),
    ],
)
def test_refuses_conflicting_indexed_values(indexed_return, path, value):
    owner, row = indexed_return
    target = owner
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError):
        source_owner_completion(owner, 9, row, indexed=True)


@pytest.mark.parametrize(
    "changed",
    [
        "count",
        "indexed_size",
        "role",
        "swapped",
        "unlisted",
        "activity",
        "scheduler",
        "missing_pair_member",
        "other_case",
    ],
)
def test_admin_receipt_closure(bundle, changed):
    owner, row = bundle
    install_registrations(owner, 3, "THREE")
    section = owner["inventory_registration"]
    if changed == "count":
        del section["item2"]
    elif changed == "indexed_size":
        owner["public_receipts"]["item-2-UPTAKE-01.json"]["bytes"] = 8.0
    elif changed == "role":
        section["item2"]["owner_readback"] = section["item2"]["registration"]
    elif changed == "missing_pair_member":
        del section["item2"]["registration"]
    elif changed == "swapped":
        a, b = section["item2"], section["item1"]
        a["owner_readback"], b["owner_readback"] = b["owner_readback"], a["owner_readback"]
    elif changed == "unlisted":
        owner["public_receipts"]["omitted-UPTAKE-01.json"] = section["item2"]["registration"]
    elif changed == "activity":
        section["new_reviews_from_inventories"] = 1
    elif changed == "scheduler":
        section["scheduler_mutation"] = 0
    else:
        r = owner["case"]["source_independent"]
        section["item2"]["registration"] = r
        owner["public_receipts"][Path(r["path"]).name] = r
    with pytest.raises(ValueError):
        source_owner_completion(owner, 9, row)


def test_public_four_pin_record_and_separate_extent(bundle):
    owner, row = bundle
    details = source_owner_completion(owner, 9, row)
    assert details["physical_identity"] == row
    evidence = details["ordinary_evidence"]
    assert evidence["native_final_sha256"] == "4" * 64
    assert evidence["independent_native_linkage_sha256"] == "5" * 64
    assert evidence["source_extent"] == {"publication_content_access": False, "images_viewed": 0}


def test_nonzero_extent_must_be_independently_confirmed(bundle):
    owner, row = bundle
    case = owner["case"]
    case["actual_reader_extent"] = {"publication_content_access": True, "images_viewed": 2}
    case["source_owner_public_readback"]["actual_source_access"] = {
        "article_or_abstract_contents_read": 1,
        "image_payloads": 2,
    }
    assert (
        source_owner_completion(owner, 9, row)["ordinary_evidence"]["source_extent"][
            "images_viewed"
        ]
        == 2
    )


def test_missing_outer_observation_digest(bundle):
    owner, row = bundle
    del owner["case"]["outer"]["root_receipt_sha256"]
    with pytest.raises(ValueError):
        source_owner_completion(owner, 9, row)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("task",), 9.0),
        (("case", "ordinal"), 5.0),
        (("case", "identity", "row_number"), "05"),
        (("case", "identity", "physical_sha"), "f" * 64),
        (("case", "scope_count"), 2),
        (("case", "source_owner_public_readback", "original"), 6),
        (("case", "source_owner_public_readback", "contract", "required_nonempty_details"), 18),
        (("case", "source_owner_public_readback", "public_boundary", "ratings_included"), True),
        (("case", "source_owner_public_readback", "times", "exact_outer_exit_utc"), "measured"),
        (("case", "source_owner_public_readback", "independent_runtime_receipt", "file"), "other"),
        (("case", "source_owner_public_readback", "independent_runtime_receipt", "bytes"), 12.0),
        (("case", "source_owner_public_readback", "artifacts", 0, "bytes"), 10.0),
        (("case", "output_pins", "ASSESSMENT.json", "sha256"), "f" * 64),
        (("case", "outer", "exit_code"), False),
        (("case", "outer", "root_receipt_sha256"), "truncated"),
        (("case", "actual_reader_extent", "publication_content_access"), True),
        (("case", "actual_reader_extent", "images_viewed"), 1),
        (("case", "actual_reader_extent", "images_viewed"), False),
        (("case", "source_owner_public_readback", "actual_source_access", "image_payloads"), 1),
        (
            (
                "case",
                "source_owner_public_readback",
                "actual_source_access",
                "article_or_abstract_contents_read",
            ),
            1,
        ),
        (
            (
                "case",
                "source_owner_public_readback",
                "actual_source_access",
                "article_or_abstract_contents_read",
            ),
            False,
        ),
        (("case", "scientific_approval"), True),
        (("case", "credits_added", "formal"), 1),
    ],
)
def test_refuses_unmatched_or_conflated_sources(bundle, path, value):
    owner, row = bundle
    target = owner
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError):
        source_owner_completion(owner, 9, row)
