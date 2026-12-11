"""Join 727 dated census occurrences to their offline citation reports, 2026-12-11.

Inputs are the physical release, frozen scope, previous private indexes and retained
lookup reports. Write only private source-accounting files; do not acquire sources.
"""

import argparse
import csv
import io
import json
import re
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from attach_historical_bacdive_citations_77_20261211 import raw_mentions, role_summary, triple
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import encoded

EXACT = "task103-census-236-20261211/handoff/exact-727.tsv"
AUTH = "task103-citation-attachment-236-20261211"
HIST = "task102-historical-bacdive-citations-77-20261211"
PINS = {
    EXACT: "f0417cc74a085f2fd5054f03c808cb6c90a35d2dc89d12a4c6b80a27d240e353",
    f"{AUTH}/case-index-236.tsv": "f8c2d66859a324d283a179a309b0777f01987e9cac20bbd01ddfd702441a7874",
    f"{AUTH}/resolved-236-relative.sha256": "c6a682924be9db191d6d43091655ac224696b83de72297e148ee91bf20927a14",
    f"{HIST}/index-77.json": "5b0af5f3078e5cd87dce2967080794ec1bdb640dc0c44f3254f1ec3feda2693b",
}
SUPPLEMENTS = {
    "task101-citation-attachment-230-20261211/verified/HANDOFF.sha256": "67091e6164ccc993cb73c04d52abe6da997ae7c0550c0fb629472772411768c4",
    "task102-citation-attachment-233-20261211/HANDOFF.sha256": "90e122d8f687e354f80b09b2abf7abda23fd5b14b09e96499274c49e5a0f823a",
    f"{AUTH}/HANDOFF.sha256": "40844913fb8fe036fa5d5ae85b0ca661c424a26f933192c60d834c9a8f338f0c",
    f"{HIST}/HANDOFF.sha256": "3a18793f6e50444d6d0b730c36ba08af3319bf1be41c869f67202dca632491fa",
}
PILOT = 16836090
EMBEDDED = 8143194
REUSE = {
    EMBEDDED: (
        "microbedecoder-assembly-bacdive-8143194/strain-bound.json",
        "82e0464256d9820f897bace7a0702c72bdac15a7065b300a26ed496bbc6b20cf",
    ),
    16836090: (
        "wei-gu-publication-endpoints-20261210/by-ordinal/16836090.json",
        "7ce051bee0f96f1397e6e9683db95044267701152e8c7d7ac9a4d3d31c1ca390",
    ),
    16837279: (
        "wei-gu-publication-endpoints-20261210/by-ordinal/16837279.json",
        "d1c3e4d3bffce034b89b3be15915bed446e8dd820db646cc787c6aba4bc5d562",
    ),
    16837326: (
        "wei-gu-publication-endpoints-20261210/by-ordinal/16837326.json",
        "2f2ce88ec688dd24037adcf206dd27ed5be5ef61744173f8e644ee738d752447",
    ),
    16837357: (
        "wei-gu-publication-endpoints-20261210/by-ordinal/16837357.json",
        "f1e69624e1762482449b1e5cd5a4399afb86e3b01fdf3a8df2f50b90f137c333",
    ),
    2906529: (
        "assay-metadata-process-three-20261211/operator/physical-2906529.json",
        "20bbdbd7f43f89eb49c899de2362d5046e94dcffd65c06f15e88ef8e6636372c",
    ),
}
PMID = re.compile(r"(?i)(?:\bPMID\s*:\s*|pubmed\.ncbi\.nlm\.nih\.gov/)([1-9][0-9]*)\b")
FIELDS = (
    "subject",
    "object",
    "publications",
    "prego_evidence",
    "prego_evidence_url",
    "source_citation",
)


def enrolled(root):
    def read(name):
        return checked(root / name, PINS[name]).decode()

    roles = {}
    for line in read(EXACT).splitlines():
        n, urn, sha, role = line.split("\t")
        roles[int(n), urn, sha] = role
    prior = {}
    authored = csv.DictReader(io.StringIO(read(f"{AUTH}/case-index-236.tsv")), delimiter="\t")
    resolved = read(f"{AUTH}/resolved-236-relative.sha256").splitlines()
    for row, line in zip(authored, resolved, strict=True):
        checksum, path = line.split("  ", 1)
        if checksum != row["sha256"]:
            raise ValueError("Conflicting authored report pins")
        path = (root / AUTH / path).resolve().relative_to(root)
        prior[triple(row)] = ("authored_236", str(path), checksum)
    if len(prior) != 236 or set(prior) != {
        t for t, r in roles.items() if r in {"authored", "authored_and_historical"}
    }:
        raise ValueError("Authored cohort mismatch")
    for row in json.loads(read(f"{HIST}/index-77.json"))["originals"]:
        t = triple(row)
        if t in prior or roles[t] != "historical_only":
            raise ValueError("Historical BacDive overlap")
        prior[t] = ("historical_primary_77", f"{HIST}/{row['report_path']}", row["report_sha256"])
    if (
        len(roles) != 727
        or len(prior) != 313
        or any(len({t[i] for t in roles}) != 727 for i in range(3))
    ):
        raise ValueError("Different physical census or overlap")
    if Counter(roles[t] for t in roles.keys() - prior.keys()) != {
        "historical_only": 410,
        "reported_only": 4,
    }:
        raise ValueError("Different remaining cohort")
    return roles, prior


def verified_release_fields(reader, t):
    n, urn, sha = t
    i = bisect_left(reader.ends, n)
    table, bits = reader.shard(i)
    offset = n - reader.census["partitions"][i]["first_row"]
    row = table.slice(offset, 1).to_pylist()[0]
    raw = row["source_row"]
    if (
        (row["row_number"], row["occurrence_id"], row["row_sha256"]) != t
        or digest(raw) != sha
        or not bits[offset // 8] & (1 << offset % 8)
    ):
        raise ValueError("Census physical tuple/eligibility mismatch")
    return dict(
        zip(reader.census["source"]["header"], raw.decode().rstrip("\r\n").split("\t"), strict=True)
    )


def release_evidence(reader, t):
    fields = verified_release_fields(reader, t)
    citations = []
    for field in FIELDS:
        for literal, start, end, key in doi_literals(fields[field]):
            citations.append(
                {
                    "field": field,
                    "kind": "doi",
                    "literal": literal,
                    "key": key,
                    "span": [start, end],
                }
            )
        for match in PMID.finditer(fields[field]):
            citations.append(
                {
                    "field": field,
                    "kind": "pmid",
                    "literal": match.group(),
                    "key": match[1],
                    "span": list(match.span()),
                }
            )
    return fields["primary_knowledge_source"], citations


def reported_pmids(value, path=()):
    """Retain explicitly labelled numeric PMIDs with their exact report paths."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from reported_pmids(v, (*path, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from reported_pmids(v, (*path, i))
    elif isinstance(value, (str, int)) and not isinstance(value, bool):
        key = str(next((k for k in reversed(path) if isinstance(k, str)), ""))
        pair = (
            len(path) >= 3
            and path[-3] == "same_item_pmids"
            and isinstance(path[-2], int)
            and path[-1] == "raw"
        )
        named = key.casefold() in {
            "pmid",
            "indexed_pmid",
            "native_pmid",
            "same_item_pmid",
            "pubmed-id",
            "pubmed_id",
            "pmids",
            "same_item_pmids",
        }
        if (pair or named) and re.fullmatch(r"[1-9][0-9]*", str(value)):
            yield {"path": list(path), "raw": value}


def case_report(reader, root, out, t, prior):
    n = t[0]
    if t in prior:
        group, path, sha = prior[t]
        report = json.loads(checked(root / path, sha))
        mode = "unchanged_predecessor"
    else:
        group = "remaining_414"
        report = reader.lookup(n, t[1])
        data, mode = encoded(report), "ordinary_lookup"
        if n in REUSE:
            cached_path, pin = REUSE[n]
            data = checked(root / cached_path, pin)
            previous = json.loads(data)
            if n == EMBEDDED:
                previous = previous["release"]
                data = encoded(previous)
            if previous != report:
                raise ValueError("Reusable report disagrees with current ordinary lookup")
            mode = "verified_embedded_release" if n == EMBEDDED else "verified_existing_bytes"
        dest = out / "lookups" / f"{n}.json"
        publish(dest, data, allow_identical=True)
        path, sha = str(dest.relative_to(root)), digest(data)
    if triple(report) != t or report.get("scope_disposition", "eligible") != "eligible":
        raise ValueError("Report is bound to a different original")
    mentions = list(report["raw_mentions"] if "raw_mentions" in report else raw_mentions(report))
    return (
        group,
        mode,
        path,
        sha,
        report.get("record_resolution", "predecessor_field_projection"),
        mentions,
        list(reported_pmids(report)),
    )


def compact_tsv(entries):
    fields = (
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "primary_knowledge_source",
        "census_role",
        "report_group",
        "record_resolution",
        "report_path",
        "report_sha256",
    )
    lines = ["\t".join(fields)]
    lines.extend("\t".join(str(e[k]) for k in fields) for e in entries)
    return ("\n".join(lines) + "\n").encode()


def run(root, census, out, verified_pilot):
    root, out = root.resolve(), out.resolve()
    roles, prior = enrolled(root)
    for path, pin in SUPPLEMENTS.items():
        for line in checked(root / path, pin).decode().splitlines():
            file_sha, relative = line.split("  ", 1)
            checked((root / path).parent / relative, file_sha)
    pilot = next(t for t in roles if t[0] == PILOT)
    out.relative_to(root)
    (out / "lookups").mkdir(parents=True, mode=0o700, exist_ok=True)
    entries, all_mentions, new_mentions = [], [], []
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        ordered = [pilot] + (sorted(roles.keys() - {pilot}) if verified_pilot else [])
        for t in ordered:
            src, citations = release_evidence(reader, t)
            group, mode, path, sha, resolution, mentions, pmids = case_report(
                reader, root, out, t, prior
            )
            if group == "remaining_414":
                if src == "infores:bacdive" or (
                    roles[t] == "reported_only" and src != "infores:lpsn"
                ):
                    raise ValueError("Remaining original is in the wrong physical source stratum")
                new_mentions.extend(mentions)
            all_mentions.extend(mentions)
            entry = {
                "ordinal": t[0],
                "occurrence_id": t[1],
                "row_sha256": t[2],
                "primary_knowledge_source": src,
                "census_role": roles[t],
                "report_group": group,
                "mode": mode,
                "record_resolution": resolution,
                "report_path": path,
                "report_sha256": sha,
                "release_literal_identifiers": citations,
                **role_summary(mentions),
            }
            if pmids:
                entry["explicit_report_pmid_fields"] = pmids
            entries.append(entry)
            if t == pilot and verified_pilot and verified_pilot.read_bytes() != encoded(entry):
                raise ValueError("Reopened real pilot differs from the current caller")
    if not verified_pilot:
        publish(out / "pilot.tsv", compact_tsv(entries), allow_identical=True)
        publish(out / "pilot.json", encoded(entries[0]), allow_identical=True)
        return
    entries.sort(key=triple)
    result = {
        "inputs": PINS,
        "retained_metadata_handoffs": SUPPLEMENTS,
        "reused_ordinary_reports": REUSE,
        "raw_role_scope": "Per-case raw DOI mentions in the indexed ordinary and inherited field reports.",
        "remaining_414": role_summary(new_mentions),
        "all_727": role_summary(all_mentions),
        "scientific_reviews_added": 0,
        "originals": entries,
    }
    new = [e for e in entries if e["report_group"] == "remaining_414"]
    publish(out / "index-414.tsv", compact_tsv(new), allow_identical=True)
    publish(out / "index-727.tsv", compact_tsv(entries), allow_identical=True)
    publish(
        out / "reports-727.sha256",
        "".join(f"{e['report_sha256']}  {e['report_path']}\n" for e in entries).encode(),
        allow_identical=True,
    )
    publish(out / "index-727.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("root", "census", "out"):
        parser.add_argument("--" + opt, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.census, args.out, args.verified_pilot)
