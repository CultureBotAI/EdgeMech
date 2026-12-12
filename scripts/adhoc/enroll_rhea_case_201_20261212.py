"""Reconcile the Task201 public decision with the pinned Task198 census, 2026-12-12.

Private inputs are passed as paths. Outputs are M1 retrospective inputs for the
existing source/predicate and DOI coverage readers. No scientific decision is made.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        check(path.read_bytes() == data, f"Conflicting existing file: {path}")
    else:
        with path.open("xb") as stream:
            stream.write(data)
    check(path.read_bytes() == data, f"Readback failed: {path}")


def verify_manifest(path, expected_sha=None):
    data = path.read_bytes()
    if expected_sha is not None:
        check(sha(data) == expected_sha, f"Manifest differs from retained digest: {path.name}")
    for line in data.decode().splitlines():
        digest, name = line.split("  ", 1)
        check(sha((path.parent / name).read_bytes()) == digest, str(path.parent / name))


def verify_case_packet(native):
    verify_manifest(
        native / "HANDOFF.sha256",
        "a3a8e6cdceedeed9d188f06f1e540495fc2f20fb8fed1d9224d47794f38803e1",
    )
    for name in ("NEUTRAL.sha256", "OPERATOR.sha256"):
        verify_manifest(native / name)


def insert_report_line(previous, fields):
    header, *rows = previous.splitlines(keepends=True)
    new = ("\t".join(map(str, fields)) + "\n").encode()

    def by_number(row):
        return int(row.split(b"\t", 1)[0])

    check(all(by_number(row) != fields[0] for row in rows), "Duplicate report index row")
    current = sorted([*rows, new], key=by_number)
    check(header + b"".join(row for row in current if row != new) == previous, "Index continuity")
    return header + b"".join(current)


def run(root, public):
    n = 14373427
    old = root / "task198-792-m1-accounting-20261212"
    check(
        sha((old / "HANDOFF.sha256").read_bytes())
        == "ed643cafe9531d6e387c412a3cf9da785710ac9e237b85129806155abd868d47",
        "Prior accounting digest",
    )
    verify_manifest(old / "HANDOFF.sha256")
    verify_manifest(old / "PACKETS.sha256")
    for line in (old / "PACKETS.sha256").read_text().splitlines():
        verify_manifest(old / line.split("  ", 1)[1])

    witness = public.read_bytes()
    check(
        sha(witness) == "aa0277acc8e4965ead10af74ba6d4c5cc66ddb0d2c808a27ceca88c6ce20a4cc",
        "Public decision digest",
    )
    case = json.loads(witness)["case14373427"]
    decision = case["root_disposition"]
    runtime = case["public_evidence"]["runtime"]["selected_public_metadata"]
    source = case["public_evidence"]["source"]["selected_public_metadata"]
    check(
        case["original"] == n
        and decision["status"] == "ORDINARY_COMPLETION_ACCEPTED"
        and decision["completed_source_runtime_evidence"],
        "Public case",
    )
    check(
        runtime["terminal"]["root_outer_exit_code"] == 0
        and runtime["counts"]["axes"] == 6
        and runtime["counts"]["nonempty_details"] == 19,
        "Runtime contract",
    )
    check(
        source["ordinary_completion_observed"] and runtime["ordinary_completion_observed"],
        "Independent disposition",
    )

    native = root / "rhea-ec-cross-reference-14373427-20261212"
    verify_case_packet(native)
    census = root / "task201-census-302-20261212"
    previous = root / "task198-census-301-20261212/handoff"
    handoff = census / "handoff"
    pilot = (census / "physical-pilot.json").read_bytes()
    check(
        pilot == (native / "operator/physical-pilot.json").read_bytes(),
        "One-original physical replay",
    )
    (identity,) = json.loads(pilot)["rows"]
    check(
        identity["ordinal"] == n and identity["eligible"] and not identity["historical_overlap"],
        "Pilot identity",
    )
    release = (native / "neutral/RELEASE.tsv").read_bytes()
    check(
        sha(release.splitlines(keepends=True)[1]) == identity["row_sha256"], "Complete release row"
    )
    (row,) = csv.DictReader(io.StringIO(release.decode()), delimiter="\t")
    check(
        (row["primary_knowledge_source"], row["predicate"], row["publications"])
        == ("infores:rhea", "biolink:close_match", ""),
        "Selected release fields",
    )
    exact = insert_original((previous / "exact-792.tsv").read_bytes(), identity, 792, b"authored")
    authored = insert_original((previous / "authored-301.tsv").read_bytes(), identity, 301)
    check_authored_projection(exact, authored)
    for data, name, old_name in (
        (exact, "exact-793.tsv", "exact-792.tsv"),
        (authored, "authored-302.tsv", "authored-301.tsv"),
    ):
        check(
            b"".join(
                line
                for line in data.splitlines(keepends=True)
                if not line.startswith(b"14373427\t")
            )
            == (previous / old_name).read_bytes(),
            "Predecessor census continuity",
        )
        write(handoff / name, data)
    write(handoff / "release-source.tsv", release)
    write(handoff / "PUBLIC-TASK201-RETURN.json", witness)
    write(
        handoff / "added-one.tsv",
        (f"{n}\t{identity['occurrence_id']}\t{identity['row_sha256']}\tinfores:rhea\n").encode(),
    )

    old_source = root / "task198-citation-attachment-301-20261212"
    sources = root / "task201-citation-attachment-302-20261212"
    report_path = sources / f"lookups/case-{n}.json"
    report = report_path.read_bytes()
    check(
        report == (native / "operator/CITATION-LOOKUP.json").read_bytes(),
        "Single-original citation replay",
    )
    lookup = json.loads(report)
    check(
        all(lookup[k] == identity[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
        "Citation identity",
    )
    check(
        lookup["record_resolution"] == "no_explicit_locator"
        and lookup["strains"]
        == lookup["release_locators"]
        == lookup["unresolved_release_inputs"]
        == [],
        "BacDive release lookup",
    )
    entry = {k: identity[k] for k in ("ordinal", "occurrence_id", "row_sha256")}
    entry.update(
        primary_knowledge_source="infores:rhea",
        census_role="authored",
        historical_task=201,
        report_group="task201_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=str(report_path.relative_to(root)),
        report_sha256=sha(report),
        record_resolution=lookup["record_resolution"],
        raw_mention_incidences={},
        release_literal_identifiers=[],
        distinct_normalized_keys_by_role={},
        distinct_normalized_keys=[],
    )
    note = dict(
        entry=entry,
        ordinal=n,
        public_final_sha256=sha(witness),
        root_disposition=decision,
        source_extent_by_reader={"M5_assessor": runtime["source_delivery"]},
        independent_dispositions={
            s: case["public_evidence"][s]["receipt"] for s in ("source", "runtime")
        },
        source_limits=source["source_access_limits"],
        runtime_limits=runtime["operational_exception"],
        citation_roles="Nine reaction-record PMID pointers in each of two versions; article attribution to this specific mapping is unestablished.",
        new_field_bindings=0,
        scientific_reviews_added_by_index=0,
    )
    write(sources / "SOURCE-ROLES.json", note)
    index = json.loads((old_source / "index-792.json").read_bytes())
    prior = index["originals"]
    check(len(prior) == 792 and not any(r["ordinal"] == n for r in prior), "Prior case enrollment")
    entries = sorted(prior + [entry], key=lambda r: r["ordinal"])
    for r in entries:
        check(
            sha((root / r["report_path"]).read_bytes()) == r["report_sha256"],
            f"Report {r['ordinal']}",
        )
    input_pins = {
        str(p.relative_to(root)): sha(p.read_bytes())
        for p in (
            old_source / "HANDOFF.sha256",
            old_source / "index-792.json",
            previous / "exact-792.tsv",
            previous / "authored-301.tsv",
            report_path,
            handoff / "PUBLIC-TASK201-RETURN.json",
        )
    }
    write(sources / "INPUT-MANIFEST.json", input_pins)
    index.update(
        originals=entries,
        additions=[note],
        input_manifest_sha256=sha((sources / "INPUT-MANIFEST.json").read_bytes()),
    )
    index["all_793"] = index.pop("all_792")
    index["authored_302"] = index.pop("authored_301")
    write(sources / "index-793.json", index)
    for source_name, target_name, fields in (
        (
            "index-792.tsv",
            "index-793.tsv",
            [
                entry[k]
                for k in (
                    "ordinal",
                    "occurrence_id",
                    "row_sha256",
                    "primary_knowledge_source",
                    "census_role",
                    "report_group",
                    "record_resolution",
                    "report_path",
                    "report_sha256",
                )
            ],
        ),
        (
            "case-index-301.tsv",
            "case-index-302.tsv",
            [
                n,
                entry["occurrence_id"],
                entry["row_sha256"],
                "B",
                entry["report_path"],
                entry["report_sha256"],
            ],
        ),
    ):
        write(
            sources / target_name,
            insert_report_line((old_source / source_name).read_bytes(), fields),
        )
    for name in ("case-to-work.tsv", "direct-counts.tsv"):
        write(sources / name, (old_source / name).read_bytes())
    write(
        sources / "reports-793.sha256",
        "".join(f"{r['report_sha256']}  {r['report_path']}\n" for r in entries).encode(),
    )
    write(
        sources / "resolved-302-relative.sha256",
        "".join(
            f"{r['report_sha256']}  ../{r['report_path']}\n"
            for r in entries
            if r["census_role"].startswith("authored")
        ).encode(),
    )

    schedule = root / "pr410-task201-scheduling-318-20261212"
    prior_schedule = root / "pr410-task198-scheduling-317-20261212"

    def as_column(values):
        return "".join(f"{v}\n" for v in sorted(values)).encode()

    intrinsic = {int(s) for s in (prior_schedule / "intrinsic-475.txt").read_text().splitlines()}
    skips = {int(s) for s in (prior_schedule / "skip-ordinals.txt").read_text().splitlines()}
    check(
        len(intrinsic) == 475
        and len(skips) == 317
        and not (intrinsic & skips)
        and n not in (intrinsic | skips),
        "Prior exclusions",
    )
    enrolled = {int(s.split(b"\t")[0]) for s in exact.splitlines()}
    check(intrinsic | skips | {n} == enrolled and len(enrolled) == 793, "Dated exclusions")
    write(schedule / "intrinsic-475.txt", as_column(intrinsic))
    write(schedule / "skip-ordinals.txt", as_column(skips | {n}))
    write(schedule / "exclusions-793.txt", as_column(enrolled))
    write(
        schedule / "four-standing-hold-identities.tsv",
        (prior_schedule / "four-standing-hold-identities.tsv").read_bytes(),
    )

    out = root / "doi-census-coverage-793-journal-v10-20261212"
    snapshot = json.loads(
        (root / "doi-census-coverage-792-journal-v10-20261212/snapshot.json").read_bytes()
    )
    snapshot.update(originals=793, authored=302)
    for key, path in (
        ("cases", sources / "index-793.json"),
        ("physical", handoff / "exact-793.tsv"),
        ("bindings", sources / "case-to-work.tsv"),
    ):
        snapshot["inputs"][key] = [str(path.relative_to(root)), sha(path.read_bytes())]
    write(out / "snapshot.json", snapshot)


def seal(root, folder, files, name="HANDOFF.sha256"):
    lines = [f"{sha((folder / path).read_bytes())}  {path}\n" for path in files]
    write(folder / name, "".join(lines).encode())
    verify_manifest(folder / name)


def verify_retrospective_counts(previous, current):
    """The new authored original has one group and no prior historical or public role."""
    check(len(current["groups"]) == len(previous["groups"]) == 229, "Group count")
    changes = [
        {"prior": a, "current": b} for a, b in zip(previous["groups"], current["groups"]) if a != b
    ]
    check(len(changes) == 1, "Only the Rhea group changes")
    prior = changes[0]["prior"]
    check(
        (prior["source"], prior["predicate"]) == ("infores:rhea", "biolink:close_match"),
        "Unexpected changed group",
    )
    for before, after in ((prior, changes[0]["current"]), (previous["totals"], current["totals"])):
        expected = {
            **before,
            "authored": before["authored"] + 1,
            "documented_or_reported": before["documented_or_reported"] + 1,
            "outside_documented_or_reported": before["outside_documented_or_reported"] - 1,
        }
        check(
            after == expected and all(type(after[k]) is type(v) for k, v in before.items()),
            "Single-original coverage delta",
        )
    return changes


def finish(root):
    """Read back the independent coverage replays and seal only named packet members."""
    census = root / "task201-census-302-20261212"
    citations = root / "task201-citation-attachment-302-20261212"
    schedule = root / "pr410-task201-scheduling-318-20261212"
    groups = root / "source-predicate-coverage-793-20261212"
    prior_groups = root / "source-predicate-coverage-792-20261212"
    doi = root / "doi-census-coverage-793-journal-v10-20261212"
    prior_doi = root / "doi-census-coverage-792-journal-v10-20261212"
    combined = root / "task201-793-m1-accounting-20261212"
    full = json.loads((groups / "full.json").read_bytes())
    old = json.loads((prior_groups / "full.json").read_bytes())
    changes = verify_retrospective_counts(old, full)
    write(groups / "changed-groups.json", changes)
    gzip_path = "verified/doi-case-coverage.tsv.gz"
    compressed = (doi / gzip_path).read_bytes()
    check(compressed == (prior_doi / gzip_path).read_bytes(), "DOI replay differs from predecessor")
    table = gzip.decompress(compressed).splitlines()
    check(len(table) == 85134 and len(table[0].split(b"\t")) == 27, "DOI dimensions")
    endpoints = json.loads((doi / "endpoint-inventory.json").read_bytes())
    old_endpoints = json.loads((prior_doi / "endpoint-inventory.json").read_bytes())
    check(
        endpoints["rows"] == old_endpoints["rows"] and endpoints["originals_examined"] == 793,
        "Endpoint inventory",
    )
    case = json.loads((census / "handoff/PUBLIC-TASK201-RETURN.json").read_bytes())["case14373427"]
    native = case["public_evidence"]["runtime"]["selected_public_metadata"]
    prior_summary = json.loads(
        (root / "task198-792-m1-accounting-20261212/summary.json").read_bytes()
    )
    summary = dict(
        task=201,
        ordinary_original=14373427,
        m1_census=full["totals"],
        physical_predecessor=792,
        authored_predecessor=301,
        authored_groups=sum(r["authored"] > 0 for r in full["groups"]),
        groups=len(full["groups"]),
        changed_groups=changes,
        fully_documented_groups=sum(
            r["outside_documented_or_reported"] == 0 for r in full["groups"]
        ),
        scheduling={"intrinsic": 475, "supplemental": 318, "dated_total": 793},
        acceptance=case["root_disposition"],
        assessor_extent=native["source_delivery"],
        native_chronology=native["chronology"],
        runtime_qualification=native["operational_exception"],
        independent_receipts={
            kind: case["public_evidence"][kind]["receipt"] for kind in ("source", "runtime")
        },
        direct_field_counts={
            k: v
            for k, v in prior_summary["sources"].items()
            if k.startswith(("authored_", "documented_minimum_"))
        },
        doi_keys=len(table) - 1,
        standard_linked_keys=endpoints["standard_linked_work_keys"],
        endpoint_union_linked_keys=endpoints["standard_or_endpoint_linked_work_keys_on_roster"],
        doi_table_sha256=sha(compressed),
        changed_doi_rows=0,
        new_field_bindings=0,
        new_doi_assignments=0,
        case_science_added_by_accounting=0,
        m5_submission=False,
    )
    write(combined / "summary.json", summary)
    packets = {
        census: [
            "physical-pilot.json",
            "handoff/PUBLIC-TASK201-RETURN.json",
            "handoff/release-source.tsv",
            "handoff/added-one.tsv",
            "handoff/exact-793.tsv",
            "handoff/authored-302.tsv",
        ],
        citations: [
            "SOURCE-ROLES.json",
            "INPUT-MANIFEST.json",
            "lookups/case-14373427.json",
            "index-793.json",
            "index-793.tsv",
            "case-index-302.tsv",
            "reports-793.sha256",
            "resolved-302-relative.sha256",
            "case-to-work.tsv",
            "direct-counts.tsv",
        ],
        schedule: [
            "intrinsic-475.txt",
            "skip-ordinals.txt",
            "exclusions-793.txt",
            "four-standing-hold-identities.tsv",
            "prior-14373427.json",
            "updated-14373427.json",
        ],
        groups: ["pilot.json", "full.json", "changed-groups.json"],
        doi: [
            "snapshot.json",
            "verified/pilot.tsv",
            "verified/doi-case-coverage.tsv.gz",
            "verified/summary.json",
            "endpoint-pilot.json",
            "endpoint-inventory.json",
        ],
    }
    for folder, names in packets.items():
        seal(root, folder, names)
    seal(root, combined, [f"../{p.name}/HANDOFF.sha256" for p in packets], "PACKETS.sha256")
    seal(root, combined, ["READBACK.md", "summary.json", "PACKETS.sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("public", type=Path)
    parser.add_argument(
        "--seal",
        action="store_true",
        help="Verify completed coverage replays and seal the named files",
    )
    args = parser.parse_args()
    run(args.root.resolve(strict=True), args.public)
    if args.seal:
        finish(args.root.resolve(strict=True))
