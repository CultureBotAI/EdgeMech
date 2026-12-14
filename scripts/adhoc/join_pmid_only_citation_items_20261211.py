"""Join audited BacDive citation items to saved MED responses for #321, 2026-12-11.

Read frozen source JSON, citation objects, the dated holdings and saved public
identifier evidence. Emit private gzip JSON, one row per native citation item.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_same_item_pmids_20261209 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes, require
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_pmid_only_items_20261211 import RECORDS, citation_items, same_json

PILOT = "36421919"
PINS = {
    "items": "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6",
    "roster": "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
    "holdings": "e586b36db125926de6396a7b7b76f54dea22c1be66113e8cfe6824ae5d19c25f",
    "prior": "1ae7b69465c191bb9dffff6b5897349ebc796f114c9873a3ae7a2d40fae4ae41",
    "retained": "e01a1cc59b7558ba4cce49c7dd294df8d8c811272fd03a33eb85ed1f0babc903",
}
PROVIDER = {
    "pilot": "0f599ca69b07371dfce0bc5806e55af6d92977267b3e4c18ed3a426b523ad19b",
    "full": "d1eadec68862f861bb81acd46227a420d3e84f06e4ebad094f47f07af3a4f8b2",
}


def verify_native(raw, selected):
    by_record = defaultdict(dict)
    for row in selected:
        pointer = row["item"]
        group = by_record[int(pointer.split("/")[1])]
        require(pointer not in group, "Duplicate native item")
        group[pointer] = row
    visited = set()
    count = 0
    for index, record in iter_records(raw):
        count += 1
        if index not in by_record:
            continue
        for path, role, item in citation_items(record, index):
            if path not in by_record[index]:
                continue
            row = by_record[index][path]
            fields = {k: item[k] for k in ("pubmed", "Pubmed-ID") if k in item}
            require(
                role == row["source_role"]
                and type(record["General"]["BacDive-ID"]) is int
                and same_json(record["General"]["BacDive-ID"], row["bacdive_id"])
                and same_json(fields, row["pmid_fields"])
                and all(
                    type(v) in (str, int) and str(v).strip().isascii() and str(v).strip().isdigit()
                    for v in fields.values()
                )
                and {str(int(v)) for v in fields.values()} == set(row["pmids"])
                and len(row["pmids"]) == 1,
                "Native record, role or PMID field differs",
            )
            visited.add(path)
    require(count == RECORDS and len(visited) == len(selected), "Incomplete native check")


def page_index(provider, responses, retained):
    sources = {p["sha256"]: ("lite", responses / p["file"]) for p in provider["pages"]}
    for line in retained.splitlines():
        pin, filename = line.split("  ", 1)
        require(pin not in sources, "Duplicate response digest")
        sources[pin] = ("retained", Path(filename))
    wanted = provider["by_pmid"]
    lookup = defaultdict(dict)
    pages = {}
    for pin, (origin, path) in sources.items():
        if not any(pin in case["med_doi_by_response_sha256"] for case in wanted.values()):
            continue
        records = json.loads(checked(path, pin))["resultList"]["result"]
        pages[pin] = {"origin": origin, "file": path.name}
        for i, record in enumerate(records):
            pmid = record.get("pmid")
            if record.get("source") != "MED" or pmid not in wanted:
                continue
            require(
                record.get("id") == pmid and pin not in lookup[pmid],
                "Duplicate or mismatched MED identity",
            )
            lookup[pmid][pin] = {
                "result_pointer": f"/resultList/result/{i}",
                "reported_doi": record.get("doi"),
            }
    for pmid, case in wanted.items():
        raw = {pin: obs["reported_doi"] for pin, obs in lookup[pmid].items()}
        require(same_json(raw, case["med_doi_by_response_sha256"]), "MED page evidence differs")
    return lookup, pages


def held(key, roster, resources):
    if key is None or key not in roster:
        return None
    entry = resources.get(key, {})
    return {host: sorted({o["kind"] for o in entry.get(host, [])}) for host in ("m1", "m5")}


def project(row, case, evidence, roster, resources, prior):
    pmid = row["pmids"][0]
    keys = case["normalized_reported_dois"]
    key = None
    if case["status"] == "one_reported_doi":
        require(len(keys) == 1, "Ambiguous DOI in single-key result")
        key = keys[0]
    require(
        sorted(set(keys) & roster) == case["keys_in_literal_bacdive_roster"],
        "DOI membership differs from literal roster",
    )
    exceptions = []
    for ex in row["external_attributions"]:
        old = prior[ex["pointer"]]
        require(
            (old["source_pmid"], old["attributed_doi"], old["raw_value"])
            == (pmid, ex["external_doi"], ex["raw_field_value"]),
            "Previous external attribution differs",
        )
        exceptions.append(
            {
                **ex,
                "source_url": old["attribution_url"],
                "matches_med_key": key == ex["external_doi"].lower(),
            }
        )
    require(
        sorted({v["external_doi"].lower() for v in exceptions})
        == case["previous_external_attributions"],
        "Provider prior attribution differs",
    )
    return {
        "bacdive_id": row["bacdive_id"],
        "raw_record_pointer": "/" + row["item"].split("/")[1],
        "item_pointer": row["item"],
        "source_role": row["source_role"],
        "native_pmid_fields": row["pmid_fields"],
        "pmid": pmid,
        "med_status": case["status"],
        "med_results_by_page_sha256": evidence,
        "unambiguous_med_doi": key,
        "in_literal_doi_roster": None if key is None else key in roster,
        "held_kinds_16_utc": held(key, roster, resources),
        "prior_external": exceptions,
    }


def build(args):
    pilot = args.phase == "pilot"
    pins = {**PINS, "raw": RAW_SHA, "provider": PROVIDER[args.phase]}

    def data(name):
        return checked(getattr(args, name), pins[name])

    items = json.loads(gzip.decompress(data("items")))
    roster = set(gzip.decompress(data("roster")).decode().splitlines())
    provider = json.loads(data("provider"))
    require(
        items["raw_sha256"] == RAW_SHA
        and provider["source_items_sha256"] == pins["items"]
        and provider["retained_manifest_sha256"] == pins["retained"]
        and provider["literal_roster_sha256"] == pins["roster"]
        and len(roster) == 84671,
        "Inputs refer to different datasets",
    )
    selected = [x for x in items["rows"] if not pilot or PILOT in x["pmids"]]
    pmids = {p for r in selected for p in r["pmids"]}
    require(
        len(selected) == (1 if pilot else 1827) and pmids == provider["by_pmid"].keys(),
        "Provider or native item membership differs",
    )
    verify_native(args.raw, selected)
    evidence, pages = page_index(provider, args.responses, data("retained").decode())
    resources = json.loads(data("holdings"))["resources"]
    prior = {e["pointer"]: e for e in json.loads(data("prior"))["malformed_doi_fields"]}
    rows = [
        project(
            r, provider["by_pmid"][r["pmids"][0]], evidence[r["pmids"][0]], roster, resources, prior
        )
        for r in selected
    ]
    return report(args.phase, pins, rows, pages)


def report(phase, pins, rows, pages):
    by_role = defaultdict(Counter)
    for row in rows:
        by_role[row["source_role"]][row["med_status"]] += 1
    return {
        "phase": phase,
        "inputs": pins,
        "rows": rows,
        "pages": pages,
        "items_by_role_and_med_status": by_role,
        "distinct_pmids": len({r["pmid"] for r in rows}),
        "distinct_native_records": len({r["bacdive_id"] for r in rows}),
    }


def verify_pilot(control, full):
    rows = [r for r in full["rows"] if r["pmid"] == PILOT]
    require(len(rows) == 1, "Missing or ambiguous pilot item")
    pages = {p: full["pages"][p] for p in rows[0]["med_results_by_page_sha256"]}
    pins = {**full["inputs"], "provider": PROVIDER["pilot"]}
    require(
        same_json(control, report("pilot", pins, rows, pages)),
        "Saved control differs from full source and MED join",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINS, "raw", "provider", "responses", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=PROVIDER.keys(), required=True)
    args = parser.parse_args()
    result = build(args)
    if args.phase == "full":
        control = json.loads(gzip.decompress((args.output / "pilot.json.gz").read_bytes()))
        verify_pilot(control, result)
    output = gzip_bytes((json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode())
    publish(args.output / (args.phase + ".json.gz"), output)


if __name__ == "__main__":
    main()
