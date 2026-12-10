"""Join #607's opposed signed release rows to their own raw observations, 2026-12-10.

Inputs are the accepted pair roster, September BacDive source and DOI catalogue.
Write one private pair or the full private inventory. A citation is a lead only.
"""

import argparse
import hashlib
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import private_read
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

ROSTER_SHA = "a04c34c7abbe272d2009830ddf9c8a146a68e674d45e5755b18bcda8fdd08e7d"
CATALOG_SHA = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
SIGNS = ("positive", "negative")


def reference_key(value):
    if type(value) in (int, str) and str(value).strip().isascii() and str(value).strip().isdigit():
        return str(int(str(value).strip()))
    return None


def record_dois(db, index):
    return [dict(row) for row in db.execute(
        """SELECT pointer, role, reference_pointer, normalized_doi, raw_token, start_char, end_char
           FROM doi_occurrences WHERE record_index = ? ORDER BY pointer, start_char, end_char""", (index,)
    )]


def load_catalog(db, path, expected):
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == expected, "Unexpected DOI catalogue")
    db.deserialize(content)
    db.execute("PRAGMA query_only=ON")


def morphology_fields(record, index, dois, field_name, signs, normalize):
    """Resolve each signed cell-morphology observation's own references within its raw record."""
    prefix = f"/{index}"
    by_pointer = defaultdict(list)
    for doi in dois:
        if doi["role"] == "reference_doi":
            by_pointer[doi["reference_pointer"]].append(doi)
    refs = defaultdict(list)
    for pointer, item in nested_entries(record, "Reference", prefix):
        key = reference_key(item.get("@id"))
        if key is not None:
            refs[key].append({"pointer": pointer, "doi_mentions": by_pointer[pointer],
                              "pubmed": item.get("pubmed"), "catalogue": item.get("catalogue"),
                              "doi_or_url": item.get("doi/url")})
    observations = {sign: [] for sign in signs}
    other_values = []
    for section, morphology in nested_entries(record, "Morphology", prefix):
        for pointer, field in nested_entries(morphology, "cell morphology", section):
            if field_name not in field:
                continue
            value = field[field_name]
            sign = normalize(value)
            if sign not in observations:
                other_values.append({"pointer": pointer + "/" + field_name, "raw_value": value})
                continue
            raw_refs = field.get("@ref")
            ids = raw_refs if isinstance(raw_refs, list) else [raw_refs]
            bindings = []
            for raw_id in ids:
                items = refs.get(reference_key(raw_id), [])
                status = {0: "unresolved", 1: "unique"}.get(len(items), "ambiguous")
                bindings.append({"raw_id": raw_id, "resolution": status, "items": items})
            observations[sign].append({"field_pointer": pointer + "/" + field_name, "raw_value": value,
                                       "reference_field": pointer + "/@ref" if "@ref" in field else None,
                                       "raw_references": raw_refs, "bindings": bindings})
    return observations, other_values


def bind_pair(record, index, member, dois):
    """Resolve each Gram observation's own reference IDs within this record only."""
    def gram_sign(value):
        return value.strip().lower() if isinstance(value, str) else None

    observations, other_values = morphology_fields(record, index, dois, "gram stain", SIGNS, gram_sign)
    return {"bacdive_id": member["bacdive_id"], "raw_index": index, "originals": member["occurrences"],
            "observations": observations, "other_gram_values": other_values, "record_doi_mentions": dois}


def summary(pairs):
    result = {}
    for sign in SIGNS:
        counts = Counter()
        distinct_dois = set()
        for pair in pairs:
            originals = len(pair["originals"][sign])
            fields = pair["observations"][sign]
            bindings = [b for f in fields for b in f["bindings"]]
            keys = {d["normalized_doi"] for b in bindings if b["resolution"] == "unique"
                    for item in b["items"] for d in item["doi_mentions"]}
            counts["release_occurrences"] += originals
            counts["raw_observations"] += len(fields)
            counts["occurrences_with_matching_field"] += originals * bool(fields)
            counts["occurrences_with_field_doi"] += originals * bool(keys)
            counts["occurrences_with_unresolved_or_ambiguous_reference"] += originals * any(
                not f["bindings"] or any(b["resolution"] != "unique" for b in f["bindings"]) for f in fields
            )
            distinct_dois.update(keys)
        result[sign] = {**counts, "distinct_field_doi_keys": len(distinct_dois)}
    return result


def run(args):
    roster = authenticated_json(args.roster, ROSTER_SHA)
    members = {r["bacdive_id"]: r for r in roster["opposed_subjects"]}
    require(args.pilot_id in members, "Pilot is outside the frozen opposed-subject roster")
    selected = members if args.verified_canary else {args.pilot_id: members[args.pilot_id]}
    pairs = {}
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, args.catalog, CATALOG_SHA)
        db.row_factory = sqlite3.Row
        for index, record in iter_records(args.raw):
            strain = record["General"]["BacDive-ID"]
            if strain not in selected:
                continue
            indices = [r[0] for r in db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (strain,))]
            require(indices == [index] and strain not in pairs, "Raw/catalogue strain identity is ambiguous")
            pairs[strain] = bind_pair(record, index, selected[strain], record_dois(db, index))
    require(pairs.keys() == selected.keys(), "Missing raw records")
    inputs = {"opposition_roster": ROSTER_SHA, "raw_bacdive": RAW_SHA, "doi_catalog": CATALOG_SHA}

    def report(phase, rows):
        return {"phase": phase, "inputs": inputs, "pairs": rows, "summary": summary(rows),
                "scientific_review_increment": 0}

    pilot = report("canary", [pairs[args.pilot_id]])
    if args.verified_canary:
        require(private_read(args.verified_canary) == encoded(pilot), "Previously saved pilot must match")
        result = report("full", [pairs[key] for key in sorted(pairs)])
        result["canary_sha256"] = hashlib.sha256(encoded(pilot)).hexdigest()
    else:
        result = pilot
    data = encoded(result)
    save_once(args.output, data)
    require(private_read(args.output) == data, "Private inventory readback differs")
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "raw", "catalog", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot-id", type=int, required=True)
    parser.add_argument("--verified-canary", type=Path)
    print(run(parser.parse_args()))
