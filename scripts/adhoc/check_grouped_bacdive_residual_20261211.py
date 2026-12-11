"""Reopen release identities for Task104 residual accounting, 2026-12-11.

Use frozen group receipts and census triples to write ID-only scheduling TSVs.
The single-original pilot follows the same full-member verification path.
"""

import argparse
import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from bacdive_activity_field_citations_20261211 import MEMBER, RELEASE
from bacdive_direct_field_population_20261211 import protected
from bacdive_private_report_20261210 import publish
from check_bacdive_2000003_sources_20261211 import read, triples
from compare_bacdive_2000002_coverage_20261211 import key
from group_bacdive_source_references_20261211 import BASE, PREVIOUS
from kg_microbe_curation.identity import occurrence_id
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

GROUP = "bacdive-grouped-reference-routes-20261211/verified/full.json"
GROUP_SHA = "05819e6d792a3ad1c71f62a45f3b3751e63b50d4041828aa56307318692a423c"


def identify(kg, target):
    wanted = {int(t[0]): t for t in target}
    require(len(wanted) == len(target), "Conflicting occurrence triples")
    found = {}
    hasher = hashlib.sha256()
    member = "merged-kg_edges.tsv"
    with (kg / "data/merged/20260929" / member).open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        cols = header.rstrip().split(b"\t")
        source, pred = cols.index(b"primary_knowledge_source"), cols.index(b"predicate")
        for n, line in enumerate(stream, 1):
            hasher.update(line)
            if n in wanted:
                cells = line.rstrip(b"\r\n").split(b"\t")
                pin = digest(line)
                uid = occurrence_id(manifest_sha256=RELEASE, member=member, member_sha256=MEMBER,
                                    row_number=n, row_sha256=pin)
                require((str(n), uid, pin) == wanted[n] and cells[source] == b"infores:bacdive",
                        "Raw physical row does not match prior census triple")
                found[wanted[n]] = cells[pred].decode()
    require(hasher.hexdigest() == MEMBER and found.keys() == target, "Missed a member or original")
    return found


def rows(found, target):
    return ("ordinal\toccurrence_id\trow_sha256\tpredicate\n" +
            "".join("\t".join((*t, found[t])) + "\n" for t in sorted(target, key=lambda x: int(x[0])))).encode()


def run(args):
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = json.loads(checked_file(args.root / BASE / "verified/verification.json", PREVIOUS))
    group = json.loads(checked_file(args.root / GROUP, GROUP_SHA))
    covered = triples(args.root, "mapped", 206) | {key(row) for row in previous["coverage"]["reviewed"]}
    covered.update(key(row) for row in group["reviewed"] if row["resolved_position"])
    primary = triples(args.root, "primary", 259)
    require(covered <= primary <= triples(args.root, "census", 728) and len(covered) == 249, "Wrong census")
    remaining = primary - covered
    pilot = {min(remaining, key=lambda t: int(t[0]))}
    pilot_file = args.out / "pilot.tsv"
    if not args.verified_pilot:
        data = rows(identify(args.kg, pilot), pilot)
        publish(pilot_file, data)
        print(digest(protected(pilot_file)))
        return
    checked = checked_file(pilot_file, args.verified_pilot)
    operands = [json.loads(read(args.root, "subclass"))["rows"],
                list(csv.DictReader(read(args.root, "environment").decode().splitlines(), delimiter="\t")),
                json.loads(read(args.root, "enzymes"))["rows"]]
    prior_extra = {key(row) for entries in operands for row in entries}
    require(len(prior_extra) == sum(map(len, operands)) == 1332 and prior_extra.isdisjoint(remaining),
            "Post-baseline extras overlap or duplicate")
    found = identify(args.kg, remaining | prior_extra)
    require(rows(found, pilot) == checked, "Physical pilot did not reproduce")
    grouped = Counter({p: r["mapped"] for p, r in group["families"].items()})
    before = json.loads(read(args.root, "prior_union"))["physical"]
    grouped["METPO:2000002"] = before["resulting_total"] - before["prior_total"]
    grouped[previous["predicate"]] = previous["coverage"]["physical"]["family"]
    old_extra = Counter(found[t] for t in prior_extra)
    require(old_extra.keys().isdisjoint(grouped), "Earlier extra source map overlaps grouped predicates")
    grouped.update(old_extra)
    counts = {}
    for row in csv.DictReader(read(args.root, "predicates").decode().splitlines(), delimiter="\t"):
        pred = row["predicate"]
        count = int(row["unmapped_through_898"]) - grouped.pop(pred, 0)
        require(count >= 0, "Negative residual count")
        if count:
            counts[pred] = count
    require(not grouped and sum(counts.values()) == group["physical_remaining"] == 277874
            and all(found[t] in counts for t in remaining), "Residual census and population disagree")
    publish(args.out / "remaining-census.tsv", rows(found, remaining))
    data = "predicate\tunmapped_originals\n" + "".join(f"{k}\t{v}\n" for k, v in sorted(counts.items()))
    publish(args.out / "residual-by-predicate.tsv", data.encode())
    print(len(remaining), len(counts), sum(counts.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot")
    os.umask(0o077)
    run(parser.parse_args())
