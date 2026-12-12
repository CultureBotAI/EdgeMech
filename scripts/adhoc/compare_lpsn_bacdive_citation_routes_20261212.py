"""Compare frozen LPSN endpoints, BacDive item-owned identifiers and portable selectors.

2026-12-12. Pass --manifest PATH pointing to a JSON object whose endpoints,
items, med, selectors and roster entries each contain a local path (relative to
the manifest or absolute) and sha256 of its saved bytes. Endpoints and MED use
the headerless September LPSN endpoint and MED binding formats. Items and roster
use the headed native DOI-position and v10 work tables. Selectors use the
saved M1 v10 comparison JSON. Only its typed selector evidence is used.

Run with --pilot-ordinal ORDINAL --out PILOT.json.gz. Inspect the saved row,
then repeat with --verified-pilot PILOT.json.gz --out FULL.json.gz. Output
contains physical endpoint rows, per-PMID source witnesses and endpoint counts.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

INPUTS = {"endpoints", "items", "med", "selectors", "roster"}
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot(manifest):
    spec = json.loads(manifest.read_text())
    require(set(spec) == INPUTS, "Expected five named input pins")
    data, pins = {}, {}
    for key, entry in spec.items():
        raw = (manifest.parent / entry["path"]).read_bytes()
        pins[key] = hashlib.sha256(raw).hexdigest()
        require(pins[key] == entry["sha256"], f"Changed {key} input")
        data[key] = raw
    return data, pins


def table(raw, header=False):
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.decompress(raw)
    reader = csv.DictReader if header else csv.reader
    return reader(io.StringIO(raw.decode(), newline=""), delimiter="\t")


def index_endpoints(raw):
    records, taxa = {}, defaultdict(lambda: defaultdict(list))
    for key, literal, ordinal, occurrence, digest, taxon, match, _, _ in table(raw):
        kind, identifier = key.split(":", 1)
        require(literal.translate(ASCII_LOWER) == key and match == "exact", "Endpoint mismatch")
        require(kind in {"doi", "pmid"} and ordinal not in records, "Invalid or repeated endpoint")
        records[ordinal] = (literal, occurrence, digest, taxon, kind, identifier)
        if kind == "doi":
            taxa[taxon][identifier].append(ordinal)
    return records, taxa


def index_med(raw, records):
    prior = defaultdict(dict)
    for doi, route, literal, ordinal, occurrence, digest, taxon, group, status, _ in table(raw):
        require(
            records[ordinal][:4] == (literal, occurrence, digest, taxon), "MED identity mismatch"
        )
        if route == "matched_med_pair":
            require(
                records[ordinal][4] == "pmid" and group == "historical_med_match" and status,
                "Invalid historical PMID binding",
            )
            require(doi not in prior[ordinal], "Repeated historical binding")
            prior[ordinal][doi] = status
        else:
            require(
                route == "literal_doi" and records[ordinal][4:] == ("doi", doi),
                "Invalid historical literal DOI route",
            )
    return prior


def index_works(raw):
    works = {}
    for row in table(raw, header=True):
        doi = row["doi"]
        require(doi not in works, "Repeated roster DOI")
        works[doi] = {
            "literal": bool(
                int(row["literal_numbered_reference_mentions"])
                or int(row["literal_bibliography_mentions"])
            ),
            "membership": row["membership"],
        }
    return works


def index_items(raw, works, wanted):
    owned = defaultdict(lambda: defaultdict(list))
    for row in table(raw, header=True):
        doi = row["doi"]
        pmids = json.loads(row["valid_pmids_json"])
        require(works[doi]["literal"], "Item absent from literal roster")
        if row["pair_status"] != "paired":
            require(row["pair_status"] == "missing_pmid" and not pmids, "Unexpected PMID status")
            continue
        require(
            len(pmids) == 1 and isinstance(pmids[0], str) and pmids[0].isdigit(),
            "Expected one item-owned PMID",
        )
        if pmids[0] in wanted:
            owned[pmids[0]][doi].append(
                {
                    key: row[key]
                    for key in (
                        "role",
                        "record_index",
                        "bacdive_id",
                        "item_pointer",
                        "doi_pointer",
                        "reference_id",
                        "raw_doi_token",
                        "start_char",
                        "end_char",
                        "pmid_fields_json",
                    )
                }
            )
    return owned


def index_selectors(raw, works, roster_pin):
    evidence = json.loads(raw)
    require(evidence["table_sha256"] == roster_pin, "Selectors refer to another roster")
    result, seen = defaultdict(dict), set()
    for row in evidence["results"]:
        pmid, doi = row["pmid"], row["doi"]
        require(
            doi not in seen and works[doi]["literal"] == row["literal_overlap"],
            "Duplicated selector or literal-role mismatch",
        )
        seen.add(doi)
        result[pmid][doi] = {
            key: row[key]
            for key in (
                "route",
                "external_doi_evidence",
                "numbered_title_evidence",
                "literal_overlap",
                "source_spellings",
            )
        }
    return result


def med_relation(keys, prior):
    if not keys:
        return "no_comparison_pair"
    if not prior:
        return "no_prior_med_pair"
    if keys == set(prior):
        return "agree"
    return "partial_overlap" if keys.intersection(prior) else "disagree"


def compare(data, pins, selected=None):
    records, taxa = index_endpoints(data["endpoints"])
    prior = index_med(data["med"], records)
    works = index_works(data["roster"])
    chosen = records if selected is None else {selected: records[selected]}
    wanted = {row[5] for row in chosen.values() if row[4] == "pmid"}
    owned = index_items(data["items"], works, wanted)
    selectors = index_selectors(data["selectors"], works, pins["roster"])
    output, witnesses, counts = [], {}, defaultdict(Counter)
    for ordinal, (literal, occurrence, digest, taxon, kind, key) in chosen.items():
        row = {
            "ordinal": ordinal,
            "endpoint": literal,
            "occurrence_id": occurrence,
            "row_sha256": digest,
            "taxon": taxon,
        }
        if kind == "doi":
            match = works.get(key)
            row["roster"] = match
            counts["doi_endpoint"][
                "absent" if match is None else ("literal" if match["literal"] else "external_only")
            ] += 1
        else:
            native = owned.get(key, {})
            external = selectors.get(key, {})
            med = prior.get(ordinal, {})
            alternatives = taxa.get(taxon, {})
            row.update(
                prior_med=med,
                item_med=med_relation(set(native), med),
                selector_med=med_relation(set(external), med),
                same_taxon_doi_endpoints=alternatives,
            )
            pairs = {}
            for doi in sorted(native.keys() | external.keys() | med.keys()):
                pairs[doi] = {
                    "item": doi in native,
                    "selector": doi in external,
                    "med": doi in med,
                    "same_taxon_ordinals": alternatives.get(doi, []),
                }
            row["pairs"] = pairs
            witnesses[key] = {"items_by_doi": native, "selectors_by_doi": external}
            for field in ("item_med", "selector_med"):
                counts[field][row[field]] += 1
            counts["pmid_endpoint"][
                ("item" if native else "no_item")
                + "/"
                + ("selector" if external else "no_selector")
            ] += 1
        output.append(row)
    return {
        "input_sha256": pins,
        "scope": "Identifier correspondence across dated sources. "
        "Same-taxon checks use physical LPSN DOI endpoints. Historical MED evidence is "
        "limited to the saved binding table. No new field attribution or assessment.",
        "endpoint_counts": counts,
        "endpoints": output,
        "pmid_witnesses": witnesses,
    }


def encoded(report):
    return gzip.compress(
        json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(),
        compresslevel=6,
        mtime=0,
    )


def publish(path, content):
    # Link the finished private file only if this destination is still free.
    with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(content)
        temp.flush()
        os.link(temp.name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--pilot-ordinal", required=True)
    parser.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data, pins = snapshot(args.manifest)
    pilot = compare(data, pins, args.pilot_ordinal)
    result = encoded(pilot)
    if args.verified_pilot:
        require(result == args.verified_pilot.read_bytes(), "Supplied pilot differs from replay")
        full = compare(data, pins)
        (row,) = pilot["endpoints"]
        require(
            [r for r in full["endpoints"] if r["ordinal"] == args.pilot_ordinal] == [row],
            "Physical pilot differs in full report",
        )
        require(
            all(full["pmid_witnesses"][p] == v for p, v in pilot["pmid_witnesses"].items()),
            "Pilot source evidence differs in full report",
        )
        result = encoded(full)
    publish(args.out, result)


if __name__ == "__main__":
    main()
