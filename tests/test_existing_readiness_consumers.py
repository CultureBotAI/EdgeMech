"""Current and declared invocation consumers; synthetic offline fixtures only.

Issues220/228. A persistence receipt cannot grant a child/provider capability.
The operation fixture makes one real synthetic canonical pair, never a live save.
"""
from __future__ import annotations

import copy
import json

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_existing_worker_readiness import finish, invoke, terminal
from test_existing_worker_readiness import operation as operation
from test_m5_review_worker import production_worker as production_worker
from test_m5_review_worker import reviewer_args
from test_m5_review_worker import worker as worker
from test_m5_scientific_invocation import contract as contract
from test_m5_scientific_invocation import invocation
from test_occurrence_review import case as case


def complete(operation):
    e, module, args, controls, _, _, config, _, _ = operation
    invoke(operation)
    terminal(operation)
    replay = finish(operation)
    path = args.workdir / config["output"] / "readiness-receipt.json"
    return e, module, args, controls, config, path, replay


def test_current_receipt_requires_exact_package_opt_in_without_new_commands(operation):
    e, module, args, controls, config, path, replay = complete(operation)
    environment = module.child_environment(args.workdir)
    before = list(controls["production_commands"])
    with pytest.raises(ValueError, match="does not establish a child/provider"):
        module.verify_receipt(path, config["runtime"], args.workdir, environment)
    with pytest.raises(ValueError, match="does not establish a child/provider"):
        module.verify_receipt(path, config["runtime"], args.workdir, environment,
                              reviewer_package=args.package_manifest)
    actual = module.verify_receipt(path, config["runtime"], args.workdir, environment,
                                   reviewer_package=args.package_manifest,
                                   allow_existing_persistence=True)
    assert actual == replay and actual["scope"] == e.SCOPE
    assert controls["production_commands"] == before


def test_existing_persistence_alone_never_launches_child_or_allocates_output(operation):
    _, module, args, controls, _, path, _ = complete(operation)
    reviewer_args(args)
    args.canary_receipt = path
    with pytest.raises(ValueError, match="separate measured operational receipt"):
        module.launch(args)
    assert controls["calls"] == 0 and not args.output_root.exists()


def test_two_scoped_receipts_replay_before_and_after_synthetic_child(operation):
    _, module, args, controls, _, path, _ = complete(operation)
    original_commands = list(controls["production_commands"])
    # This is the existing test fixture's simulated child/bootstrap, explicitly
    # separate from the real synthetic canonical SAVE/CHECK operation above.
    args.production_review = args.production_packet = args.production_proofs = None
    package = args.package_manifest
    args.package_manifest = None
    assert module.launch(args) == 0
    operational = args.output_root / "canary-receipt.json"
    args.package_manifest = package
    reviewer_args(args)
    args.canary_receipt, args.operational_receipt = path, operational
    assert module.launch(args) == 0
    state = json.loads((args.output_root / "metadata.json").read_bytes())
    assert state["status"] == "completed"
    assert state["canary"] == state["ending_replay"]
    assert state["operational_canary"]["sha256"] == state["ending_operational_replay"]["sha256"]
    assert state["operational_canary"]["production_replay"] is None
    assert controls["calls"] == 2
    assert controls["production_commands"] == original_commands


@pytest.fixture
def versioned(contract):
    root, _, _, value, kwargs, put = contract
    import existing_worker_readiness_20261129 as existing
    import run_m5_review_worker_20261116 as maintained

    # validate checks coherence; actual receipt replay is separately covered above.
    put("production/receipt.json", {"schema": existing.SCHEMA, "scope": existing.SCOPE,
                                    "child_launch_measured": False,
                                    "provider_access_measured": False})
    put(".temp/operational.json", {"schema": maintained.SCHEMA, "scope": maintained.SCOPE})
    value["schema"] = invocation.EXISTING_SCHEMA
    value["production_receipt"] = invocation.pin(root, "production/receipt.json")
    value["readiness_contract"] = {
        "production_schema": existing.SCHEMA, "execution_mode": existing.MODE,
        "operational_receipt": invocation.pin(root, ".temp/operational.json")}
    put("invocation.json", value)
    kwargs["operational_receipt"] = root / ".temp/operational.json"
    return contract


def test_v2_generated_prompt_and_reserved_marker_preserve_both_receipt_pins(versioned):
    root, _, _, value, kwargs, _ = versioned
    before = kwargs["prompt"].read_bytes()
    checked = invocation.validate(root, "invocation.json", **kwargs)
    invocation.reserve(root, "invocation.json")
    assert invocation.validate(root, "invocation.json", **kwargs, fresh=False) == checked
    assert kwargs["prompt"].read_bytes() == before
    marker = json.loads((kwargs["output"].parent / "invocation.json").read_bytes())
    assert marker["schema"] == invocation.EXISTING_SCHEMA
    assert value["readiness_contract"]["operational_receipt"]["path"].startswith(".temp/")


@pytest.mark.parametrize("damage,error", [
    ("missing_operational_argument", "separate measured operational receipt"),
    ("changed_operational_bytes", "Declared operational receipt changed"),
    ("rehash_wrong_operational_scope", "unmeasured capability"),
    ("claim_child_measured", "unmeasured capability"),
    ("unknown_schema", "Unknown scientific invocation schema"),
    ("drop_declaration", "Invalid declared existing-worker"),
    ("add_declaration_field", "Invalid declared existing-worker"),
    ("relabel_as_v1", "Invalid scientific invocation contract"),
])
def test_v2_missing_substituted_or_unknown_capabilities_fail(versioned, damage, error):
    root, _, _, value, kwargs, put = versioned
    if damage == "missing_operational_argument":
        kwargs.pop("operational_receipt")
    elif damage == "changed_operational_bytes":
        put(".temp/operational.json", {"fabricated": True})
    elif damage == "rehash_wrong_operational_scope":
        doc = invocation.rounds.read(root, ".temp/operational.json")
        doc["scope"] = "same_clone_existing_worker_save_check_only"
        put(".temp/operational.json", doc)
        value["readiness_contract"]["operational_receipt"] = invocation.pin(root, ".temp/operational.json")
    elif damage == "claim_child_measured":
        doc = invocation.rounds.read(root, "production/receipt.json")
        doc["child_launch_measured"] = True
        put("production/receipt.json", doc)
        value["production_receipt"] = invocation.pin(root, "production/receipt.json")
    elif damage == "unknown_schema":
        value["schema"] = "edgemech-scientific-invocation/v999"
    elif damage == "drop_declaration":
        value.pop("readiness_contract")
    elif damage == "add_declaration_field":
        value["readiness_contract"]["approved"] = True
    elif damage == "relabel_as_v1":
        value["schema"] = invocation.SCHEMA
    put("invocation.json", value)
    with pytest.raises(ValueError, match=error):
        invocation.validate(root, "invocation.json", **kwargs)
    assert not kwargs["output"].parent.exists()


def test_v1_rejects_undeclared_separate_operational_input(contract):
    root, _, _, _, kwargs, _ = contract
    with pytest.raises(ValueError, match="requires invocation v2"):
        invocation.validate(root, "invocation.json", **kwargs,
                            operational_receipt=root / ".temp/unused.json")


def test_current_new_receipt_rejects_runtime_package_and_scope_drift(operation):
    e, module, args, _, config, path, _ = complete(operation)
    environment = module.child_environment(args.workdir)
    kwargs = {"reviewer_package": args.package_manifest, "allow_existing_persistence": True}
    runtime = copy.deepcopy(config["runtime"])
    runtime["git_head"] = "f" * 40
    with pytest.raises(ValueError, match="another runtime or clone"):
        module.verify_receipt(path, runtime, args.workdir, environment, **kwargs)
    (args.workdir / "other-manifest.json").write_text("{}\n")
    with pytest.raises(ValueError, match="Current package differs"):
        module.verify_receipt(path, config["runtime"], args.workdir, environment,
                              **{**kwargs, "reviewer_package": "other-manifest.json"})
    doc = json.loads(path.read_bytes())
    doc["provider_access_measured"] = True
    path.write_bytes(e.encoded(doc))
    with pytest.raises(ValueError, match="malformed existing-worker readiness receipt"):
        module.verify_receipt(path, config["runtime"], args.workdir, environment, **kwargs)
