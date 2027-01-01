"""Join Task166 direct bindings, saved reader evidence and 06 UTC stock measurements.

EdgeMech #321, 2026-12-12. Supply the private evidence root and an output
directory. Run the pilot, reopen its saved result, then run the full comparison.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

FILES = {
    "bindings": ("historical-bacdive-release-field-772-20261212/authored-and-historical-minimum.tsv",
                 "36189a30ad468d3b4182a50f6f524040c01afed4f6d82048cdd1957038c9cc58"),
    "census": ("task166-citation-attachment-281-20261212/index-772.tsv",
               "5138e01a849deea4918ca6cb1b14e6924e78ca89f224769e71cd467b9941a56b"),
    "reading": ("task126-public-case-work-reading-261-20261211/case-work.tsv",
                "1bcfbc3b867b4411b774fd112b1b86ddae053c4a3731bf83a8a20e31516d932c"),
    "case166": ("task166-census-281-20261212/handoff/PUBLIC-TASK166-RETURN.json",
                "09cf92f9f0ee52e1e434f92ed0e88a9f573512b3fc32b9ccd069177a6f6e1c57"),
    "aliases": ("bacdive-work-occurrence-index-20261212/verified/summary.json",
                "c96a8abcea4459809ddd4b44f2a006890376bee33b8046683bc3e34af91cbe97"),
    "m1": ("library-bacdive-availability-0600-20261212/m1-full.json",
           "8215dd0819014c41c783c65055860f9219c190e3653f0f66a741a8d02e8d8bfb"),
    "m5": ("library-bacdive-availability-0600-20261212/m5-full.json",
           "ac55675ff78bd9e60ebf332c37d01a2a5810cb4284ccf368ab3b21c7e147e9d4"),
}
BARBERAN = "10.1128/msphere.00237-17"
PILOT = ("3221198", BARBERAN)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pinned(root, name):
    path, sha = FILES[name]
    data = (root / path).read_bytes()
    require(digest(data) == sha, f"Input hash mismatch for {path}")
    return data.decode()


def table(text):
    return csv.DictReader(io.StringIO(text), delimiter="\t")


def reader_evidence(root, census, bindings):
    evidence = {}
    for row in table(pinned(root, "reading")):
        original = census[row["ordinal"]]
        require(all(row[k] == original[k] for k in ("occurrence_id", "row_sha256")), "Reading identity mismatch")
        key = (row["ordinal"], row["doi"])
        require(key not in evidence, "Duplicate reading evidence")
        evidence[key] = (row["personal_body"], row["personal_complete_abstract"])
    case = json.loads(pinned(root, "case166"))["case"]
    ordinal = str(case["ordinal"])
    original = census[ordinal]
    require(case["identity"] == {"occurrence_id": original["occurrence_id"],
                                 "release_row_sha256": original["row_sha256"]}, "Task166 identity mismatch")
    require(case["actual_reader_extent"]["assessor"]["external_article_abstract_or_full_upstream_reads"] is False,
            "Task166 assessor extent differs")
    owned = [(literal, work) for n, literal, work in bindings if n == ordinal]
    require(len(owned) == 1 and owned[0][0] == case["source_contract"].get("field_DOI"),
            "Task166 field DOI differs from its direct binding")
    key = (ordinal, owned[0][1])
    require(key not in evidence, "Task166 binding already has a previous reading entry")
    evidence[key] = ("EXPLICITLY_UNREAD", "EXPLICITLY_UNREAD")
    return evidence


def resources(root, aliases):
    holdings = defaultdict(set)
    times = {}
    for host in ("m1", "m5"):
        report = json.loads(pinned(root, host))
        require(report["host"] == host and report["only_doi"] is None
                and report["selected_roster_keys"] == 84671, "Not the complete typed host measurement")
        times[host] = report["finished"]
        verified = [r for r in report["objects"] if r["state"] == "verified_local_bytes"]
        require(any(BARBERAN in r["matching_dois"] and r["kind"] == "fulltext" and r["size_bytes"] == 141076
                    and r["object_sha256"] == "4c1b88c218fe1ea3853ea9eb66cac2f8593b26fa65c78a649ce0b54112dd1489"
                    for r in verified), f"Missing verified {host} control")
        for item in verified:
            for key in item["matching_dois"]:
                holdings[(host, aliases.get(key, key))].add(item["kind"])
    return holdings, times


def join_rows(root, pilot):
    aliases = json.loads(pinned(root, "aliases"))["documented_aliases"]
    census = {r["ordinal"]: r for r in table(pinned(root, "census"))}
    bindings = list(csv.reader(io.StringIO(pinned(root, "bindings")), delimiter="\t"))
    evidence = reader_evidence(root, census, bindings)
    holdings, times = resources(root, aliases)
    rows = []
    binding_keys = set()
    for original, literal, work in bindings:
        key = (original, work)
        if pilot and key != PILOT:
            continue
        require(key not in binding_keys and aliases.get(literal, literal) == work, "Duplicate pair or alias mismatch")
        binding_keys.add(key)
        role = census[original]["census_role"]
        if role == "historical_only":
            require(key not in evidence, "Historical row has authored reader evidence")
            body = abstract = "HISTORICAL_READING_NOT_MEASURED"
        else:
            body, abstract = evidence[key]
        row = {"ordinal": int(original), "occurrence_id": census[original]["occurrence_id"],
               "row_sha256": census[original]["row_sha256"], "role": role, "literal_doi": literal, "work": work,
               "assessor_body": body, "assessor_complete_abstract": abstract}
        for host in ("m1", "m5"):
            kinds = holdings[(host, work)]
            row[host + "_verified_kinds"] = sorted(kinds)
            row[host + "_body"] = bool(kinds & {"pdf", "fulltext"})
        rows.append(row)
    if not pilot:
        require(binding_keys >= evidence.keys(), "A predecessor reading pair was dropped")
    return rows, times


def summarize(rows):
    available = [r for r in rows if r["m1_body"] or r["m5_body"]]
    return {"originals": len({r["ordinal"] for r in rows}), "pairs": len(rows),
            "literal_keys": len({r["literal_doi"] for r in rows}), "works": len({r["work"] for r in rows}),
            "either_body_pairs": len(available), "either_body_works": len({r["work"] for r in available}),
            "m1_body_pairs": sum(r["m1_body"] for r in rows), "m5_body_pairs": sum(r["m5_body"] for r in rows),
            "assessor_body": dict(Counter(r["assessor_body"] for r in rows)),
            "assessor_complete_abstract": dict(Counter(r["assessor_complete_abstract"] for r in rows))}


def run(root, out, phase):
    pilot, times = join_rows(root, True)
    require(len(pilot) == 1 and pilot[0]["m1_body"] and pilot[0]["m5_body"]
            and pilot[0]["assessor_body"] == "CONFIRMED_SELECTED_TEXT"
            and pilot[0]["assessor_complete_abstract"] == "ZERO_CASE_WIDE", "Pilot readback failed")
    raw = encoded({"pair": pilot[0], "host_cutoffs": times})
    if phase == "pilot":
        save_once(out / "pilot.json", raw)
        return
    require((out / "pilot.json").read_bytes() == raw, "Saved pilot differs")
    rows, cutoffs = join_rows(root, False)
    require(cutoffs == times and [r for r in rows if (str(r["ordinal"]), r["work"]) == PILOT] == pilot,
            "Full comparison differs from pilot")
    historical = [r for r in rows if r["role"] == "historical_only"]
    authored = [r for r in rows if r["role"] != "historical_only"]
    save_once(out / "full.json", encoded({"host_cutoffs": times, "inputs": FILES, "rows": rows,
              "combined": summarize(rows), "historical_only": summarize(historical), "authored": summarize(authored)}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    run(args.root, args.out, args.phase)
