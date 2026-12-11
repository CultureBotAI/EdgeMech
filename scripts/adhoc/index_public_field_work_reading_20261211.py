"""Audit dated assessor-access metadata against direct-field holdings (2026-12-11).

Inputs are a pinned binding/holdings export and a curated manifest of local public
returns, case pointers and work-specific observations. Outputs are private JSON
and TSV metadata. The single-case pilot precedes the full operator index.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Input digest mismatch: {path.name}")
    return data


def pointer(document, path):
    if not path:
        return document
    if not path.startswith("/"):
        raise ValueError(f"Not a JSON pointer: {path}")
    for component in path[1:].split("/"):
        key = component.replace("~1", "/").replace("~0", "~")
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def render_tsv(rows, headers):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, headers, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows({k: row[k] for k in headers} for row in rows)
    return buffer.getvalue().encode()


def write_once(path, data):
    # A retry can reuse a completed file. An interrupted writer must never expose a partial one.
    with tempfile.NamedTemporaryFile(dir=path.parent) as stream:
        stream.write(data)
        stream.flush()
        try:
            os.link(stream.name, path)
        except FileExistsError:
            pass
        if path.read_bytes() != data:
            raise ValueError(f"Output exists with different bytes: {path.name}")


def json_bytes(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def local_member(root, name):
    member = (root / name).resolve()
    if Path(name).is_absolute() or not member.is_relative_to(root.resolve()):
        raise ValueError("Evidence locator escapes its specified local root")
    return member


def check_observation(note, documents):
    checks = note["checks"]
    ordinal_checks = [
        check
        for check in checks
        if check["pointer"].endswith(("/ordinal", "/original"))
        and str(check.get("equals")) == str(note["ordinal"])
    ]
    if not ordinal_checks:
        raise ValueError("Missing observation ordinal check")
    if note["personal_body"] not in {
        "CONFIRMED_SELECTED_TEXT",
        "EXPLICITLY_UNREAD",
        "PRIMARY_PDF_EXPLICITLY_UNREAD",
        "UNKNOWN",
    } or note["personal_complete_abstract"] not in {
        "CONFIRMED_COMPLETE",
        "EXPLICITLY_UNREAD",
        "ZERO_CASE_WIDE",
        "UNKNOWN",
    }:
        raise ValueError("Unknown reading status")
    for check in checks:
        value = pointer(documents[check["source"]], check["pointer"])
        if set(check) == {"source", "pointer", "equals"}:
            if type(value) is not type(check["equals"]) or value != check["equals"]:
                raise ValueError("Public evidence value differs")
        elif set(check) == {"source", "pointer", "contains"} and check["contains"]:
            if not isinstance(value, str) or check["contains"] not in value:
                raise ValueError("Public evidence text differs")
        else:
            raise ValueError("Malformed evidence check")
    if note["personal_body"] == note["personal_complete_abstract"] == "UNKNOWN":
        return
    # The human interpretation is private input. Validate its two evidence links:
    # a personal extent in this case's node, and the exact work in a verified statement.
    same_case = []
    for identity in ordinal_checks:
        prefix = identity["pointer"].rsplit("/", 1)[0].removesuffix("/identity") + "/"
        same_case.extend(
            check
            for check in checks
            if check["source"] == identity["source"] and check["pointer"].startswith(prefix)
        )
    checked_fields = {check["pointer"].rsplit("/", 1)[-1] for check in same_case}
    fields_by_status = {
        "CONFIRMED_SELECTED_TEXT": {"actual_personal_access", "personal_article_bodies"},
        "PRIMARY_PDF_EXPLICITLY_UNREAD": {"limits"},
        "EXPLICITLY_UNREAD_BODY": {"personal_article_body_access", "m5_primary_article_pages_read"},
        "CONFIRMED_COMPLETE": {"personal_complete_abstracts"},
        "EXPLICITLY_UNREAD_ABSTRACT": {
            "personal_abstract_access",
            "m5_primary_abstract_or_summary_text_read",
        },
        "ZERO_CASE_WIDE": {"personal_complete_abstracts"},
    }
    for field, suffix in (("personal_body", "BODY"), ("personal_complete_abstract", "ABSTRACT")):
        status = note[field]
        if status == "EXPLICITLY_UNREAD":
            status += "_" + suffix
        if status != "UNKNOWN" and not checked_fields.intersection(fields_by_status[status]):
            raise ValueError("Missing same-case personal extent evidence")
    for check in same_case:
        value = check.get("equals")
        leaf = check["pointer"].rsplit("/", 1)[-1]
        if type(value) not in (int, bool):
            continue
        # A positive case-wide count may be for a different work. A zero rules out
        # personal reading for every work in the case.
        body = note["personal_body"]
        abstract = note["personal_complete_abstract"]
        contradiction = (
            (leaf == "personal_article_bodies" and body == "CONFIRMED_SELECTED_TEXT" and value <= 0)
            or (
                leaf == "personal_complete_abstracts"
                and abstract == "CONFIRMED_COMPLETE"
                and value <= 0
            )
            or (
                leaf == "personal_complete_abstracts"
                and abstract == "ZERO_CASE_WIDE"
                and value != 0
            )
            or (
                leaf in fields_by_status["EXPLICITLY_UNREAD_BODY"]
                and body == "EXPLICITLY_UNREAD"
                and value > 0
            )
            or (
                leaf in fields_by_status["EXPLICITLY_UNREAD_ABSTRACT"]
                and abstract == "EXPLICITLY_UNREAD"
                and value > 0
            )
        )
        if contradiction:
            raise ValueError("Reading status contradicts a checked public counter")
    literal = re.compile(r"(?<![\w./-])" + re.escape(note["doi"]) + r"(?=$|[\s,;)\]])", re.I)
    if not any(literal.search(str(check.get("equals", check.get("contains")))) for check in checks):
        raise ValueError("Missing explicit work identity in the checked evidence")


def audit(holdings, manifest, roots, selected):
    rows = [
        dict(zip(holdings["binding_columns"], entry, strict=True)) for entry in holdings["bindings"]
    ]
    if selected is not None:
        rows = [row for row in rows if row["ordinal"] == selected]
    if not rows:
        raise ValueError("No requested bindings")
    grouped = defaultdict(list)
    identities = {}
    for row in rows:
        ordinal = row["ordinal"]
        identity = (row["occurrence_id"], row["row_sha256"])
        if identities.setdefault(ordinal, identity) != identity:
            raise ValueError("One ordinal has conflicting identities")
        grouped[ordinal, row["acquisition_work_doi"]].append(row)

    documents = {}
    source_pins = {}
    annotations = {}
    contexts = defaultdict(list)
    for name, source in manifest["sources"].items():
        if selected is not None and name not in manifest["pilot_sources"]:
            continue
        data = read_checked(local_member(roots[source["root"]], source["path"]), source["sha256"])
        source_pins[name] = source
        if source["format"] == "text":
            documents[name] = data.decode()
            continue
        document = documents[name] = json.loads(data)
        if "collection" not in source:
            continue
        for index, node in enumerate(pointer(document, source["collection"])):
            ordinal = str(node.get(source["ordinal_key"]))
            if ordinal not in identities:
                continue
            if "occurrence_id" in node and node["occurrence_id"] != identities[ordinal][0]:
                raise ValueError("Public context has a conflicting occurrence")
            if source.get("row_key") and node[source["row_key"]] != identities[ordinal][1]:
                raise ValueError("Public context has a conflicting row hash")
            contexts[ordinal].append(
                {
                    "source": name,
                    "pointer": f"{source['collection']}/{index}",
                    "case_level_extent": node.get(source.get("extent_key")),
                }
            )

    for note in manifest["observations"]:
        ordinal, doi = str(note["ordinal"]), note["doi"]
        if selected is not None and selected != ordinal:
            continue
        key = ordinal, doi
        if key not in grouped or key in annotations:
            raise ValueError(f"Missing or duplicate observation key: {key}")
        check_observation(note, documents)
        for field, expected in note.get("identity", {}).items():
            if grouped[key][0][field] != expected:
                raise ValueError(f"Binding identity mismatch for {key}")
        annotations[key] = note

    works = []
    for (ordinal, doi), bindings in grouped.items():
        note = annotations.get((ordinal, doi), {})
        records = holdings["catalogue_records_by_work_doi"][doi]
        held = {
            f"{host}_body": any(
                r["kind"] in {"pdf", "fulltext"} and r["state"] == "verified_local_bytes"
                for r in records[host]
            )
            for host in ("m1", "m5")
        }
        works.append(
            {
                "ordinal": ordinal,
                "occurrence_id": identities[ordinal][0],
                "row_sha256": identities[ordinal][1],
                "doi": doi,
                "binding_count": len(bindings),
                "field_bindings": bindings,
                "personal_body": note.get("personal_body", "UNKNOWN"),
                "personal_complete_abstract": note.get("personal_complete_abstract", "UNKNOWN"),
                "assessor_extent": note.get("assessor_extent", ""),
                "other_reader": note.get("other_reader", ""),
                "work_role": note.get("work_role", ""),
                "work_evidence": note.get("checks", []),
                "case_context": contexts[ordinal],
                **held,
            }
        )
    return {
        "works": works,
        "case_count": len(identities),
        "binding_count": len(rows),
        "case_work_count": len(works),
        "distinct_dois": len({r["doi"] for r in works}),
        "body_status": dict(Counter(r["personal_body"] for r in works)),
        "held_body_unconfirmed": sum(unconfirmed(r) for r in works),
        "sources": source_pins,
        "holdings_sha256": manifest["holdings_sha256"],
        "holdings_measurements": holdings["completed_host_measurements"],
        "catalogue_records_by_work_doi": {
            doi: holdings["catalogue_records_by_work_doi"][doi] for _, doi in grouped
        },
    }


def unconfirmed(row):
    return (row["m1_body"] or row["m5_body"]) and row["personal_body"] != "CONFIRMED_SELECTED_TEXT"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--public-returns", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    manifest_bytes = args.manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    holdings_path = local_member(args.base, manifest["holdings"])
    holdings = json.loads(read_checked(holdings_path, manifest["holdings_sha256"]))
    roots = {"base": args.base, "returns": args.public_returns}
    pilot_id = str(manifest["pilot_ordinal"])
    os.umask(0o077)
    args.out.mkdir(exist_ok=True, parents=True, mode=0o700)
    pilot = audit(holdings, manifest, roots, pilot_id)
    if args.pilot:
        write_once(args.out / "pilot.json", json_bytes(pilot))
        return
    saved = args.verified_pilot.read_bytes()
    if saved != json_bytes(pilot):
        raise ValueError("Saved pilot does not replay")
    full = audit(holdings, manifest, roots, None)
    full["verified_pilot_sha256"] = digest(saved)
    full["observation_manifest_sha256"] = digest(manifest_bytes)
    matched = [r for r in full["works"] if r["ordinal"] == pilot_id]
    if matched != pilot["works"]:
        raise ValueError("Full output changed the pilot")
    headers = [
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "doi",
        "binding_count",
        "personal_body",
        "personal_complete_abstract",
        "work_role",
        "assessor_extent",
        "other_reader",
        "m1_body",
        "m5_body",
    ]
    write_once(args.out / "full.json", json_bytes(full))
    write_once(args.out / "case-work.tsv", render_tsv(full["works"], headers))
    held = [r for r in full["works"] if unconfirmed(r)]
    write_once(args.out / "held-body-unconfirmed.tsv", render_tsv(held, headers))


if __name__ == "__main__":
    main()
