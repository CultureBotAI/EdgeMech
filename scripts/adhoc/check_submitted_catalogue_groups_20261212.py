"""Check an operator-selected prospective list against a dated source/predicate census.

Input is a private pinned file list of staged packets and their local queue evidence.
Emit only administrative identities, provenance hashes, and group counts. Replay the
saved one-case control before evaluating further submissions. EdgeMech #224, 2026-12-12.
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(pin):
    raw = Path(pin["path"]).read_bytes()
    require(sha(raw) == pin["sha256"], "Input hash differs")
    return raw


def member(root, name, seals):
    path = (root / name).resolve()
    require(path.is_relative_to(root) and name in seals, "Unsealed source member")
    return read({"path": path, "sha256": seals[name]})


def hashes(raw):
    pairs = [line.split("  ", 1) for line in raw.decode().splitlines()]
    result = {name: token for token, name in pairs if re.fullmatch(r"[0-9a-f]{64}", token)}
    require(len(result) == len(pairs), "Invalid or duplicate manifest entry")
    return result


def relay_cases(raw):
    records = {}
    for line in raw.decode("ascii").splitlines():
        token, message_id = line.split("\t")
        require(re.fullmatch(r"[1-9][0-9]*", token) and str(UUID(message_id)) == message_id,
                "Invalid relay case or message ID")
        ordinal = int(token)
        require(ordinal not in records, "Duplicate relay case")
        records[ordinal] = message_id
    return records


def case_row(case, header, enrolled, groups, relay):
    n = case["ordinal"]
    require(type(n) is int and n > 0, "Expected positive integer ordinal")
    seal = case["packet"]
    root = Path(seal["path"]).resolve().parent
    seals = hashes(read(seal))
    for name in case.get("nested_manifests", []):
        nested = hashes(member(root, name, seals))
        require(all(k not in seals or seals[k] == v for k, v in nested.items()), "Conflicting member")
        seals.update(nested)
    receipt = json.loads(member(root, case["identity"], seals))
    if "rows" in receipt:
        receipt, = receipt["rows"]
    require(type(receipt["ordinal"]) is int and receipt["ordinal"] == n
            and (receipt.get("eligible") is True or receipt.get("scope_disposition") == "eligible"),
            "Physical eligibility or original differs")
    occurrence, row_sha = receipt["occurrence_id"], receipt["row_sha256"]
    require(re.fullmatch(r"urn:kg-microbe:occurrence:v1:[a-f0-9]{64}", occurrence)
            and re.fullmatch(r"[0-9a-f]{64}", row_sha), "Invalid physical identity")
    raw = member(root, case["release"], seals)
    if case["release"].endswith(".json"):
        selected = json.loads(raw)
        fields = selected["release_fields"]
        require(set(fields) == set(header) and type(selected["ordinal"]) is int and selected["ordinal"] == n
                and selected["occurrence_id"] == occurrence and selected["released_row_sha256"] == row_sha,
                "Staged field projection has another identity")
        raw = ("\t".join(fields[key] for key in header) + "\n").encode()
    lines = raw.splitlines(keepends=True)
    if len(lines) == 2 and lines[0] == ("\t".join(header) + "\n").encode():
        lines = lines[1:]
    require(len(lines) == 1 and sha(lines[0]) == row_sha, "Staged release row hash differs")
    fields = dict(zip(header, lines[0].decode().removesuffix("\n").split("\t"), strict=True))
    group = groups[fields["primary_knowledge_source"], fields["predicate"]]
    require(type(group["authored"]) is int and group["authored"] == 0 and type(group["eligible"]) is int
            and group["eligible"] > 0, "Group is outside selected scope")
    for v, col in zip((str(n), occurrence, row_sha), enrolled, strict=True):
        require(v not in col, "Already present in documented census")
    intake, ack = (read(case[k]).decode() for k in ("intake", "acknowledgement"))
    if case["intake"]["path"].endswith(".json"):
        request = json.loads(intake)
        thread = case["queue_thread"]
        require(request.get("thread", thread) == thread and str(UUID(thread)) == thread,
                "Incorrect intake thread")
        match = re.fullmatch(r"Queued message ([a-f0-9-]{36}) for thread " + re.escape(thread) + r"\.",
                             ack.splitlines()[0])
        require(match and str(UUID(match[1])) == match[1],
                "Queue acknowledgement does not identify the intake thread")
        require(relay.get(n) == match[1], "Acknowledgement does not match the attributed relay case")
        text = request.get("intake", request.get("message"))
        receipt_scope = "relay_observed_case_message_id_matched_to_queue_receipt"
    else:
        require(intake == ack and "Queued follow-up inputs" in ack, "Missing combined queue readback")
        text = intake
        receipt_scope = "written_intake_with_generic_queue_display"
    require(re.search(r"(?<![0-9])" + str(n) + r"(?![0-9])", text) and seal["sha256"] in text
            and case["request_excerpt"] in text and str(n) in case["request_excerpt"],
            "Selected request and packet do not match the receipt")
    return {"ordinal": n, "occurrence_id": occurrence, "row_sha256": row_sha,
            "source": group["source"], "predicate": group["predicate"], "eligible": group["eligible"],
            "authored": group["authored"], "historical": group["historical"],
            "receipt_scope": receipt_scope, "relay_message_id": relay.get(n), "packet_sha256": seal["sha256"],
            "intake_sha256": case["intake"]["sha256"],
            "acknowledgement_sha256": case["acknowledgement"]["sha256"]}


def encoded(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def save(path, raw):
    if not path.exists():
        with TemporaryDirectory(dir=path.parent) as temp:
            stage = Path(temp) / "output"
            stage.write_bytes(raw)
            os.link(stage, path)
    require(path.read_bytes() == raw, "Saved result differs")


def run(args):
    spec = json.loads(read({"path": args.inputs, "sha256": args.sha256}))
    ledger = [v.split("\t") for v in read(spec["census"]).decode().splitlines()]
    require(type(spec["originals"]) is int and len(ledger) == spec["originals"], "Unexpected census extent")
    enrolled = [set(items) for items in list(zip(*ledger, strict=True))[:3]]
    require(len(enrolled) == 3 and all(len(col) == len(ledger) for col in enrolled), "Invalid census identities")
    table = json.loads(read(spec["groups"]))
    inputs = hashes(read(spec["group_inputs"]))
    require(inputs[spec["group_ledger_member"]] == spec["census"]["sha256"]
            and inputs[spec["group_index_member"]] == spec["citation_index_sha256"],
            "Group inputs do not bind the enrolled ledger and citation index")
    require(table["phase"] == "full" and table["census_sha256"] == spec["citation_index_sha256"],
            "Source group table belongs to another census")
    groups = {(g["source"], g["predicate"]): g for g in table["groups"]}
    require(len(groups) == len(table["groups"]), "Repeated source group")
    header = read(spec["release_header"]).decode().removesuffix("\n").split("\t")
    relay = relay_cases(read(spec["public_relay"]))
    first, *rest = spec["cases"]
    control = case_row(first, header, enrolled, groups, relay)
    pilot = encoded({"inputs_sha256": args.sha256, "case": control})
    if args.phase == "pilot":
        save(args.out / "pilot.json", pilot)
        return
    require((args.out / "pilot.json").read_bytes() == pilot, "Saved pilot differs")
    result = [control] + [case_row(c, header, enrolled, groups, relay) for c in rest]
    for k in ("ordinal", "occurrence_id", "row_sha256"):
        require(len({r[k] for r in result}) == len(result), "Repeated prospective identity")
    confirmed = [r for r in result if r["receipt_scope"] == "relay_observed_case_message_id_matched_to_queue_receipt"]
    require(set(relay) == {r["ordinal"] for r in confirmed}, "Relay cohort differs")
    codes = {(r["source"], r["predicate"]) for r in confirmed}
    save(args.out / "shortlist.json", encoded({"inputs_sha256": args.sha256, "pilot_sha256": sha(pilot),
        "confirmed_groups": len(codes), "confirmed_originals": len(confirmed),
        "confirmed_groups_excluding_subclass_predicates": sum(p != "biolink:subclass_of" for _, p in codes),
        "selected_originals": len(result), "documented_originals": len(ledger),
        "cases": sorted(result, key=lambda r: r["ordinal"])}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    run(args)
