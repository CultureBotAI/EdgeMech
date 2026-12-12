"""Append a dated public return to observed physical and citation ledgers, #224 and #321.

2026-12-12. Supply the sealed private operator profile, evidence root, and
expressly public return as --profile, --root and --public. The profile holds
input pins, relative directories, a case selector and the dated readback texts.
Populate the ordinary physical and citation lookups with their maintained readers.
Run physical-pilot, inspect its saved record, then run physical-full. Run
citation-pilot, inspect it, then run citation-full. Both citation phases need
--citation-readers pointing to a local EdgeMech clone containing CITATION_REVISION.
"""

import argparse
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import encoded, save_once

PROFILE = "532428cea5871e09f2c3cb1500c5817d1b4ab73bdb1e9029610f07dcece53d4c"
CITATION_REVISION = "de663f8d87c939cc218ae3d0b024bd3c8b3fccaa"


@contextmanager
def citation_readers(repo):
    """Read committed Python sources from the named citation revision, independently of working files."""
    result = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(repo),
            "archive",
            CITATION_REVISION,
            "scripts/adhoc",
        ],
        check=True,
        stdout=subprocess.PIPE,
    )
    with (
        tempfile.TemporaryDirectory() as tmp,
        tarfile.open(fileobj=io.BytesIO(result.stdout)) as tree,
    ):
        destination = Path(tmp)
        archived_names = set()
        for member in tree:
            path = Path(member.name)
            if member.isfile() and path.parent == Path("scripts/adhoc") and path.suffix == ".py":
                with tree.extractfile(member) as handle:
                    (destination / path.name).write_bytes(handle.read())
                archived_names.add(path.stem)
        roots = {
            "join_task103_citation_reports_727_20261211",
            "retrospective_citation_group_indexes_20261211",
        }
        require(
            roots <= archived_names, "The pinned revision does not contain both citation readers"
        )
        # This single-threaded CLI already loaded physical helpers with some
        # of the same module names. Fresh imports must use the citation series.
        displaced = {name: sys.modules.pop(name) for name in archived_names if name in sys.modules}
        sys.path.insert(0, tmp)
        try:
            from join_task103_citation_reports_727_20261211 import raw_mentions, role_summary
            from retrospective_citation_group_indexes_20261211 import group_indexes

            yield raw_mentions, role_summary, group_indexes
        finally:
            sys.path.remove(tmp)
            for name in archived_names:
                sys.modules.pop(name, None)
            sys.modules.update(displaced)
            sys.path_importer_cache.pop(tmp, None)


def manifest_members(directory, raw):
    out = {}
    for line in raw.decode().splitlines():
        digest, name = line.split("  ", 1)
        path = directory / name
        path.resolve().relative_to(directory.resolve())
        require(name not in out and not Path(name).is_absolute(), "Duplicate or absolute member")
        out[name] = pinned(path, digest)
    return out


def checked_case(root, public_path, profile):
    number = profile["ordinal"]
    out = root / profile["physical_directory"]
    public = pinned(public_path, profile["public_sha256"])
    require(len(public) == profile["public_bytes"], "Public byte count differs")
    owner = json.loads(public)
    require_fields(owner, visibility="PUBLIC", task=profile["task"])
    require_fields(
        owner["increments"],
        ordinary_scientific_originals_completed=1,
        census_enrollment=0,
        formal_credit=0,
        production_credit=0,
        new_article_or_library_retrieval=0,
        operator_review_increment=0,
    )
    case = owner["case"]
    require_fields(
        case,
        original=number,
        physical_release_line=number + 1,
        six_axes=6,
        required_details=19,
        status="ORDINARY_SIX_AXIS_COMPLETED_WITH_RECORDED_LIMITS",
        formal_credit=0,
        scientific_approval="NOT_INFERRED_FROM_TRANSPORT_OR_PROTOCOL_VALIDITY",
    )
    named = (
        "preparation_public",
        "admission_public",
        "startup_public",
        "source_artifact_public",
        "runtime_public",
    )
    evidence = owner["case_public_evidence"]
    require(
        [item["pin"] for item in evidence] == [case[name] for name in named],
        "Individual receipt identities",
    )
    admin = owner["operator_registrations"]
    require(
        len(admin) == 4 and [item["pin"] for item in admin] == owner["operator_receipt_pins"],
        "Two separate administrative pairs expected",
    )
    for item in evidence + admin:
        public_readback(item["receipt"], item["pin"])
    receipts = [item["receipt"] for item in evidence]
    for pos, record in enumerate(receipts):
        require_fields(record, **{"original_ordinal" if pos == 3 else "original": number})
    source, runtime = receipts[-2:]
    require(source["owner"] != runtime["owner"], "Independent receipt roles differ")
    require_fields(
        case,
        source_disposition="PASS_PERSISTED_CONTRACT_AND_BOUNDED_SOURCE_CORRESPONDENCE",
        runtime_disposition="PASS_ACTUAL_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_AND_FULL_SELF_READBACK",
    )
    require_fields(source, status=case["source_disposition"])
    require_fields(runtime, disposition=case["runtime_disposition"])
    require_fields(
        runtime["counts"],
        axes=6,
        details=19,
        nonempty_details=19,
        inputs=profile["expected_whole_files"],
        input_bytes=profile["expected_input_bytes"],
        release_fields=30,
        producer_fields=8,
        supplied_endpoint_fields_each=3,
        supplied_node_rows=2,
    )
    require_fields(
        runtime["terminal"],
        native_task_complete_observed=True,
        root_outer_exit_code=0,
        events_turn_completed=1,
        events_turn_failed=0,
        exact_outer_exit_utc="UNKNOWN",
    )
    require_fields(case["outer_exit"], exit_code=0, exact_process_finish_utc="UNKNOWN")
    outer = case["outer_exit"]["observed_utc"]
    require_fields(
        source["actual_terminal"],
        native_task_complete_utc=case["native_terminal_utc"],
        outer_observed_utc=outer,
        outer_exit_code=0,
    )
    require_fields(
        runtime["chronology"],
        native_task_started_utc=case["native_start_utc"],
        native_task_complete_utc=case["native_terminal_utc"],
        root_outer_receipt_utc=outer,
    )
    reading = case["reading_extent"]
    require_fields(
        reading["preparer"],
        whole_files=profile["expected_whole_files"],
        source_bytes=profile["expected_input_bytes"],
        article_body_read=False,
        abstract_text_read=False,
    )
    require_fields(
        reading["assessor"],
        files_read_in_full=profile["expected_whole_files"],
        total_original_bytes=profile["expected_input_bytes"],
        external_article_abstract_or_full_upstream_reads=False,
        source_GET=False,
    )
    clocks = [
        case["reservation_utc"],
        case["native_start_utc"],
        reading["assessor"]["first_whole_source_result_utc"],
        reading["assessor"]["last_whole_source_result_utc"],
        case["native_terminal_utc"],
        outer,
        owner["recorded_utc"],
    ]
    require(list(map(utc, clocks)) == sorted(map(utc, clocks)), "Public chronology differs")
    src = root / profile["source_directory"]
    manifest = pinned(src / "NEUTRAL.sha256", profile["neutral_sha256"])
    members = manifest_members(src, manifest)
    expected = {f"case-{number}/{name}": val for name, val in case["input_sha256"].items()}
    require(
        len(members) == profile["expected_whole_files"]
        and {name: sha(data) for name, data in members.items()} == expected,
        "Dated public source hashes differ",
    )
    source_inputs = sorted(
        (row["name"], row["bytes"], row["sha256"]) for row in source["source_input_pins"]
    )
    require(
        sorted((Path(name).name, len(data), sha(data)) for name, data in members.items())
        == source_inputs,
        "Independent source receipt members differ",
    )
    header = (out / "workflow/release-header.tsv").read_bytes()
    released = (out / f"workflow/release-{number}.tsv").read_bytes()
    require(
        header == members[f"case-{number}/release-header.tsv"]
        and released == members[f"case-{number}/release-row.tsv"],
        "Release readback differs from staged sources",
    )
    release = dict(
        zip(
            header.decode().rstrip("\n").split("\t"),
            released.decode().rstrip("\n").split("\t"),
            strict=True,
        )
    )
    require_fields(
        release,
        primary_knowledge_source=profile["producer"],
        predicate="biolink:subclass_of",
        publications="",
    )
    physical = pinned(out / "physical-pilot.json", profile["physical_pilot_sha256"])
    (row,) = json.loads(physical)["rows"]
    require_fields(
        row,
        **case["identity"],
        eligible=True,
        frozen_overlap=False,
        historical_overlap=False,
        already_observed=False,
    )
    require_fields(case["identity"], ordinal=number, row_sha256=sha(released))
    pilot = dict(
        task=profile["task"],
        physical_identity=case["identity"],
        native_task=profile["task"],
        primary_knowledge_source=profile["producer"],
        predicate=release["predicate"],
        public_case=case,
        public_final_sha256=profile["public_sha256"],
        physical_pilot_sha256=profile["physical_pilot_sha256"],
        neutral_manifest_sha256=profile["neutral_sha256"],
        administrative_receipt_entries=len(admin),
        source_operational_qualification=source["operational_qualification"],
        source_runtime_receipt_pins=[x["pin"] for x in evidence[-2:]],
        independent_receipt_owners=[source["owner"], runtime["owner"]],
    )
    return pilot, {
        "physical-pilot.json": physical,
        f"handoff/PUBLIC-TASK{profile['task']}-RETURN.json": public,
        "workflow/NEUTRAL.sha256": manifest,
        "workflow/release-header.tsv": header,
        f"workflow/release-{number}.tsv": released,
    }


def check_pilot(directory, name, result, full):
    payload = encoded(result)
    path = directory / name
    if not full:
        save_once(path, payload)
    private_readback(path, payload)
    return payload


def enroll(root, public_path, full, profile):
    pilot, files = checked_case(root, public_path, profile)
    publish_enrollment(root, full, profile, pilot, files)


def publish_enrollment(root, full, profile, pilot, files):
    number = profile["ordinal"]
    prior_count, prior_authored = (
        profile["previous_exact_count"],
        profile["previous_authored_count"],
    )
    out = root / profile["physical_directory"]
    files["enrollment-pilot.json"] = check_pilot(out, "enrollment-pilot.json", pilot, full)
    if not full:
        return
    previous = root / profile["previous_physical_directory"]
    seal = pinned(previous / "HANDOFF.sha256", profile["previous_physical_sha256"])
    members = manifest_members(previous, seal)
    exact = members[f"handoff/exact-{prior_count}.tsv"]
    authored = members[f"handoff/authored-{prior_authored}.tsv"]
    ident = pilot["physical_identity"]
    new_exact = insert_original(exact, ident, prior_count, b"authored")
    new_auth = insert_original(authored, ident, prior_authored)
    check_authored_projection(new_exact, new_auth)
    cols = f"{number}\t{ident['occurrence_id']}\t{ident['row_sha256']}"
    for raw, before, line in (
        (new_exact, exact, cols + "\tauthored\n"),
        (new_auth, authored, cols + "\n"),
    ):
        require(
            raw.count(line.encode()) == 1 and raw.replace(line.encode(), b"") == before,
            "Removing the new original does not restore its predecessor",
        )
    files.update(
        {
            "predecessor/HANDOFF.sha256": seal,
            f"predecessor/exact-{prior_count}.tsv": exact,
            f"predecessor/authored-{prior_authored}.tsv": authored,
            f"handoff/exact-{prior_count + 1}.tsv": new_exact,
            f"handoff/authored-{prior_authored + 1}.tsv": new_auth,
            "handoff/added-one.tsv": (cols + "\t" + profile["producer"] + "\n").encode(),
            "handoff/public-source-runtime.json": encoded({"by_original": {str(number): pilot}}),
            "READBACK.md": profile["physical_readback"].encode(),
        }
    )
    save_packet(out, files)


def citations(root, public_path, full, profile, readers):
    pilot, _ = checked_case(root, public_path, profile)
    citation_indexes(root, full, profile, readers, pilot)


def citation_indexes(root, full, profile, readers, pilot, *, source_context=None):
    number = profile["ordinal"]
    prior_count, prior_authored = (
        profile["previous_exact_count"],
        profile["previous_authored_count"],
    )
    raw_mentions, role_summary, group_indexes = readers
    physical_seal = profile["enrolled_physical_sha256"]

    physdir = root / profile["physical_directory"]
    physical = manifest_members(physdir, pinned(physdir / "HANDOFF.sha256", physical_seal))
    require(physical["enrollment-pilot.json"] == encoded(pilot), "Physical enrollment differs")
    out = root / profile["citation_directory"]
    lookup_name = f"lookups/case-{number}.json"
    raw = pinned(out / lookup_name, profile["lookup_sha256"])
    lookup = json.loads(raw)
    require_fields(
        lookup,
        **pilot["physical_identity"],
        record_resolution="no_explicit_locator",
        scope_disposition="eligible",
        strains=[],
        release_locators=[],
        unresolved_release_inputs=[],
    )
    roles = role_summary(list(raw_mentions(lookup)))
    require(not roles["distinct_normalized_keys"], "Ordinary locator returned a citation key")
    entry = dict(
        **pilot["physical_identity"],
        primary_knowledge_source=profile["producer"],
        census_role="authored",
        historical_task=profile["task"],
        report_group=f"task{profile['task']}_authored_addition",
        mode="verified_ordinary_lookup",
        report_sha256=profile["lookup_sha256"],
        report_path=str((out / lookup_name).relative_to(root)),
        record_resolution=lookup["record_resolution"],
        release_literal_identifiers=[],
        **roles,
    )
    case = pilot["public_case"]
    addition = dict(
        ordinal=number,
        entry=entry,
        public_final_sha256=profile["public_sha256"],
        physical_pilot_sha256=profile["physical_pilot_sha256"],
        case_source_manifest_sha256=profile["neutral_sha256"],
        source_extent_by_reader=case["reading_extent"],
        source_limits=case["source_limits"],
        runtime_limits=case["runtime_limits"],
        independent_dispositions=[case["source_disposition"], case["runtime_disposition"]],
        native_terminal=case["native_terminal_utc"],
        new_field_bindings=0,
        scientific_reviews_added_by_index=0,
        citation_roles=dict(
            release_publications="",
            released_explicit_doi_or_pmid=[],
            numbered_references=[],
            direct_article_dois=[],
            record_resolution=lookup["record_resolution"],
        ),
    )
    if source_context is not None:
        addition["source_context"] = source_context
    p = check_pilot(out, "pilot.json", addition, full)
    if not full:
        return
    prev = root / profile["previous_citation_directory"]
    before = manifest_members(
        prev, pinned(prev / "HANDOFF.sha256", profile["previous_citation_sha256"])
    )
    old = json.loads(before[f"index-{prior_count}.json"])
    outputs, whole, authored = group_indexes(
        root,
        out,
        prev,
        before,
        [entry],
        physical[f"handoff/exact-{prior_count + 1}.tsv"],
        physical[f"handoff/authored-{prior_authored + 1}.tsv"],
        prior_count,
        prior_authored,
    )
    require(
        old[f"all_{prior_count}"] == whole and old[f"authored_{prior_authored}"] == authored,
        "DOI mention totals changed",
    )
    inputs = dict(
        physical_seal_sha256=physical_seal,
        previous_citation_seal_sha256=profile["previous_citation_sha256"],
        predecessor_index_sha256=sha(before[f"index-{prior_count}.json"]),
        case_lookup_sha256=profile["lookup_sha256"],
        enrollment_pilot_sha256=sha(physical["enrollment-pilot.json"]),
        public_final_sha256=profile["public_sha256"],
    )
    index = dict(
        originals=old["originals"] + [entry],
        additions=[addition],
        direct_field_counts=old["direct_field_counts"],
        input_manifest_sha256=sha(encoded(inputs)),
        scientific_reviews_added=0,
        **{f"all_{prior_count + 1}": whole, f"authored_{prior_authored + 1}": authored},
    )
    outputs.update(
        {
            lookup_name: raw,
            "pilot.json": p,
            "SOURCE-ROLES.json": encoded(addition),
            "ENTRIES.json": encoded([entry]),
            "INPUT-MANIFEST.json": encoded(inputs),
            f"index-{prior_count + 1}.json": encoded(index),
            "case-to-work.tsv": before["case-to-work.tsv"],
            "direct-counts.tsv": before["direct-counts.tsv"],
            "READBACK.md": profile["citation_readback"].encode(),
        }
    )
    save_packet(out, outputs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "phase", choices=["physical-pilot", "physical-full", "citation-pilot", "citation-full"]
    )
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--public", type=Path, required=True)
    cli.add_argument("--profile", type=Path, required=True)
    cli.add_argument("--citation-readers", type=Path)
    args = cli.parse_args()
    profile = json.loads(pinned(args.profile, PROFILE))
    if args.phase.startswith("physical"):
        enroll(args.root, args.public, args.phase == "physical-full", profile)
    else:
        require(
            args.citation_readers is not None, "A local checkout of the citation reader is required"
        )
        with citation_readers(args.citation_readers) as readers:
            citations(args.root, args.public, args.phase == "citation-full", profile, readers)


if __name__ == "__main__":
    main()
