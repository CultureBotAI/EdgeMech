"""Compare September LPSN publication pairs with a complete merged release (#656, 2026-12-10).

Read the authenticated #662 roster and a release archive with independent archive
and manifest SHA-256 pins. Emit a private gzip with physical witnesses and counts.
"""
import argparse
import gzip
import hashlib
import json
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

from compare_lpsn_publication_mentions_20261210 import MENTIONS, OLD, publish
from count_lpsn_publication_matches_20261210 import KEYS, PILOT, read, scheme

ROSTER = "36444c3bef43a98bd5984469917598aafc6ec8e6fa23e2b39834d6182adadaaf"
EDGES = "merged-kg_edges.tsv"
NODES = "merged-kg_nodes.tsv"
MANIFEST = "manifest.json"


class DigestReader:
    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def read(self, size):
        chunk = self.source.read(size)
        self.digest.update(chunk)
        return chunk


def population(roster):
    data = json.loads(gzip.decompress(read(roster, ROSTER)))
    keys = ("ordinal", "occurrence_id", "row_sha256", "taxon", "publication")
    rows = [{k: r[k] for k in keys} for r in data["originals"]]
    if len(rows) != 95_530 or len({(r["taxon"], r["publication"]) for r in rows}) != len(rows):
        raise ValueError("Unexpected September pair population")
    return rows


def node_member(stream):
    header = stream.readline()
    if header.split(b"\t", 2)[:2] != [b"id", b"category"]:
        raise ValueError("Unexpected merged node header")
    size, lines, last = len(header), 0, b"\n"
    digest = hashlib.sha256(header)
    while chunk := stream.read(1 << 20):
        digest.update(chunk)
        size += len(chunk)
        lines += chunk.count(b"\n")
        last = chunk[-1:]
    return {"bytes": size, "rows": lines + int(last != b"\n"), "sha256": digest.hexdigest()}


def edge_member(stream, originals):
    header = stream.readline()
    if tuple(header.decode().split("\t", 5)[:5]) != KEYS:
        raise ValueError("Unexpected merged edge header")
    old = {(r["taxon"].encode(), r["publication"].encode()): r["ordinal"] for r in originals}
    reverse = {(p, t): n for (t, p), n in old.items()}
    prefixes = tuple({s.split(b":", 1)[0] + b":" for pair in old for s in pair})
    matches = defaultdict(list)
    digest = hashlib.sha256(header)
    size, count = len(header), 0
    for count, line in enumerate(stream, 1):
        digest.update(line)
        size += len(line)
        if not line.startswith(prefixes):
            continue
        s, pred, o, rel, info, _ = line.split(b"\t", 5)
        pair = (s, o)
        ordinal = old.get(pair)
        if ordinal is not None:
            direction = "taxon_to_publication"
        else:
            ordinal = reverse.get(pair)
            if ordinal is None:
                continue
            direction = "publication_to_taxon"
        claim = pred.decode(), rel.decode(), info.decode()
        if direction == "taxon_to_publication" and claim == OLD:
            role = "historical"
        elif direction == "publication_to_taxon" and claim == MENTIONS:
            role = "corrected"
        else:
            role = "other"
        matches[ordinal].append({"row_number": count, "row_sha256": hashlib.sha256(line).hexdigest(),
                                 "direction": direction, "predicate": claim[0], "relation": claim[1],
                                 "primary_knowledge_source": claim[2], "role": role})
    return {"bytes": size, "rows": count, "sha256": digest.hexdigest()}, matches


def archive_projection(path, archive_sha, manifest_sha, originals):
    measured, matches, manifest = {}, {}, None
    with path.open("rb") as source:
        reader = DigestReader(source)
        # GzipFile handles decompression in bounded native-code chunks; tarfile only frames the members.
        with gzip.GzipFile(fileobj=reader) as decoded, tarfile.open(fileobj=decoded, mode="r|", bufsize=1 << 20) as archive:
            for entry in archive:
                name = entry.name.removeprefix("./")
                if name not in {MANIFEST, EDGES, NODES}:
                    continue
                if not entry.isfile() or name in measured or (name == MANIFEST and manifest is not None):
                    raise ValueError("Expected one regular member per selected name")
                with archive.extractfile(entry) as stream:
                    if name == MANIFEST:
                        raw = stream.read()
                        if hashlib.sha256(raw).hexdigest() != manifest_sha:
                            raise ValueError("Embedded manifest has a different hash")
                        manifest = json.loads(raw)
                    elif name == EDGES:
                        measured[name], matches = edge_member(stream, originals)
                    else:
                        measured[name] = node_member(stream)
        while reader.read(1 << 20):
            pass
        if reader.digest.hexdigest() != archive_sha:
            raise ValueError("Different complete archive")
    if not manifest or manifest.get("manifest_version") != 1 or set(measured) != {EDGES, NODES}:
        raise ValueError("Incomplete merged release")
    for name, actual in measured.items():
        declared = manifest["members"].get(name, {})
        if (type(declared.get("bytes")) is not int or type(declared.get("rows")) is not int or actual != declared):
            raise ValueError("Measured complete member differs from embedded manifest")
    provenance = manifest["provenance"]
    marker = provenance["configured_source_markers"].get("lpsn_api")
    if not isinstance(marker, str) or not marker.startswith("code=") or not marker.split()[0][5:]:
        raise ValueError("Release lacks a configured LPSN API source marker")
    release = {"archive_sha256": archive_sha, "manifest_sha256": manifest_sha, "members": measured,
               "generated_at": provenance["generated_at"], "commit": provenance["commit"], "lpsn_api_marker": marker}
    return release, matches


def report(originals, release, matches, phase):
    records, joint = [], Counter()
    by_identifier = defaultdict(Counter)
    for row in originals:
        hits = matches.get(row["ordinal"], [])
        counts = Counter(r["role"] for r in hits)
        h, c = counts["historical"], counts["corrected"]
        joint[h, c] += 1
        state = ("both" if c else "historical_only") if h else ("corrected_only" if c else "missing_both")
        by_identifier[scheme(row["publication"])][state] += 1
        records.append({**row, "state": state, "historical": h, "corrected": c, "other": counts["other"], "witnesses": hits})
    states = ("historical_only", "corrected_only", "both", "missing_both")
    counts = Counter(r["state"] for r in records)
    summary = {"originals": len(records), "by_state": {s: counts[s] for s in states},
               "by_identifier": {k: {s: v[s] for s in states} for k, v in by_identifier.items()},
               "multiplicities": [{"historical_rows": h, "corrected_rows": c, "pairs": n}
                                  for (h, c), n in sorted(joint.items())],
               "historical_rows": sum(r["historical"] for r in records), "corrected_rows": sum(r["corrected"] for r in records),
               "other_endpoint_rows": sum(r["other"] for r in records),
               "exactly_one_corrected_without_historical": joint[0, 1],
               "all_selected_pairs_exactly_replaced": bool(records) and joint[0, 1] == len(records)}
    return {"phase": phase, "september_roster_sha256": ROSTER, "release": release, "originals": records,
            "summary": summary, "scientific_credits": 0, "production_credits": 0}


def run(args):
    rows = population(args.roster)
    pilot = [r for r in rows if r["ordinal"] == PILOT]
    if len(pilot) != 1:
        raise ValueError("Expected exactly one authenticated September pilot")
    saved = None
    if args.phase == "full":
        if args.canary is None or not args.canary_sha256:
            raise ValueError("Supply the accepted same-release pilot and its digest")
        saved = json.loads(gzip.decompress(read(args.canary, args.canary_sha256)))
        if saved.get("phase") != "one" or saved["release"]["archive_sha256"] != args.archive_sha256:
            raise ValueError("Pilot phase or archive differs before scan")
    else:
        rows = pilot
    release, matches = archive_projection(args.archive, args.archive_sha256, args.manifest_sha256, rows)
    if saved is not None and saved != report(pilot, release, matches, "one"):
        raise ValueError("Entire pilot differs on complete replay")
    result = report(rows, release, matches, args.phase)
    if saved is not None:
        result["canary_sha256"] = args.canary_sha256
    checksum = publish(args.out, result)
    print(json.dumps({"out_sha256": checksum, **result["summary"]}, sort_keys=True))
    return 1 if args.require_corrected and not result["summary"]["all_selected_pairs_exactly_replaced"] else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "archive", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    for name in ("archive-sha256", "manifest-sha256"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--phase", choices=("one", "full"), required=True)
    p.add_argument("--canary", type=Path)
    p.add_argument("--canary-sha256")
    p.add_argument("--require-corrected", action="store_true", help="Return nonzero unless all original pairs have one corrected row and zero historical rows")
    args = p.parse_args()
    if args.require_corrected and args.phase != "full":
        p.error("Release acceptance requires the full population")
    raise SystemExit(run(args))
