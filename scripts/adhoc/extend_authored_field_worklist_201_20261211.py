"""Extend the 191-original field worklist to the frozen 201, using local evidence (2026-12-11).

Read the release, scope, field-specific raw evidence, and the 23:00 two-host
measurement. Publish a single-original control first, then the full private worklist.
"""
import argparse
import json
import os
import stat
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import WORKLIST, compare, validate_holdings
from lookup_release_bacdive_citations_20261209 import open_lookup
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INDEX_DIR = "authored-task66-68-citations-201-20261210-verified"
INDEX = "25f2166edb5e033eb2e6a18ad8117cb2bd2c7fc498864ace207acb6bfe6fb008"
SHAPES = "wei-gu-cell-shape-nine-20261210"
SHAPE_HANDOFF = "620d9fa3c47b33a2e68f6a50753ad11d5c8d860e503385cb66c804dedf154668"
H23 = "library-bacdive-availability-2300-20261210"
BOUND = "3bc1a751962c07ca8cae314c116f8d0812f3e32cb2361b3234fcbf76ca30ef9d"
OLD_H23 = "bb70c9b71cd396ea9af303dc02fc0cd8f8b866d17f789abab29da0be75541054"
OLD_FIELDS = "370ac93655b73728f822c27c28897777a7dfc4973e656c68e39b8eb2282b3c75"
EXTRA_FIELDS = "574a4ec7bb0f1e853c587ae294aad7a57ebacabbd8fd5ebaa7678a51160d4226"
PILOT = 5924051
UREA = 295154
PILOT_SHA = "0847ca5f60a6e02eb41dffa49b53b3259d15d21cb0f16dac4b8f9282df002621"
WEI = "10.1099/ijsem.0.003609"
UREA_INPUTS = {
    "summary": ("metatraits-typed-chemical-relations-20261210/neutral-295154/source-summary.json",
                "8df8e757d631d4a7ee7875d01bf3cf0ed32ad4e8638c18bc0334d7ecf849b10f"),
    "producer": ("metatraits-typed-chemical-relations-20261210/neutral-295154/producer-numbered-row.tsv",
                 "f2bb3baa2af978ec24ea1818143041a0fba0fa447034395ddcc764d7100383aa"),
    "producer_header": ("metatraits-typed-chemical-relations-20261210/neutral-295154/producer-header.tsv",
                        "beffaa9558823cd45574da262e8405e9af2cc0741d8905c831e6ee663e003095"),
    "release": ("metatraits-typed-chemical-relations-20261210/neutral-295154/release-row-with-header.tsv",
                "f35d6038a28a8afff3b1da341f9c84363799fc126b3a4c6a0ef8e0576bc706d8"),
    "replay": ("oeni-urea-295154-20261210/live-metatraits/replay.json",
               "ac690f3a11d479383a436147be97b233391dac8e897f376c9c3f837c34f60a77"),
    "separate_literature": ("oeni-urea-295154-20261210/literature/SOURCE-LOCATORS.md",
                            "bea6792693bd61480e1b6cef2f0d468c2531353e3bc0efb2ac4496e0040e13de"),
    "methods": ("oeni-urea-295154-20261210/live-metatraits/SOURCE-CLASSES.md",
                "0c48bfdc621041a471086604514665300adccbcc9e3f47a2792d83263b78f3a3"),
}


def read_json(path, sha):
    return json.loads(checked_file(path, sha))


def identities(row):
    return tuple(row[k] for k in ("ordinal", "occurrence_id", "row_sha256"))


def manifest(path, sha):
    return {name: pin for pin, name in
            (line.split("  ", 1) for line in checked_file(path, sha).decode().splitlines())}


def shape_input(root, ordinal):
    folder = root / SHAPES
    pins = manifest(folder / "HANDOFF.sha256", SHAPE_HANDOFF)
    name = f"operator/shape-field-{ordinal}.json"
    if ordinal == PILOT:
        folder = folder / "neutral/pilot"
        pins = manifest(folder / "SHA256SUMS", pins["neutral/pilot/SHA256SUMS"])
        name = f"shape-field-{ordinal}.json"
    return read_json(folder / name, pins[name])["inventory_row"], pins[name]


def value_at(raw, index, pointer):
    record, *names = pointer.removeprefix("/").split("/")
    require(record == str(index), "Pointer outside the selected raw record")
    value = raw
    for name in names:
        key = name.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def pmids(item):
    return {k: v for k, v in item.items() if "pubmed" in k.casefold() or "pmid" in k.casefold()}


def shape(row, physical, case, evidence, raw):
    field, pin = evidence
    n, oid, sha = identities(row)
    require((field["row_number"], field["occurrence_id"], field["row_sha256"]) == (n, oid, sha),
            "Shape witness and release identity differ")
    index, = field["raw_record_indices"]
    strain, = physical["strains"]
    record, = strain["records"]
    saved, = case["strains"][0]["records"]
    require(strain["bacdive_id"] == field["bacdive_id"] and record["record_pointer"] == f"/{index}",
            "Raw record or strain differs")
    mentions = saved["doi_occurrences"]
    require([{k: v for k, v in m.items() if k != "identity"} for m in mentions] == record["doi_occurrences"],
            "Current physical citation and attachment differ")
    obs, = field["matching_field_observations"]
    link, = obs["reference_links"]
    ref, = link["entries"]
    entry, = ref["doi_occurrences"]
    raw_ref = value_at(raw, index, ref["reference_pointer"])
    expected_parent = {"owner_pointer": obs["owner_pointer"], "ref_pointer": link["ref_pointer"],
                       "reference_id": link["reference_id"]}
    require(value_at(raw, index, obs["field_pointer"]) == obs["raw_shape"] and
            obs["field_pointer"] == obs["owner_pointer"] + "/cell shape" and
            link["ref_pointer"] == obs["owner_pointer"] + "/@ref" and
            value_at(raw, index, link["ref_pointer"]) == raw_ref["@id"] == ref["raw_reference_id"] and
            link["resolution"] == "unique" and
            expected_parent in record["record_internal_field_reference_links"],
            "Exact raw field/owner/reference chain differs")
    hit, = [m for m in mentions if m["role"] == "reference_doi" and
            m["reference_pointer"] == ref["reference_pointer"] and m["reference_id"] == link["reference_id"] and
            m["pointer"] == entry["pointer"]]
    doi = hit["identity"]["acquisition_doi"]
    require(doi == hit["normalized_doi"] == entry["normalized_doi"] == WEI and
            value_at(raw, index, hit["pointer"]) == hit["raw_doi"], "Field DOI differs")
    contexts = []
    for m in mentions:
        context = {**m, "on_selected_field_reference": m == hit}
        if m["role"] == "bibliography_doi":
            context["own_pmid_fields"] = pmids(value_at(raw, index, m["pointer"].rsplit("/", 1)[0]))
        contexts.append(context)
    binding = dict(ordinal=n, occurrence_id=oid, source_row_sha256=sha, family="cell_shape",
                   field=obs["field_pointer"], field_owner=obs["owner_pointer"], raw_item=ref["reference_pointer"],
                   reference_id=link["reference_id"], literal=hit["raw_doi"], mention_pointer=hit["pointer"],
                   identity_basis=hit["identity"]["basis"])
    return dict(ordinal=n, occurrence_id=oid, row_sha256=sha, report_sha256=row["report_sha256"],
                shape_evidence_sha256=pin, raw_bacdive_sha256=physical["raw_bacdive_sha256"],
                bacdive_id=strain["bacdive_id"], own_reference_pmid_fields=pmids(raw_ref),
                raw_value=obs["raw_shape"], ref_pointer=link["ref_pointer"], record_mentions=contexts,
                producer_rows=field["producer_rows"], field_bindings={doi: [binding]})


def urea(root, row, physical):
    data = {k: checked_file(root / path, sha) for k, (path, sha) in UREA_INPUTS.items()}
    summary, replay = json.loads(data["summary"]), json.loads(data["replay"])
    header, line = data["release"].splitlines(keepends=True)
    release = tsv_row(header, line)
    line_number, producer_line = data["producer"].split(b":", 1)
    producer = tsv_row(data["producer_header"], producer_line)
    for key in ("subject", "predicate", "object", "relation", "primary_knowledge_source", "has_percentage", "publications"):
        require(producer[key] == release[key], f"MetaTraits release/producer mismatch: {key}")
    separate = ["10.1111/j.1365-2672.1996.tb03537.x", "10.1016/s0168-1605(99)00133-6"]
    methods_doi = "10.1093/nar/gkaf1241"
    require(all(doi in data["separate_literature"].decode().lower() for doi in separate) and
            methods_doi in data["methods"].decode(), "Separate literature or methods locator changed")
    require(digest(line) == row["row_sha256"] and release["publications"] == "" and
            release["primary_knowledge_source"] == "infores:metatraits" and
            replay["release_ordinal"] == UREA and summary["summary"] == replay["archived_summary"] and
            not physical["strains"], "MetaTraits source and release differ")
    return {**dict(zip(("ordinal", "occurrence_id", "row_sha256"), identities(row), strict=True)),
            "report_sha256": row["report_sha256"], "field_bindings": {}, "record_mentions": [],
            "producer": "infores:metatraits", "summary": summary,
            "producer_line": int(line_number), "producer_row_sha256": digest(producer_line),
            "release_publications": release["publications"], "methods_doi": methods_doi,
            "later_source_counts": replay["current_rows_by_source"],
            "historical_accession_membership": replay["historical_accession_membership"],
            "input_hashes": {k: pin for k, (_, pin) in UREA_INPUTS.items()},
            "separately_located_literature": separate}


def tsv_row(header, row):
    return dict(zip(header.decode().rstrip("\r\n").split("\t"), row.decode().rstrip("\r\n").split("\t"), strict=True))


def new_cases(root, census, raw_path, rows):
    shapes = {r["ordinal"]: shape_input(root, r["ordinal"]) for r in rows if r["ordinal"] != UREA}
    indices = {i for f, _ in shapes.values() for i in f["raw_record_indices"]}
    raw = {i: rec for i, rec in iter_records(raw_path) if i in indices}
    result = {}
    with open_lookup(census, root / "selected-review-scope-v1", root / "doi-full.sqlite",
                     root / "doi-full-readback-v2.json") as lookup:
        for row in rows:
            n, oid, _ = identities(row)
            physical = lookup.lookup(n, oid)
            case = read_json(root / INDEX_DIR / row["file"], row["report_sha256"])
            require(identities(row) == identities(case) == identities(physical) and
                    physical["scope_disposition"] == case["scope_disposition"] == "eligible",
                    "Attachment enrollment or eligibility differs from release")
            if n == UREA:
                result[n] = urea(root, row, physical)
            else:
                field = shapes[n]
                index, = field[0]["raw_record_indices"]
                result[n] = shape(row, physical, case, field, raw[index])
    return result


def read_pilot(path, expected_sha=PILOT_SHA):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        held = os.fstat(stream.fileno())
        require(stat.S_ISREG(held.st_mode) and stat.S_IMODE(held.st_mode) == 0o600 and held.st_uid == os.getuid(),
                "Expected an owned private regular pilot")
        data = stream.read()
        require(digest(data) == expected_sha, "Pilot digest differs")
        final = path.lstat()
        require(os.path.samestat(held, final) and final.st_mode == held.st_mode and final.st_uid == held.st_uid,
                "Pilot identity changed")
    return json.loads(data)


def prior_fields(root, enrolled):
    old = read_json(root / "authored-191-source-comparison-20261210/field-results.json", OLD_FIELDS)
    extra = read_json(root / "authored-unchecked-field-routes-20261210/full-reviewed.json", EXTRA_FIELDS)
    fields = {r["ordinal"]: r for r in old["rows"]}
    supplemental = {r["ordinal"]: r for r in extra["rows"]}
    require({identities(r) for r in old["rows"]} == set(map(identities, enrolled)) and
            {identities(r) for r in extra["rows"]} == {identities(r) for r in old["rows"] if not r["bindings"]},
            "Predecessor field coverage enrollment differs")
    return {n: {"original_result": r, "subsequent_field_check": supplemental[n]["field"] if n in supplemental else None,
                "exact_bacdive_field": bool(r["bindings"]) or
                supplemental[n]["field"]["disposition"] == "bound_with_unique_own_reference"}
            for n, r in fields.items()}


def run(root, census, raw_path, pilot_path):
    pilot = read_pilot(pilot_path) if pilot_path else None
    index = read_json(root / INDEX_DIR / "index-201.json", INDEX)
    holdings = read_json(root / H23 / "bound-full.json", BOUND)
    validate_holdings(holdings)
    rows = index["rows"]
    added = rows[191:] if pilot else [r for r in rows if r["ordinal"] == PILOT]
    results = new_cases(root, census, raw_path, added)
    if not pilot:
        case = results[PILOT]
        one = {"case_index_sha256": INDEX, "dois": {k: {"field_bindings": v} for k, v in case["field_bindings"].items()}}
        return {"case": case, "holdings_sha256": BOUND, "availability": compare(one, holdings, PILOT)}
    require(results[PILOT] == pilot["case"], "One-original result changed in full cohort")
    earlier = read_json(root / INDEX_DIR / "index-191.json", index["predecessor_sha256"])
    require(earlier["rows"] == rows[:191] and len(rows) == len({r["ordinal"] for r in rows}) == 201,
            "Unexpected cumulative membership")
    old = prior_fields(root, rows[:191])
    worklist = read_json(root / "authored-publication-worklist-20261210/full-753.json", WORKLIST)
    require(worklist["case_index_sha256"] == index["predecessor_sha256"], "Worklist population mismatch")
    worklist["case_index_sha256"] = INDEX
    for case in results.values():
        for doi, bindings in case["field_bindings"].items():
            worklist["dois"][doi]["field_bindings"].extend(bindings)
        for m in case["record_mentions"]:
            if m["role"] in {"reference_doi", "bibliography_doi"}:
                entry = worklist["dois"][m["identity"]["acquisition_doi"]]
                entry["record_citations"].append(dict(identity_basis=m["identity"]["basis"], ordinal=case["ordinal"],
                    pointer=m["pointer"], raw_key=m["normalized_doi"], record_route="release", role=m["role"]))
    comparison = compare(worklist, holdings, None)
    saved = read_json(root / H23 / "field-full.json", OLD_H23)
    require({k: v for k, v in comparison["originals"].items() if int(k) in old} == saved["originals"] and
            comparison["originals"][str(PILOT)] == pilot["availability"]["originals"][str(PILOT)],
            "Earlier 23:00 availability or pilot changed")
    exact = sum(c["exact_bacdive_field"] for c in old.values()) + sum(bool(c["field_bindings"]) for c in results.values())
    return {"enrolled_originals": len(rows), "previous_worklist_sha256": WORKLIST,
            "old_field_sha256": OLD_FIELDS, "supplemental_field_sha256": EXTRA_FIELDS,
            "old_2300_availability_sha256": OLD_H23, "holdings_sha256": BOUND, "pilot_sha256": PILOT_SHA,
            "previous_field_results": old, "new_source_results": results, "worklist": worklist,
            "availability": comparison, "exact_bacdive_field_originals": exact,
            "exact_bacdive_field_without_qualifying_doi": exact - comparison["distinct_originals"],
            "without_exact_bacdive_field": len(rows) - exact, "scientific_assessments_added": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "census", "raw", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    result = run(args.root, args.census, args.raw, args.verified_pilot)
    data = encoded(result)
    publish(args.out, data, allow_identical=True)
    print(args.out, digest(data))
