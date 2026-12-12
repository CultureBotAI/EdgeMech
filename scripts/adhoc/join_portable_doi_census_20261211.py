"""Join the portable DOI lookup to documented September originals for #321, 2026-12-11.

Inputs are pinned M1 DOI, physical census and case-citation tables. The private
output counts distinct originals by source role. It makes no reading-depth claim.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUTS = {
    "lookup": ("portable-medra-doi-20261211/doi-lookup-v5.tsv.gz",
               "ed44d0f24ba4c2f8f75034a57bee73bbdc693a1a84f00c13a229ee97527e7864"),
    "physical": ("task135-census-262-20261211/handoff/exact-753.tsv",
                 "6bfd89a8f94a80cba50d3ad6a601e8bfe33d97f339bcfadc9b08d6924bddc109"),
    "cases": ("task135-citation-attachment-262-20261211/index-753.json",
              "ef7b672c96d9b95fd8027958dda3f9e654734b17ddf98b0589dd5aa1ff4c104d"),
    "bindings": ("task135-citation-attachment-262-20261211/case-to-work.tsv",
                 "e6470e27f27798f40933f85006f657d99d8e8100e06e5076a8a1ea74e9fc6ac2"),
    "native_items": ("pmid-only-item-source-crosswalk-20261211/full.json.gz",
                     "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7"),
    "later_items": ("portable-medra-doi-20261211/item-attributions-v5.tsv.gz",
                    "8fc0e23982831f4f3ade13186aa68c2ce54f33e9cb6093b8440dbe86e41bacfb"),
}


@dataclass(frozen=True)
class CensusSnapshot:
    inputs: dict
    originals: int
    authored: int
    doi_keys: int
    item_doi_column: str
    assigned_bibliography: int


SNAPSHOTS = {
    "task135": CensusSnapshot(INPUTS, 753, 262, 85122, "v5_confirmed_doi", 586),
    "task136": CensusSnapshot({
        **INPUTS,
        "lookup": ("portable-jalc-datacite-doi-20261211/doi-lookup-v6.tsv.gz",
                   "d5b1c299dcdf0deabd8e1af72d64c889394002c13dd4b8449b0e41f5eb0b8272"),
        "physical": ("task136-census-263-20261211/handoff/exact-754.tsv",
                     "519a49f4ae7c3ff2af8076e0d2243fbddf5680ac46abe48bb125dfd9d8f25585"),
        "cases": ("task136-citation-attachment-263-20261211/index-754.json",
                  "4c6a12031eacac6caf75ba5874c2814f34ee73a31d349637370c1d3948a8e713"),
        "bindings": ("task136-citation-attachment-263-20261211/case-to-work.tsv", INPUTS["bindings"][1]),
        "later_items": ("portable-jalc-datacite-doi-20261211/item-attributions-v6.tsv.gz",
                        "9ab4b4f6ec73daa9187bd58434af59ff27fbfa7991b590211d577270ec656266"),
    }, 754, 263, 85125, "v6_confirmed_doi", 591),
}
CONTROL = "10.1099/ijs.0.031864-0"
EXTERNAL_CONTROL = "10.22037/ijpr.2016.1836"
COHORT = {"authored": "authored", "authored_and_historical": "authored",
          "historical_only": "historical_only", "reported_only": "reported_only"}
ROUTES = ("any_saved_link", "numbered", "bibliography", "release_publications",
          "record_pmid_only_reference", "record_pmid_only_bibliography", "record_numbered_title",
          "release_publications_attributed_pmid")
DIRECT = ("direct_field_literal", "direct_field_work")
COLUMNS = tuple(f"{cohort}_{route}" for cohort in dict.fromkeys(COHORT.values()) for route in ROUTES) + DIRECT


def tsv_rows(blob):
    return csv.DictReader(io.StringIO(gzip.decompress(blob).decode()), delimiter="\t")


def checked_source(root, pin):
    relative, expected = pin
    base = root.resolve(strict=True)
    source = Path(relative)
    require(relative and not source.is_absolute() and ".." not in source.parts, "Invalid source locator")
    resolved = (base / source).resolve(strict=True)
    require(resolved != base and resolved.is_relative_to(base), "Source resolves outside evidence root")
    return checked_file(resolved, expected)


def read_snapshot(path, expected):
    """Read the version and private input locators from an authenticated local contract."""
    contract = CensusSnapshot(**json.loads(checked_file(path, expected)))
    wanted = set(INPUTS)
    if contract.item_doi_column in {"v8_confirmed_doi", "v9_confirmed_doi", "v10_confirmed_doi"}:
        wanted.add("serial_decision")
    if contract.item_doi_column == "v10_confirmed_doi":
        wanted.add("journal_issue_decision")
    if contract.item_doi_column in {"v9_confirmed_doi", "v10_confirmed_doi"}:
        annales = set(contract.inputs) - wanted
        require("annales_6508078" in annales and annales <= {"annales_6508070", "annales_6508078", "annales_6651128"},
                "Missing control or unexpected Annales decision")
        wanted.update(annales)
    require(contract.inputs.keys() == wanted, "Incomplete snapshot source list")
    for relative, sha in contract.inputs.values():
        source = Path(relative)
        require(relative and not source.is_absolute() and ".." not in source.parts and re.fullmatch("[0-9a-f]{64}", sha),
                "Invalid snapshot source locator or digest")
    require(all(type(n) is int and n > 0 for n in (contract.originals, contract.authored, contract.doi_keys,
                                                     contract.assigned_bibliography))
            and contract.item_doi_column in {f"v{i}_confirmed_doi" for i in range(5, 11)},
            "Invalid snapshot count or DOI version")
    return contract


def confirmed_work(item, column):
    if column == "v7_confirmed_doi":
        prior = confirmed_work(item, "v6_confirmed_doi")
        key = item[column]
        if key != prior:
            require(not prior and key and key == item["openalex_candidate_doi"]
                    and item["openalex_status"] == "same_work_doi" and item["native_role"] == "bibliography"
                    and item["journal_identifier_role"] == "publisher_article_identifier_verified"
                    and item["journal_pubmed_pointer"] == "/result/" + item["pmid"],
                    "Unsupported journal article assignment")
        return key
    key = item[column]
    if key != item["v5_confirmed_doi"]:
        require(not item["v5_confirmed_doi"] and key and key == item["registration_doi_as_reported"]
                and item["registry_agency"] == "jalc" and item["registered_object_role"] == "indexed_article_version_of_record"
                and item["indexed_work_identity"] == "same_indexed_article" and item["primary_edition_status"] == "verified",
                "Unsupported change in primary-work assignment")
    return key


def serial_assignments(blob, later, lookup, digest):
    """Bind the new bibliography items to the separately adjudicated journal article."""
    decision = json.loads(blob)
    role = "externally_attributed_journal_article_doi"
    key, pmid = decision["confirmed_doi"], decision["pmid"]
    require(decision["source_role"] == role and decision["native_source_role"] == "bibliography"
            and decision["native_field"] == "Pubmed-ID" and pmid.isascii() and pmid.isdecimal(),
            "Invalid source decision for bibliography items")
    native = [item["pointer"] for item in decision["native_items"]]
    changed = {ptr for ptr, item in later.items() if item["v8_confirmed_doi"] != item["v7_confirmed_doi"]}
    require(changed == set(native) and len(changed) == len(native) > 0, "Different serial assignment population")
    by_source = {row["source"]: row for row in decision["evidence"]}
    require(len(by_source) == len(decision["evidence"]), "Repeated serial evidence source")
    nlm = by_source["NCBI PubMed ESummary"]["nlm_journal_id"]
    registered = by_source["Crossref"]["doi"]
    require(by_source["Crossref"].get("type") == "journal-article", "Registry work is not a journal article")
    require(nlm and nlm == by_source["Europe PMC CORE, same-journal control"]["nlm_journal_id"]
            and registered.lower() == key and by_source["OpenAlex"]["pmid"] == pmid
            and by_source["OpenAlex"]["doi"].lower() == key, "Different journal or registered work")
    work_rows = [work for work in lookup if work["serial_corroborated_pmid"]]
    require(len(work_rows) == 1 and work_rows[0]["doi"] == key and work_rows[0]["serial_corroborated_pmid"] == pmid
            and work_rows[0]["serial_corroborated_bibliography_items"] == str(len(native)),
            "Different portable serial work")
    for ptr in changed:
        item = later[ptr]
        require(not item["v7_confirmed_doi"] and item["v8_confirmed_doi"] == key and item["pmid"] == pmid
                and item["native_role"] == "bibliography" and item["openalex_status"] == "same_work_doi"
                and item["openalex_candidate_doi"] == key and item["registered_doi_spelling"] == registered
                and item["serial_corroborated_role"] == role and item["journal_nlm_id"] == nlm
                and item["serial_source_receipt_sha256"] == digest, "Different serial-attributed item identity or source")
    return {ptr: key for ptr in changed}


def annales_assignments(decisions, later, lookup):
    """Check every new item against its individually approved native position and publication."""
    owners = {r["annales_pmid"]: r for r in lookup if r["annales_pmid"]}
    require(len(owners) == sum(bool(r["annales_pmid"]) for r in lookup)
            and set(owners) == set(decisions), "Different Annales work owners")
    changed = {ptr for ptr, r in later.items() if r["v9_confirmed_doi"] != r["v8_confirmed_doi"]}
    result = {}
    role = "externally_attributed_journal_article_doi"
    for uid, (sha, raw) in decisions.items():
        decision = json.loads(raw)
        pins = [sha, *(decision[k] for k in ("publisher_evidence_sha256", "crossref_sha256", "pubmed_sha256"))]
        require(all(isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{64}", pin) for pin in pins),
                "Invalid Annales evidence digest")
        ptr, record = decision["native_pointer"], decision["record_pointer"]
        key, work = decision["doi"], owners[uid]
        require(decision["schema"] == "annales-work-identity/v1" and decision["pmid"] == uid
                and decision["source_role"] == role and decision["registered_doi"].casefold() == key
                and re.fullmatch(r"/(?:0|[1-9][0-9]*)", record)
                and re.fullmatch(re.escape(record) + r"/External links/literature(?:/(?:0|[1-9][0-9]*))?", ptr),
                "Different article or bibliography owner")
        require(work["doi"] == key and work["annales_decision_sha256"] == sha
                and work["annales_bibliography_items"] == "1", "Different portable work")
        item = later[ptr]
        require(item["record_pointer"] == record and item["pmid"] == uid and item["native_role"] == "bibliography"
                and item["annales_role"] == role and not item["v8_confirmed_doi"] and item["v9_confirmed_doi"] == key
                and item["annales_registered_doi"] == decision["registered_doi"] and item["annales_decision_sha256"] == sha
                and item["annales_publisher_evidence_sha256"] == decision["publisher_evidence_sha256"]
                and item["annales_crossref_sha256"] == item["evidence_sha256"] == decision["crossref_sha256"]
                and item["pubmed_response_sha256"] == decision["pubmed_sha256"],
                "Different portable item attribution")
        require(ptr not in result and key not in result.values(), "Repeated Annales citation or registration")
        result[ptr] = key
    require(changed == set(result), "Reviewed Annales changes differ")
    return result


def journal_issue_assignments(raw, later, lookup, seal):
    """Bind each new native bibliography item to its source observation and owning work."""
    note = json.loads(raw)
    uid, key = note["pmid"], note["doi"]
    require(digest(raw) == seal and isinstance(uid, str) and re.fullmatch("[1-9][0-9]*", uid)
            and isinstance(key, str) and re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", key) and key == key.casefold()
            and note["schema"] == "edgemech-bibliographic-identity-observation/v1"
            and note["disposition"] == "confirmed_external_bibliography_work_identity"
            and uid == note["pubmed"]["pmid"] and note["pubmed"].get("typed_doi") == []
            and key == note["publisher"]["doi"] == note["crossref"]["doi"]
            and note["native_role"] == "bibliography", "Unconfirmed publisher issue identity")
    pins = [note["crossref"]["member_sha256"], note["pubmed"]["member_sha256"]]
    require(all(isinstance(p, str) and re.fullmatch("[a-f0-9]{64}", p) for p in pins), "Invalid article source digest")
    pointers = set(note["native_item_pointers"])
    changed = {ptr for ptr, r in later.items() if r["v9_confirmed_doi"] != r["v10_confirmed_doi"]}
    owners = [w for w in lookup if w["journal_issue_pmid"]]
    require(len(owners) == 1 and owners[0]["journal_issue_pmid"] == uid and owners[0]["doi"] == key
            and owners[0]["journal_issue_source_sha256"] == seal and changed == pointers
            and len(pointers) == len(note["native_item_pointers"]) == 4
            and owners[0]["journal_issue_bibliography_items"] == str(len(pointers)), "Different article or case item set")
    for ptr in pointers:
        r = later[ptr]
        require(not r["v9_confirmed_doi"] and r["v10_confirmed_doi"] == r["journal_issue_registered_doi"] == key
                and r["pmid"] == uid and r["native_role"] == "bibliography"
                and r["journal_issue_role"] == "externally_attributed_journal_article_doi"
                and r["journal_issue_source_sha256"] == seal
                and r["journal_issue_crossref_response_sha256"] == pins[0], "Different case citation provenance")
    return dict.fromkeys(pointers, key)


def external_identifiers(lookup, native_rows, later_rows, snapshot, serial_decision=None, annales_decisions=None,
                         journal_decision=None):
    """Resolve native items by exact pointer and PMID, retaining only confirmed work DOIs."""
    by_pmid = {}
    titles = []
    expected_early = Counter()
    lookup = list(lookup)
    for row in lookup:
        key = row["doi"]
        if pmid := row["external_pmid"]:
            require(pmid not in by_pmid and pmid.isdecimal(), "Conflicting prior PMID assignment")
            by_pmid[pmid] = key
            expected_early[key, "reference"] = int(row["pmid_only_numbered_reference_items"])
            expected_early[key, "bibliography"] = int(row["pmid_only_bibliography_items"])
        if int(row["numbered_title_items"] or 0):
            ptr = row["numbered_title_pointer"]
            require(int(row["numbered_title_items"]) == 1 and re.fullmatch(r"/\d+/Reference/\d+", ptr),
                    "Unexpected numbered-title attribution")
            titles.append((key, row["numbered_title_attributed_pmid"], ptr))
    later = {row["item_pointer"]: row for row in later_rows}
    require(len(later) == len(later_rows) == 1321, "Residual item pointer population differs")
    column = snapshot.item_doi_column
    serial = {}
    if column in {"v8_confirmed_doi", "v9_confirmed_doi", "v10_confirmed_doi"}:
        serial = serial_assignments(serial_decision, later, lookup, snapshot.inputs["serial_decision"][1])
        if column in {"v9_confirmed_doi", "v10_confirmed_doi"}:
            serial.update(annales_assignments(annales_decisions, later, lookup))
        if column == "v10_confirmed_doi":
            serial.update(journal_issue_assignments(journal_decision, later, lookup,
                                                    snapshot.inputs["journal_issue_decision"][1]))
        column = "v7_confirmed_doi"
    by_record = defaultdict(set)
    assigned_pmids = defaultdict(set)
    seen = set()
    prior_counts = Counter()
    role_counts = Counter()
    for row in native_rows:
        ptr, record, role, pmid = (row[k] for k in ("item_pointer", "raw_record_pointer", "source_role", "pmid"))
        suffix = {"reference": r"/Reference/\d+", "bibliography": r"/External links/literature(?:/\d+)?"}[role]
        require(ptr not in seen and re.fullmatch(r"/\d+", record) and re.fullmatch(record + suffix, ptr),
                "Duplicate or mismatched native pointer")
        seen.add(ptr)
        if ptr in later:
            item = later[ptr]
            require((record, role, pmid) == (item["record_pointer"], item["native_role"], item["pmid"])
                    and pmid not in by_pmid, "Conflicting residual item identity")
            previous = confirmed_work(item, column)
            key = serial.get(ptr, previous)
        else:
            key = by_pmid[pmid]
            prior_counts[key, role] += 1
        if key:
            role_counts[role] += 1
            by_record[record].add((key, f"record_pmid_only_{role}"))
            assigned_pmids[pmid].add(key)
    require(len(seen) == 1827 and later.keys() <= seen and prior_counts == expected_early
            and role_counts == {"reference": 1, "bibliography": snapshot.assigned_bibliography},
            "External DOI item census differs")
    require(len(titles) == len({ptr for _, _, ptr in titles}) == 3, "Title attribution population differs")
    for key, pmid, ptr in titles:
        require(ptr not in seen and pmid.isdecimal(), "Title pointer overlaps native PMID-only items")
        by_record[ptr.rsplit("/", 2)[0]].add((key, "record_numbered_title"))
        assigned_pmids[pmid].add(key)
    require(all(len(keys) == 1 for keys in assigned_pmids.values()), "Ambiguous confirmed work for PMID")
    return by_record, assigned_pmids


def case_records(report):
    """Use frozen record locators available in each authenticated case report."""
    if "strains" in report:
        return {rec["record_pointer"] for strain in report["strains"] for rec in strain["records"]}
    require("raw_mentions" in report and "field_bindings" in report, "Unrecognized compact lookup")
    return {m[0] for row in report["raw_mentions"] if (m := re.match(r"^/\d+(?=/|$)", row["pointer"]))}


def read_bindings(data, index_counts, authored_ordinals):
    bindings = [(int(n), literal, work) for n, literal, work in csv.reader(
        io.StringIO(data.decode()), delimiter="\t")]
    originals = {n for n, _, _ in bindings}
    literal_keys = {literal for _, literal, _ in bindings}
    works = {work for _, _, work in bindings}
    observed = {"direct_originals": str(len(originals)), "field_bindings": str(len(bindings)),
                "literal_doi_keys": str(len(literal_keys)), "acquisition_works": str(len(works))}
    require(len(set(bindings)) == len(bindings) and originals <= authored_ordinals
            and "" not in literal_keys and "" not in works and observed == index_counts,
            "Authored binding table and case index differ")
    return bindings


def data_inputs(root, snapshot):
    blobs = {name: checked_source(root, pin) for name, pin in snapshot.inputs.items()}
    keys = [row["doi"] for row in tsv_rows(blobs["lookup"])]
    require(len(keys) == snapshot.doi_keys and keys == sorted(set(keys)), "Portable DOI order or count differs")
    case_index = json.loads(blobs["cases"])
    entries = case_index["originals"]
    exact = [line.split("\t") for line in blobs["physical"].decode().splitlines()]
    case_ids = [(r["ordinal"], r["occurrence_id"], r["row_sha256"], r["census_role"]) for r in entries]
    require(all(type(n) is int for n, *_ in case_ids), "Invalid ordinal type")
    require(len(case_ids) == len(set(case_ids)) == len({r[0] for r in case_ids}) == len(exact) == snapshot.originals
            and set(case_ids) == {(int(n), urn, sha, role) for n, urn, sha, role in exact},
            "Physical identities or census roles differ")
    require(Counter(r[-1] for r in case_ids) == {"authored": snapshot.authored - 1, "authored_and_historical": 1,
                                                 "historical_only": 487, "reported_only": 4}, "Cohort differs")
    authored = {r["ordinal"] for r in entries if r["census_role"] in {"authored", "authored_and_historical"}}
    bindings = read_bindings(blobs["bindings"], case_index["direct_field_counts"], authored)
    annales = {name.removeprefix("annales_"): (snapshot.inputs[name][1], data)
               for name, data in blobs.items() if name.startswith("annales_")}
    external, pmids = external_identifiers(tsv_rows(blobs["lookup"]),
                                           json.loads(gzip.decompress(blobs["native_items"]))["rows"],
                                           list(tsv_rows(blobs["later_items"])), snapshot, blobs.get("serial_decision"),
                                           annales, blobs.get("journal_issue_decision"))
    return keys, entries, bindings, external, pmids


def reported_external_routes(root, entries, external, pmids):
    """Only open the individual reports selected for this step of the join."""
    extra_routes = {}
    for entry in entries:
        identity = ("ordinal", "occurrence_id", "row_sha256")
        report = json.loads(checked_source(root, (entry["report_path"], entry["report_sha256"])))
        require(all(report[k] == entry[k] for k in identity), "Pinned lookup refers to a different original")
        routes = {pair for record in case_records(report) for pair in external.get(record, ())}
        for identifier in entry["release_literal_identifiers"]:
            if identifier["kind"] == "pmid" and identifier["field"] == "publications":
                routes.update((key, "release_publications_attributed_pmid") for key in pmids.get(identifier["key"], ()))
        extra_routes[entry["ordinal"]] = routes
    return extra_routes


def case_links(cases, bindings, selected=None, extra_routes=None):
    """Count each original once per DOI and route, including the shared historical original."""
    by_case = defaultdict(list)
    authored = {r["ordinal"] for r in cases if COHORT[r["census_role"]] == "authored"}
    for ordinal, literal, work in bindings:
        require(ordinal in authored, "Direct binding outside the authored census")
        by_case[ordinal].extend(((literal, DIRECT[0]), (work, DIRECT[1])))
    counts = defaultdict(Counter)
    for case in cases:
        ordinal = case["ordinal"]
        cohort = COHORT[case["census_role"]]
        by_key = defaultdict(set)
        for key, route in (extra_routes or {}).get(ordinal, ()):
            by_key[key].add(f"{cohort}_{route}")
        roles = case["distinct_normalized_keys_by_role"]
        for role, route in (("reference_doi", "numbered"), ("bibliography_doi", "bibliography")):
            for key in roles.get(role, []):
                by_key[key].add(f"{cohort}_{route}")
        for ident in case["release_literal_identifiers"]:
            if ident["kind"] == "doi" and ident["field"] == "publications":
                by_key[ident["key"]].add(f"{cohort}_release_publications")
        for key, route in by_case[ordinal]:
            by_key[key].add(route)
        for key, routes in by_key.items():
            if selected is None or key == selected:
                counts[key].update(routes | {f"{cohort}_any_saved_link"})
    return counts


def encode_table(keys, counts):
    return as_tsv(("doi", *COLUMNS), ([key, *(counts.get(key, {}).get(col, 0) for col in COLUMNS)] for key in keys))


def run(root, out, mode, snapshot=SNAPSHOTS["task135"]):
    keys, cases, bindings, external, pmids = data_inputs(root, snapshot)
    control, = (r for r in cases if r["ordinal"] == 6606297)
    require(CONTROL in keys and all(CONTROL in control["distinct_normalized_keys_by_role"][k]
            for k in ("reference_doi", "bibliography_doi")) and not any(n == 6606297 for n, _, _ in bindings),
            "Granulicella catalogue and sibling-article control differs")
    witness, = (case for case in cases if case["ordinal"] == 3274299)
    pilot_routes = reported_external_routes(root, [witness], external, pmids)
    require((EXTERNAL_CONTROL, "record_pmid_only_bibliography") in pilot_routes[3274299],
            "Historical PMID bibliography witness lost")
    control_row = encode_table([EXTERNAL_CONTROL], case_links([witness], [], EXTERNAL_CONTROL, pilot_routes))
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if mode == "pilot":
        publish(out / "pilot.tsv", control_row, allow_identical=True)
        return
    require((out / "pilot.tsv").read_bytes() == control_row, "Persisted DOI pilot differs")
    extra_routes = reported_external_routes(root, cases, external, pmids)
    counts = case_links(cases, bindings, extra_routes=extra_routes)
    require(encode_table([EXTERNAL_CONTROL], counts) == control_row, "Complete join differs from the control")
    on_roster = set(keys)
    outside = {key: dict(sorted(counts[key].items())) for key in sorted(counts.keys() - on_roster)}
    totals = {route: sum(counts[key][route] > 0 for key in counts.keys() & on_roster) for route in COLUMNS}
    both_case_routes = sum(bool(counts[key]["authored_numbered"] or counts[key]["authored_bibliography"])
                           for key in counts.keys() & on_roster)
    summary = {"lookup_keys": len(keys), "documented_originals": len(cases), "authored_originals": snapshot.authored,
               "keys_with_any_case_link": len(counts.keys() & on_roster),
               "keys_with_authored_raw_reference_or_bibliography": both_case_routes,
               "lookup_keys_by_route": totals, "case_keys_outside_portable_lookup": outside,
               "source_sha256": {k: v[1] for k, v in snapshot.inputs.items()}, "scientific_reviews_added": 0}
    publish(out / "doi-case-coverage.tsv.gz", gzip_bytes(encode_table(keys, counts)), allow_identical=True)
    publish(out / "summary.json", (json.dumps(summary, indent=2) + "\n").encode(), allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("pilot", "full"))
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--snapshot", choices=SNAPSHOTS)
    source.add_argument("--snapshot-manifest", type=Path)
    cli.add_argument("--snapshot-sha256")
    args = cli.parse_args()
    if bool(args.snapshot_manifest) != bool(args.snapshot_sha256):
        cli.error("--snapshot-manifest and --snapshot-sha256 are required together")
    selected = (read_snapshot(args.snapshot_manifest, args.snapshot_sha256) if args.snapshot_manifest
                else SNAPSHOTS[args.snapshot or "task135"])
    run(args.root, args.out, args.mode, selected)
