"""Append a finite group of earlier public completions to an existing citation index.

EdgeMech #321, 2026-12-11. Run pilot and source phases over pinned local reports,
then enroll only after the independent physical and original-public files are sealed.
"""

import argparse
import json
from pathlib import Path

from append_bibliographic_census_case_20261211 import authored_enrollment, local, pinned
from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    checked,
    digest,
    encoded,
    open_lookup,
    publish,
    raw_mentions,
    release_evidence,
    role_summary,
    triple,
)
from numbered_observation_citation_update_20261211 import direct_successor
from retrospective_citation_group_indexes_20261211 import group_indexes
from retrospective_citation_source_roles_20261211 import citation_roles


def open_seal(root, spec):
    parent = local(root, spec["path"]).parent
    files = {}
    for line in pinned(root, spec).decode().splitlines():
        sha, name = line.split("  ", 1)
        require(name not in files, "Duplicate sealed member")
        files[name] = checked(local(parent, name), sha)
    return parent, files


def case_sources(reader, root, spec, physical, status, raw_path):
    ident = triple(physical)
    n = ident[0]
    require(
        physical["eligible"] is True
        and all(
            physical[k] is False
            for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Physical source scope differs",
    )
    native = reader.lookup(n, ident[1])
    source, release = release_evidence(reader, ident)
    require(
        triple(native) == ident
        and native["scope_disposition"] == "eligible"
        and encoded(native) == pinned(root, spec["lookup"]),
        "Saved ordinary report differs",
    )
    role, subsequent = citation_roles(
        spec["route"], native, ident, release, lambda k: pinned(root, spec["inputs"][k]), raw_path
    )
    task = status["task"]
    require(task is None or type(task) is int, "Historical task identifier is malformed")
    label = f"Task{task}" if task is not None else "historical_ordinary"
    entry = dict(
        ordinal=n,
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source=source,
        census_role="authored",
        historical_task=label,
        report_group="retrospective_authored",
        mode="verified_ordinary_lookup",
        report_path=spec["lookup"]["path"],
        report_sha256=spec["lookup"]["sha256"],
        record_resolution=native["record_resolution"],
        release_literal_identifiers=release,
        **role_summary(list(raw_mentions(native))),
    )
    return dict(
        entry=entry,
        citation_roles=role,
        later_source_reading=subsequent,
        public_final_locator=status["status_locator"],
        public_reading_limits=status["limits"],
        native_completion_utc=status["native_completion_utc"],
        new_field_bindings=len(role["direct_article_dois"]),
        scientific_reviews_added_by_index=0,
    )


def cumulative_bindings(additions, old, shared, read, size, authority):
    stats = old["direct_field_counts"]
    require(read_tsv(read("previous_direct_counts")) == [stats], "Predecessor direct counts differ")
    ext = {}
    names = list(shared["literal_overlay_order"])
    previous = json.loads(read(names[-1]))
    details, replacements = [], {}
    outputs = {}
    for i, row in enumerate(a for a in additions if a["new_field_bindings"]):

        def get(name):
            return ext[name] if name in ext else read(name)

        stats, outputs = direct_successor(row, stats, get, names, size, authority)
        delta = json.loads(outputs["literal-overlay.json"])
        replacements.update(delta["replacement_rows"])
        details.append(delta["new_binding"])
        ext["prior_work_map"] = outputs["case-to-work.tsv"]
        overlay_key = f"current_append_{i}"
        ext[overlay_key] = outputs["literal-overlay.json"]
        names.append(overlay_key)
    if not outputs:
        return stats, {
            "direct-counts.tsv": read("previous_direct_counts"),
            "case-to-work.tsv": read("prior_work_map"),
        }
    overlay = json.loads(outputs["literal-overlay.json"])
    overlay.pop("new_binding")
    overlay.pop("dated_portable_row")
    overlay.pop("verified_pilot_sha256")
    overlay.update(
        new_bindings=details,
        replacement_rows=replacements,
        unchanged_rows=overlay["literal_keys"] - len(replacements),
        previous_overlay_sha256=digest(read(shared["literal_overlay_order"][-1])),
        previous_canonical_jsonl_sha256=previous["replayed_canonical_jsonl_sha256"],
        unchanged_binding_triples=int(old["direct_field_counts"]["field_bindings"]),
    )
    outputs.update(
        {
            "direct-additions.tsv": "".join("\t".join(row) + "\n" for row in details).encode(),
            "literal-overlay.json": encoded(overlay),
        }
    )
    return stats, outputs


def enrollment_witnesses(additions, runtime, physical_members):
    by_original = runtime["by_original"]
    require(
        set(by_original) == {str(r["entry"]["ordinal"]) for r in additions},
        "Historical source owner returned a different cohort",
    )
    for addition in additions:
        entry = addition["entry"]
        witness = by_original[str(entry["ordinal"])]
        locator = addition["public_final_locator"]
        member = Path(locator["path"]).name
        matches = [data for name, data in physical_members.items() if Path(name).name == member]
        (actual,) = matches
        require(
            triple(witness["physical_identity"]) == triple(entry)
            and witness["native_completion_utc"] == addition["native_completion_utc"]
            and type(locator["bytes"]) is int
            and len(actual) == locator["bytes"]
            and digest(actual) == locator["sha256"] == witness["locator"]["sha256"]
            and witness["locator"]["filename"] == member
            and encoded(witness["locator_reading_limits"])
            == encoded(addition["public_reading_limits"]),
            "Historical public source, identity, reading limits or native completion differ",
        )
        addition["public_evidence_file"] = member


def enroll(root, out, args, spec, additions):
    require(
        args.enrollment and args.enrollment_sha256, "Independent physical enrollment is required"
    )
    contract = json.loads(checked(args.enrollment, args.enrollment_sha256))
    previous_dir, previous = open_seal(root, contract["previous_seal"])
    physical_dir, members = open_seal(root, contract["physical_seal"])
    require(out not in (previous_dir, physical_dir), "Output overlaps a predecessor")
    exact, auth, runtime = (
        members[contract[key]] for key in ("exact", "authored", "public_source_runtime")
    )
    enrollment_witnesses(additions, json.loads(runtime), members)
    n, authored_before = contract["prior_count"], contract["prior_authored"]
    size, authored_size = n + len(additions), authored_before + len(additions)
    entries = [row["entry"] for row in additions]
    outputs, whole, authored = group_indexes(
        root, out, previous_dir, previous, entries, exact, auth, n, authored_before
    )
    old = json.loads(previous[f"index-{n}.json"])

    def read(key):
        if key == "prior_work_map":
            return previous["case-to-work.tsv"]
        if key == "previous_direct_counts":
            return previous["direct-counts.tsv"]
        return pinned(root, contract["ledger_files"][key])

    stats, direct_files = cumulative_bindings(
        additions, old, contract, read, size, authored_enrollment(auth, authored_size)
    )
    index = dict(
        originals=old["originals"] + entries,
        additions=additions,
        direct_field_counts=stats,
        source_manifest_sha256=args.manifest_sha256,
        physical_enrollment_sha256=args.enrollment_sha256,
        scientific_reviews_added=0,
        **{f"all_{size}": whole, f"authored_{authored_size}": authored},
    )
    outputs.update(direct_files)
    outputs[f"index-{size}.json"] = encoded(index)
    for name, data in outputs.items():
        publish(out / name, data, allow_identical=True)


def run(a):
    root = a.root.resolve()
    spec = json.loads(checked(a.manifest, a.manifest_sha256))
    out = local(root, spec["output"])
    physical = json.loads(pinned(root, spec["physical_rows"]))["rows"]
    statuses = json.loads(pinned(root, spec["public_locator_index"]))[
        "existing_public_case_statuses"
    ]
    by_id = {row["ordinal"]: row for row in physical}
    eligible_statuses = {row["original"]: row for row in statuses if row["original"] in by_id}
    cases = spec["cases"]
    selection = spec["order"]
    require(
        all(type(n) is int for n in selection)
        and len(selection) == len(cases)
        and set(selection) == set(map(int, cases)),
        "Case order differs from the supported inputs",
    )
    require(
        len(physical) == len(by_id) == len(selection)
        and set(selection) == by_id.keys() == eligible_statuses.keys()
        and len(eligible_statuses) == sum(s["original"] in by_id for s in statuses),
        "Finite source selection differs",
    )
    first = selection[0]
    with open_lookup(
        a.census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:

        def project(n):
            return case_sources(
                reader, root, cases[str(n)], by_id[n], eligible_statuses[n], a.raw_bacdive
            )

        pilot = project(first)
        filename = out / "pilot.json"
        if a.phase == "pilot":
            publish(filename, encoded(pilot), allow_identical=True)
            return
        require(filename.read_bytes() == encoded(pilot), "Saved group control differs")
        additions = [pilot, *(project(n) for n in selection[1:])]
    if a.phase == "sources":
        publish(out / "source-attachments.json", encoded(additions), allow_identical=True)
        return
    require(
        (out / "source-attachments.json").read_bytes() == encoded(additions),
        "Reopened source attachments differ",
    )
    enroll(root, out, a, spec, additions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "sources", "enroll"))
    for key in ("root", "census", "manifest", "enrollment"):
        parser.add_argument("--" + key, type=Path, required=key != "enrollment")
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--enrollment-sha256")
    parser.add_argument(
        "--raw-bacdive",
        type=Path,
        help="Frozen native JSON array for DOI-free catalogue references",
    )
    run(parser.parse_args())
