"""Append one Task107 ordinary citation report and its literal DOI binding, 2026-12-11.

Read the frozen physical census, public return, dated source indexes and DOI ledger.
Save a single-case pilot before the independently reconciled 732/241 private indexes.
For a fresh output directory use --root CAMPAIGN --census PHYSICAL_CENSUS --pilot.
After reopening the saved pilot, use the same paths with --verified-pilot PILOT_JSON.
"""

import argparse
import gzip
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from append_task105_citation_indexes_20261211 import physical_roles
from append_task106_citation_indexes_20261211 import source_table
from join_task103_citation_reports_727_20261211 import (
    PMID,
    checked,
    compact_tsv,
    digest,
    doi_literals,
    encoded,
    open_lookup,
    publish,
    raw_mentions,
    role_summary,
    triple,
)

OLD = "task106-citation-attachment-240-20261211"
OUT = "task107-citation-attachment-241-20261211"
CENSUS = "task107-census-241-20261211"
PACK = "cleenwerck-field-6779076-20261211/neutral-6779076"
REPORT = OUT + "/case-6779076.json"
EXACT = CENSUS + "/handoff/exact-732.tsv"
AUTH = CENSUS + "/handoff/authored-241.tsv"
PUBLIC = CENSUS + "/handoff/PUBLIC-TASK107-RETURN.json"
BASE = "bacdive-literal-field-2000003-20261211/reviewed/full.json.gz"
GROUPED = "literal-grouped-16-20261211/overlay.json"
DIRECT = "literal-direct-730-20261211/overlay.json"
PORTABLE = "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz"
KEY = "10.1099/00207713-52-5-1551"
ALIAS = "10.1099/ijs.0.02064-0"
ID = 6779076
PINS = {
    OLD + "/HANDOFF.sha256": "7e0eb62435a59facf1c08a64cc8596b7010b3226e3cd009dbb57e6482b6d8898",
    PUBLIC: "0c14ab0a1fcd498bf3ded5f25564c1fbd673f54d5398870b250bf96e107706ac",
    EXACT: "d28bf60b3a5923617b272a5b64c47eb8ef0805ff14763c8e0a9c05d3e6c328ef",
    AUTH: "cd763d8e2aa53596c5a657285c1eaf4d3e19bdb9cf55ec8752e5bdde7dde5b4c",
    CENSUS
    + "/physical-pilot.json": "c4226d30c4c00be41b6bbf0e664c77deb8d7a16cd77e041132cc089771f9e5eb",
    REPORT: "e33c386e3b9875323d2636c4cbb073b26b2df166042baf2675bff4acef601cb6",
    PACK + "/RAW-FIELD.json": "7aa3a18207e04609bd62a7542a23b25f5e5878588d695c342aaa746a53ff9f3a",
    PACK + "/FIELD-SOURCE.json": "5ac0f59e2028adbfb77866152744a71e8efc3175ac6a648c42b704b60024f199",
    PACK
    + "/PUBLICATION-IDENTIFIERS.json": "30cc4dc6a54ddd900669bd727918e646e51302e26cb6c1706351cb3acce603a3",
    PACK
    + "/SOURCE-LOCATORS.md": "e2cfbb51113064a8818b56d9b753d718ed995ea3819af956582df36551ca7e23",
    BASE: "27771c5385d7e282272984538419a6b0f4db9e1eca96e873911bd214f9297d44",
    GROUPED: "e95e3494340f4f3d4c007641dcb9c12502e3c53e74abefbf8a9c32fa20080a37",
    DIRECT: "7b1397f7ec7be299fbc527e6cda5beac7ae7541937947abacefbc4cc65ca413f",
    PORTABLE: "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832",
}


def pinned(root, name):
    return checked(root / name, PINS[name])


def line(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode()


def replay_report(root, census):
    """Recreate the maintained ordinary report directly from the frozen census and catalogue."""
    (case,) = json.loads(pinned(root, PUBLIC))["cases"]
    identity = case["identity"]
    require(identity["ordinal"] == ID, "Unexpected public case")
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        report = reader.lookup(ID, identity["occurrence_id"])
    data = (json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    require(digest(data) == PINS[REPORT], "Replayed ordinary report differs")
    (root / OUT).mkdir(mode=0o700, exist_ok=True)
    publish(root / REPORT, data, allow_identical=True)


def source_pilot(root):
    final = json.loads(pinned(root, PUBLIC))
    (case,) = final["cases"]
    (physical,) = json.loads(pinned(root, CENSUS + "/physical-pilot.json"))["rows"]
    report = json.loads(pinned(root, REPORT))
    checked(root / PACK / "CITATION-LOOKUP.json", PINS[REPORT])
    field = json.loads(pinned(root, PACK + "/FIELD-SOURCE.json"))
    (original,) = field["originals"]
    ident = triple(report)
    release = checked(root / CENSUS / f"release-{ID}.tsv", ident[2]).decode()
    require(
        ident[0] == ID
        and all(triple(r) == ident for r in (physical, case["identity"], original))
        and physical["eligible"]
        and not any(
            physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        )
        and release.split("\t")[4] == "infores:bacdive"
        and not list(doi_literals(release))
        and not PMID.search(release)
        and report["scope_disposition"] == "eligible"
        and final["counts"]["ordinary_unique_originals_completed_and_accepted"] == 1
        and case["state"].startswith("ACCEPTED_COMPLETED_"),
        "Case identity or scope differs",
    )

    # Read only citation ownership and source positions from the field excerpt.
    excerpt = json.loads(pinned(root, PACK + "/RAW-FIELD.json"))
    raw = {
        tuple(path): value
        for path, value in excerpt
        if path[-1] in {"@ref", "@id", "doi/url", "pubmed"}
    }
    (ref_path,) = (path for path in raw if path[-1] == "@ref")
    owner = "/" + "/".join(map(str, ref_path[:-1]))
    require(
        list(ref_path[:-1]) + ["ec"] in [path for path, _ in excerpt]
        and release.split("\t")[2].startswith("EC:"),
        "Explicit identifier field position or released endpoint namespace differs",
    )
    item = "/98/Reference/3"
    expected = (98, "Reference", 3)
    (candidate,) = original["candidates"]
    (record,) = report["strains"][0]["records"]
    ident_doc = json.loads(pinned(root, PACK + "/PUBLICATION-IDENTIFIERS.json"))
    require(
        original["source_class"] == "unique_entry"
        and candidate["source"] == "entry"
        and candidate["reference_bindings"]
        == [{"candidate_items": [item], "reference_id": "22886"}]
        and candidate["doi"] == [KEY]
        and candidate["pmid"] == ["12361257"]
        and raw[ref_path] == raw[expected + ("@id",)] == 22886
        and raw[expected + ("doi/url",)] == ident_doc["indexed_final_doi"] == KEY
        and str(raw[expected + ("pubmed",)]) == ident_doc["indexed_pmid"] == "12361257"
        and ident_doc["raw_doi"] == ALIAS
        and {"owner_pointer": owner, "ref_pointer": owner + "/@ref", "reference_id": "22886"}
        in record["record_internal_field_reference_links"]
        and [
            r["pointer"]
            for r in record["doi_related_reference_entries"]
            if r["reference_id"] == "22886"
        ]
        == [item],
        "Field citation or reference owner differs",
    )
    mentions = list(raw_mentions(report))
    role_counts = role_summary(mentions)
    require(
        role_counts["raw_mention_incidences"]
        == {"bibliography_doi": 6, "reference_doi": 4, "record_doi": 1}
        and [(m["role"], m["pointer"]) for m in mentions if m["normalized_doi"] == KEY]
        == [("reference_doi", item + "/doi~1url")],
        "Ordinary citation scope differs",
    )
    source = case["source_artifact_completion02"]
    runtime = case["runtime_terminal02"]
    reading = source["actual_source_extent"]
    failed = case["failed_initialization01"]
    m1_note = pinned(root, PACK + "/SOURCE-LOCATORS.md").decode()
    require(
        case["selected_revision"] == "02"
        and failed["outer_exit"] == 1
        and failed["events_bytes"] == failed["scientific_completion_count"] == 0
        and source["disposition"].startswith("PASS_")
        and runtime["disposition"].startswith("PASS_")
        and runtime["native_turn_completed"]
        and runtime["outer_result"]["exit_code"] == 0
        and all(
            word in m1_note for word in ("page 1552, Table 1", "page 1555, Table 3", "M1 reopened")
        )
        and "selected search contexts on pages4,6,7,8" in reading["reader_extent"],
        "Source/readback or failed initialization differs",
    )
    entry = dict(
        ordinal=ID,
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source="infores:bacdive",
        census_role="authored",
        report_group="task107_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=REPORT,
        report_sha256=PINS[REPORT],
        release_literal_identifiers=[],
        record_resolution=report["record_resolution"],
        **role_counts,
    )
    return dict(
        entry=entry,
        public_final_sha256=PINS[PUBLIC],
        immediate_bacdive_field_binding=[
            *map(str, ident),
            "explicit_enzyme",
            owner + "/ec",
            item,
            "22886",
            KEY,
            KEY,
        ],
        immediate_reference_pointer=owner + "/@ref",
        pmid="12361257",
        printed_ahead_of_print=ALIAS,
        producer_rows=original["producer"],
        source_candidate_positions=candidate["position"],
        m1_targeted_printed_pages=[1552, 1555],
        m1_printed_identifier_page=1551,
        m5_selected_runtime=runtime["reader_extent"],
        m5_source_correspondence={
            k: reading[k]
            for k in (
                "reader_extent",
                "article_abstracts_read",
                "article_bodies_read_completely",
                "article_bodies_read_in_selected_part",
                "article_page_images_read",
            )
        },
        attempts=[
            {"revision": "01", "outer_exit": 1, "scientific_completions": 0},
            {"revision": "02", "outer_exit": 0, "scientific_completions": 1},
        ],
        scientific_reviews_added_by_index=0,
    )


def literal_delta(root, binding, authority):
    previous = json.loads(pinned(root, DIRECT))
    base = json.loads(gzip.decompress(pinned(root, BASE)))
    ledger = {r["doi"]: r for r in base["rows"]}
    for overlay in (json.loads(pinned(root, GROUPED)), previous):
        ledger.update(overlay["replacement_rows"])
    bindings = []
    for name, sha in previous["inputs"].items():
        if Path(name).name in {"bindings.tsv", "direct-addition.tsv", "direct-additions.tsv"}:
            bindings.extend(
                row.split("\t")[:9] for row in checked(root / name, sha).decode().splitlines()
            )
    require(
        len(bindings) == 138 and previous["new_binding"] in bindings,
        "Predecessor binding files differ",
    )
    require(
        any(r[0] == "3225222" and r[7:9] == [ALIAS, KEY] for r in bindings)
        and all(r[7] != KEY for r in bindings),
        "Prior literal/work identity differs",
    )
    bindings.append(binding)
    require(
        all(tuple(r[:3]) in authority for r in bindings)
        and len({(r[0], r[4], r[7]) for r in bindings}) == len(bindings),
        "Binding identity differs",
    )
    stats = dict(
        direct_originals=len({r[0] for r in bindings}),
        field_bindings=len(bindings),
        literal_doi_keys=len({r[7] for r in bindings}),
        acquisition_works=len({r[8] for r in bindings}),
    )

    current = ledger[KEY]
    require(
        current["case_direct_ordinals"] == []
        and current["partition"] == "mapped_or_case_linked"
        and current["strongest_field_status"] == "qualified",
        "Previous literal row differs",
    )
    replacement = {**current, "case_direct_ordinals": [ID]}
    old_sha, new_sha = hashlib.sha256(), hashlib.sha256()
    annotations = Counter()
    for key, row in ledger.items():
        old_sha.update(line(row))
        updated = replacement if key == KEY else row
        new_sha.update(line(updated))
        annotations.update((str(n), key) for n in updated["case_direct_ordinals"])
    require(
        old_sha.hexdigest() == previous["replayed_canonical_jsonl_sha256"]
        and len(ledger) == 84671
        and annotations == Counter((r[0], r[7]) for r in bindings),
        "Literal predecessor or direct pairs differ",
    )
    portable = {r["literal_doi"]: r for r in read_tsv(gzip.decompress(pinned(root, PORTABLE)))}
    for key, held in ((KEY, "1"), (ALIAS, "0")):
        p = portable[key]
        require(
            p["source_category"] == ledger[key]["partition"]
            and p["evidence_work_doi"] == KEY
            and all(p[k] == held for k in ("m1_held", "m5_held", "m1_body", "m5_body")),
            "Dated portable literal holdings or category differs",
        )
    return dict(
        format=previous["format"],
        physical_census=732,
        authored_originals=241,
        previous_overlay_sha256=PINS[DIRECT],
        previous_canonical_jsonl_sha256=old_sha.hexdigest(),
        replayed_canonical_jsonl_sha256=new_sha.hexdigest(),
        direct_bindings=stats,
        unchanged_binding_triples=138,
        new_binding=binding,
        literal_keys=len(ledger),
        unchanged_rows=len(ledger) - 1,
        replacement_rows={KEY: replacement},
        dated_portable_alias_rows={k: portable[k] for k in (KEY, ALIAS)},
        **{
            k: previous[k]
            for k in (
                "partition",
                "typed_mentions",
                "qualified_keys",
                "possible_keys",
                "mapped_typed_mentions",
            )
        },
        scientific_assessments_added=0,
    )


def run(root, verified):
    out = root / OUT
    pilot = source_pilot(root)
    if verified is None:
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        return
    require(verified.read_bytes() == encoded(pilot), "Persisted pilot differs")
    prior = {}
    for record in pinned(root, OLD + "/HANDOFF.sha256").decode().splitlines():
        sha, name = record.split("  ", 1)
        prior[name] = checked(root / OLD / name, sha)
    rows = [*json.loads(prior["index-731.json"])["originals"], pilot["entry"]]
    physical = physical_roles(pinned(root, EXACT), size=732)
    authority = {tuple(s.split("\t")) for s in pinned(root, AUTH).decode().splitlines()}
    require(
        {triple(r): r["census_role"] for r in rows} == physical
        and len(rows) == len(physical) == 732
        and len(authority) == 241
        and compact_tsv(rows[:-1]) == prior["index-731.tsv"],
        "Predecessor or physical rows differ",
    )
    ident = triple(rows[-1])
    sha, name = PINS[REPORT], Path(REPORT).name
    full_pins = prior["reports-731.sha256"] + f"{sha}  {REPORT}\n".encode()
    auth_table = (
        prior["case-index-240.tsv"]
        + ("\t".join(map(str, (*ident, "Task107", name, sha))) + "\n").encode()
    )
    auth_rows = read_tsv(auth_table)
    require(
        {tuple(map(str, triple(r))) for r in auth_rows}
        == authority
        == {
            tuple(map(str, t))
            for t, role in physical.items()
            if role in ("authored", "authored_and_historical")
        }
        and len(auth_rows) == len(authority),
        "Authored census differs",
    )
    auth_pins = []
    for row in prior["resolved-240-relative.sha256"].decode().splitlines():
        checksum, path = row.split("  ", 1)
        auth_pins.append(f"{checksum}  {os.path.relpath(root / OLD / path, out)}\n")
    auth_pins = ("".join(auth_pins) + f"{sha}  {name}\n").encode()
    summary = indexed(root, rows, full_pins, "report_path", "report_sha256")
    auth_summary = indexed(out, auth_rows, auth_pins, None, "sha256")
    delta = literal_delta(root, pilot["immediate_bacdive_field_binding"], authority)
    delta["verified_pilot_sha256"] = digest(encoded(pilot))
    stats = delta["direct_bindings"]
    counts = ("\t".join(stats) + "\n" + "\t".join(map(str, stats.values())) + "\n").encode()
    index = dict(
        originals=rows,
        all_732=summary,
        authored_241=auth_summary,
        additions=[pilot],
        direct_field_counts=read_tsv(counts)[0],
        inputs=PINS,
        scientific_reviews_added=0,
    )
    outputs = {
        "index-732.json": encoded(index),
        "index-732.tsv": compact_tsv(rows),
        "case-index-241.tsv": auth_table,
        "reports-732.sha256": full_pins,
        "resolved-241-relative.sha256": auth_pins,
        "direct-counts.tsv": counts,
        "direct-additions.tsv": ("\t".join(delta["new_binding"]) + "\n").encode(),
        "literal-overlay.json": line(delta),
        "sources-732.tsv": source_table(
            prior["sources-731.tsv"], rows, added_source="infores:bacdive"
        ),
    }
    for name, data in outputs.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument(
        "--census",
        type=Path,
        help="Replay the ordinary lookup from the physical census into the output directory first",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    if args.census is not None:
        replay_report(args.root, args.census)
    run(args.root, args.verified_pilot)
