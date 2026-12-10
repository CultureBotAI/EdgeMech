"""Compare previously bound BacDive observation citations with the #726 local inventory.

Inputs are frozen M1 evidence and the historical BacDive raw array. Outputs are private
case/field paths, paper availability and population counts. 2026-12-10.
"""

import argparse
import csv
import gzip
import json
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from authored_doi_library_20261210 import CASES_191, INDEX_191
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries, require

PILOT = 3278882
INPUTS = {
    "stock": ("authored-191-paper-availability-20261210/full.json",
              "fbf2ba17897552317d7180ed1381374936441c9b6d9ce6e3c8ea8b88ea3e2523"),
    "morphology": ("authored-morphology-field-citations-20261210/full-718.json.gz",
                   "c2622bf10258d62dd52afac1b2a9e468326af212e6304001b73850ba489aaf42"),
    "deposit": ("authored-accession-citation-replay-20261210/full-verified.json.gz",
                "7b421fb84bf10cd283924bbe3bb89c7599bde4e9414a0274d9f9484977c573f3"),
    "shape": ("shape-source-status-3278882-20261210/neutral/shape-field.json",
              "524e45d72b4d8388bacb4d2a8c7ecdc11cf42e78113c90a2d9945a006c203a69"),
    "motility": ("wiegand-eight-gram-20261210/pla144-motility-release.json",
                 "4a79d687660ac7689a14fdc6e23e4a0c8ee9c6662015ac48bf722eef037b8961"),
    "valine": ("lactococcus-4842406-missing-label-20261210/NEUTRAL-READBACK.json",
               "d970900d67ef6a9da8bdb7cbe90c4b8aa7d223de718651b23e46830b3af6f243"),
    "enzyme": ("opposing-well-ec-source-roster-20261210/full-v2.json",
               "fed160b0dfaa549b5db3df31050c435abb9ea114589e12c8dc8ee7b4583bab65"),
    "panel": ("opposing-well-source-queue-20261210/full-574.json.gz",
              "bee110a5cddcb403d0d5e32d00978807093c4fcaed04a604eb929b9e0b171411"),
    "panel_replay": ("opposed-well-cohort-native-20261210/full-v2/result.json",
                     "100b32d938454dce9b2d6f9ec106c847d9a8c1a4fc1f5869cc91be965f589b5d"),
    "residual": ("authored-residual-citation-roles-20261210/full-final.json",
                 "3247f37d7cbf45460dfd8e597e6c7d597a18d6ed464bc09f5f9f611fefc91932"),
    "native_stain": ("se10-bactotraits-gram-160219-20261210/native-fields.csv",
                     "773426b6a3e084d8e6a20cc52e70c4b3d38bb6689172ac9047edb365e4629457"),
    "native_shape": ("bactotraits-se10-160339-20261210/native-row-selected.tsv",
                     "3fec004129f78b9cb7effa95ab886db78ff9e93320d6cd34285cea364aa752e5"),
    "crosswalk": ("se10-bactotraits-gram-160219-20261210/consumed-taxid-mapping.tsv",
                  "373af73dc6ed1e2d954b2e425d324b2b905b0fe08027f76fe517672b3ae43e5b"),
    "native_field_owner": ("se10-bactotraits-gram-160219-20261210/bacdive-field-owners.json",
                           "144f334b4bfabc5493e64d04887a3b3a1e88fb7613594e9ce3c68c0a579ed90a"),
}
NATIVE_STAIN, NATIVE_SHAPE, STOCK_ORIGINAL = 160219, 160339, 3065840
RANK = ("pdf", "fulltext", "abstract", "metadata", "supplement", "artifact", "catalog_only", "no_match")
IDENTITY = ("ordinal", "occurrence_id", "row_sha256")


def load(root, key):
    name, sha = INPUTS[key]
    raw = checked(root / name, sha)
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def identity(entry, row):
    require(all(entry[k] == row[k] for k in IDENTITY), "Field evidence belongs to a different occurrence")


def observation(field, owner_ref, ref_id, item, family):
    owner = owner_ref.split("/@ref")[0]
    require(field == owner or field.startswith(owner + "/"), "Reference belongs to another observation")
    return dict(field=field, owner=owner, reference_id=str(ref_id), item=item, family=family)


def morphology(row, family):
    for obs in row["observations"]:
        for ref in obs["references"]:
            require(ref["resolution"] == "unique" and len(ref["candidate_items"]) == 1,
                    "Unresolved morphology reference")
            yield observation(obs["field_pointer"], ref["reference_locator"], ref["raw_reference"],
                              ref["candidate_items"][0]["reference_pointer"], family)


def native_observations(root, members, raw_records):
    residual = {row["ordinal"]: row for row in load(root, "residual")["rows"]}
    (owner,) = load(root, "native_field_owner")
    idx, bacdive = owner["record_index"], str(owner["bacdive_id"])
    raw = raw_records[idx]
    native = {}
    for key in ("crosswalk", "native_stain", "native_shape"):
        name, sha = INPUTS[key]
        native[key] = checked(root / name, sha).decode().splitlines()
    record_id, _, _, taxon = native["crosswalk"][0].split("\t")
    (stain,) = csv.DictReader(native["native_stain"], delimiter=";")
    (shape,) = csv.DictReader(native["native_shape"], delimiter="\t")
    require(str(raw["General"]["BacDive-ID"]) == bacdive == stain["Bacdive_ID"] == shape["Bacdive_ID"]
            and record_id == "bacdive:" + bacdive, "Producer and raw strain disagree")
    require(stain["G_negative"] == "1" and stain["G_positive"] == "0"
            and (shape["field_code_trimmed"], shape["value"]) == ("S_rod", "1"),
            "Producer observation changed")
    for n, (term, field, value, family) in {
        NATIVE_STAIN: ("METPO:1000699", "gram stain", "negative", "signed_gram"),
        NATIVE_SHAPE: ("METPO:1000681", "cell shape", "rod-shaped", "cell_shape"),
    }.items():
        if n not in members:
            continue
        row = residual[n]
        identity(members[n], row)
        require(row["release"]["triple"] == [taxon, "biolink:has_phenotype", term] and
                any(m["table"] == "bactotraits" and m["same_relation_and_source"]
                    and not m["differing_shared_columns"] for m in row["historical_producer_matches"]),
                "Producer original is not verified")
        path = owner["owner_pointer"] + "/" + field
        require(lookup_pointer(raw, path) == value, "Different signed raw observation")
        link = observation(path, owner["ref_pointer"], owner["reference_id"], None, family)
        yield n, {**link, "route": "bactotraits_native_record",
                  "stock_citation_original": STOCK_ORIGINAL}


def prior_bindings(root, members, reports, raw_records):
    found = defaultdict(list)
    for row in load(root, "morphology")["rows"]:
        n = row["ordinal"]
        if n in members:
            identity(members[n], row)
            found[n].extend(morphology(row, row["family"]))
    for n, report in reports.items():
        fields = report.get("matched_observation_fields")
        if fields is None:
            continue
        if fields["source"].startswith("signed-gram-field-coverage"):
            found[n].extend(morphology(fields, "signed_gram"))
        else:
            for path in fields["paths"]:
                ref = path["source_mention"]
                found[n].append(observation(path["field_pointer"], path["reference_locator"],
                                            ref["reference_id"], ref["reference_pointer"], "utilization"))

    row = load(root, "shape")["inventory_row"]
    if PILOT in members:
        identity(members[PILOT], {**row, "ordinal": row["row_number"]})
        for obs in row["matching_field_observations"]:
            for ref in obs["reference_links"]:
                require(ref["resolution"] == "unique" and len(ref["entries"]) == 1, "Unresolved shape owner")
                found[PILOT].append(observation(obs["field_pointer"], ref["ref_pointer"], ref["reference_id"],
                                                ref["entries"][0]["reference_pointer"], "cell_shape"))

    for row in load(root, "deposit")["rows"]:
        n = row["ordinal"]
        if n not in members:
            continue
        identity(members[n], row)
        for route in row["accession_routes"]:
            info = route["route"]
            if info["resolution"] != "unique_exact_accession":
                continue
            require(route["endpoint_roles"] == ["object"] and any(
                x["role_relative_to_accession"] == "opposite_endpoint" and x["id_among_exact_candidates"]
                for x in info["explicit_locator_overlap"]), "Unverified accession endpoint")
            (record,) = info["candidate_records"]
            for field in record["matched_collection_fields"]:
                for ref in field["field_owner_references"]:
                    if ref["resolution"] == "unique_reference":
                        (item,) = ref["reference_candidates"]
                        found[n].append(observation(field["collection_field_pointer"], ref["reference_id_pointer"],
                                                    ref["reference_id"], item["reference_pointer"], "collection_deposit"))

    row = load(root, "motility")
    n = row["ordinal"]
    if n in members:
        identity(members[n], row)
        parent = "/89336/Morphology/cell morphology"
        require(raw_records[89336]["Morphology"]["cell morphology"]["motility"] == "yes",
                "Motility field changed")
        found[n].append(observation(parent + "/motility", parent + "/@ref", 68355,
                                    "/89336/Reference/1", "motility"))

    row = load(root, "valine")
    n = row["ordinal"]
    if n in members:
        identity(members[n], {**row, "row_sha256": row["original_row_sha256"]})
        field = row["field_owner"]
        (ref,) = field["resolved_references"]
        found[n].append(observation(field["field_pointer"], field["owner_pointer"] + "/@ref",
                                    field["parent_reference_id"], ref["reference_pointer"], "assay_well"))

    replay = load(root, "panel_replay")
    require(replay["source"]["queue_sha256"] == INPUTS["panel"][1]
            and replay["native_output"]["september"]["merged_september_row_digests"]
            == {"match": replay["eligible_originals"]}, "Unverified historical panel mapping")
    for panel in load(root, "panel")["records"]:
        for row in panel["occurrences"]:
            n = row["ordinal"]
            if n not in members:
                continue
            identity(members[n], row)
            require(row["scope"] == "eligible", "Panel occurrence outside scope")
            raw = raw_records[panel["raw_record_index"]]
            matching = [(role, path) for role, path in panel["well_pointers"].items()
                        if lookup_pointer(raw, path) == row["sign"]]
            require(len(matching) == 1, "No unique signed well on this opposite-sign panel")
            role, path = matching[0]
            require(row["role"] in {"ec", "go", role}, "Different assay endpoint")
            for ref in panel["panel_references"]:
                require(ref["status"] == "unique" and len(ref["candidates"]) == 1, "Ambiguous panel owner")
                found[n].append(observation(path, ref["pointer"], ref["raw"],
                                            ref["candidates"][0]["pointer"], "historical_assay_mapping"))

    for record in load(root, "enzyme")["records"]:
        row = record["original_ec"]
        n = row["ordinal"]
        if n not in members:
            continue
        identity(members[n], row)
        idx = record["raw_record_index"]
        raw = raw_records[idx]["Physiology and metabolism"]
        entries = list(nested_entries(raw, "enzymes", f"/{idx}/Physiology and metabolism"))
        for entry in record["competing_enzyme_entries"]:
            ref = entry["owner"]
            paths = [path for path, value in entries if value.get("ec") == "3.1.3.1"
                     and value.get("activity") == row["sign"] and value.get("value") == entry["value"]
                     and str(value.get("@ref")) == str(ref["reference_id"])]
            require(len(paths) == 1, "Signed enzyme observation is ambiguous or absent")
            found[n].append(observation(paths[0] + "/ec", paths[0] + "/@ref", ref["reference_id"],
                                        None, "explicit_enzyme"))
    return found


def lookup_pointer(record, pointer):
    value = record
    for part in pointer.split("/")[2:]:
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def resolve(field, ordinal, raw_records, reports, catalog):
    idx = int(field["field"].split("/")[1])
    raw = raw_records[idx]
    require(lookup_pointer(raw, field["field"]) is not None, "Raw field absent")
    obj = lookup_pointer(raw, field["owner"])
    ids = obj["@ref"] if isinstance(obj["@ref"], list) else [obj["@ref"]]
    ref = field["reference_id"]
    require(ref in map(str, ids), "Reference ID absent on exact field owner")
    items = [p for p, obj in nested_entries(raw, "Reference", f"/{idx}")
             if str(obj.get("@id")) == ref]
    require(len(items) == 1 and field["item"] in (None, items[0]), "Reference ID does not resolve uniquely")
    item = items[0]
    record = reports[f"/{idx}"]
    mentions = []
    for m in record["doi_occurrences"]:
        if m["role"] != "reference_doi" or m["reference_pointer"] != item:
            continue
        require(str(m["reference_id"]) == ref, "Different reference ID on a typed DOI")
        require(any(x["owner_pointer"] == field["owner"] and x["reference_id"] == ref
                    for x in record["record_internal_field_reference_links"]),
                "Case has no DOI-bearing field-reference link")
        doi = m.get("identity", {}).get("acquisition_doi")
        if doi is None:
            mentions.append({"literal": m["normalized_doi"], "pointer": m["pointer"], "acquisition_doi": None})
            continue
        key = catalog[doi]
        expected = dict(ordinal=ordinal, role="reference_doi", raw_key=m["normalized_doi"],
                        pointer=m["pointer"], identity_basis=m["identity"]["basis"], record_route="release")
        require(expected in key["citations"], "Library identity bound to another original, item or route")
        mentions.append(dict(literal=m["normalized_doi"], pointer=m["pointer"], acquisition_doi=doi,
                             basis=m["identity"]["basis"], highest=key["m1_highest"]))
    return {**field, "item": item, "mentions": mentions}


def summarize(rows):
    keys, levels, families = {}, Counter(), Counter()
    for row in rows:
        bindings = row["bindings"]
        field_keys = {m["acquisition_doi"]: m["highest"] for bind in bindings for m in bind["mentions"]
                      if m["acquisition_doi"]}
        keys.update(field_keys)
        families.update({f["family"] for f in bindings})
        best = next((x for x in RANK if x in field_keys.values()),
                    "bound_reference_without_acquisition_doi" if bindings else "unchecked")
        levels[best] += 1
    return dict(originals=len(rows), originals_by_strongest_field_source=dict(levels),
                originals_by_field_family=dict(families), distinct_acquisition_keys=len(keys),
                distinct_keys_by_highest=dict(Counter(keys.values())), field_keys=dict(sorted(keys.items())),
                checked_bindings=sum(len(r["bindings"]) for r in rows))


def audit(root, raw_path, only):
    directory = root / CASES_191
    index = json.loads(checked(directory / "index-191.json", INDEX_191))
    members = {r["ordinal"]: r for r in index["rows"] if only is None or r["ordinal"] == only}
    require(len(members) == (191 if only is None else 1), "Outside the enrolled 191 originals")
    reports = {n: json.loads(checked(directory / r["file"], r["report_sha256"])) for n, r in members.items()}
    records = {}
    for n, report in reports.items():
        identity(members[n], report)
        records[n] = {r["record_pointer"]: r for s in report["strains"] for r in s["records"]}
    native_cases = members.keys() & {NATIVE_SHAPE, NATIVE_STAIN}
    if native_cases:
        # The snapshot acquired this citation under a different original sharing
        # the exact same raw record and item. Keep both original identities.
        anchor = next(r for r in index["rows"] if r["ordinal"] == STOCK_ORIGINAL)
        source = json.loads(checked(directory / anchor["file"], anchor["report_sha256"]))
        identity(anchor, source)
        (stock_record,) = [rec for strain in source["strains"] for rec in strain["records"]
                           if rec["record_pointer"] == "/199"]
    selected = {int(key[1:]) for rec in records.values() for key in rec}
    if native_cases:
        selected.add(199)
    actual = {idx: raw for idx, raw in iter_records(raw_path) if idx in selected}
    require(actual.keys() == selected, "Missing selected raw record")
    fields = prior_bindings(root, members, reports, actual)
    if native_cases:
        for n, field in native_observations(root, members, actual):
            require(not records[n] and not fields[n], "Duplicate producer or direct field route")
            records[n] = {stock_record["record_pointer"]: stock_record}
            fields[n].append(field)
    catalog = load(root, "stock")["keys"]
    rows = []
    for n, member in members.items():
        pairs = [resolve(f, f.get("stock_citation_original", n), actual, records[n], catalog) for f in fields[n]]
        require(len({(p["field"], p["item"]) for p in pairs}) == len(pairs), "Duplicate field attribution")
        rows.append({**{k: member[k] for k in IDENTITY}, "bindings": pairs})
    return dict(rows=rows, summary=summarize(rows), inputs={k: v[1] for k, v in INPUTS.items()},
                case_index=INDEX_191, raw_sha256=RAW_SHA, science_credit=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ordinal", type=int, choices=[PILOT, NATIVE_STAIN])
    mode.add_argument("--pilot", type=Path)
    parser.add_argument("--native-pilot", type=Path)
    args = parser.parse_args()
    parent = args.out.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and stat.S_IMODE(parent.st_mode) == 0o700
            and parent.st_uid == os.getuid(), "Expected an owned private output directory")
    prior = []
    if args.pilot:
        require(args.native_pilot is not None, "Full run requires the verified separate producer pilot")
        prior = [json.loads(checked(args.pilot, PILOT_SHA)), json.loads(checked(args.native_pilot, NATIVE_PILOT_SHA))]
    result = audit(args.root, args.raw, args.ordinal)
    for saved in prior:
        (single,) = saved["rows"]
        require([r for r in result["rows"] if r["ordinal"] == single["ordinal"]] == [single],
                "Pilot changed in the full cohort")
    data = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()
    publish(args.out, data)
    print(digest(data), len(result["rows"]), result["summary"]["distinct_acquisition_keys"])


PILOT_SHA = "c3266e87cdf773578807b5ef94d404f285ef0c4f9c4a2f49eceb6103ce877b85"
NATIVE_PILOT_SHA = "b68e9e608d609d5798d040c36e7f506bd1ecd2fa7544bfe79a35826a4187f163"

if __name__ == "__main__":
    main()
