"""Materialize, verify or query the selected EdgeMech full-release review scope, 2026-12-09.

Select all release occurrences without a four-field match in admitted ontology
inputs. Emit only one eligibility bit per ordinal. A/B history and scientific
labels are outside this artifact. Building requires the independently replayed
local evidence index. Checking a delivered index uses only the named checksum.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
RULE = "exclude_all_exact_admitted_ontology_tuples"
SELECTED_MANIFESTS = {
    "first_partition": "cc960b48b0bc37e64caf27139e1ab58347a18b2ce72e4df84eaee00c23f0197f",
    "full": "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
}
SOURCES = {
    "1c60504e467e12f982874b1a30f5a64ff2f66ea7ecf6c8bff461363dacb8b874":
        ("first_partition", "dd239c64da9f826fa53a9031a64b32ba38217ad3b3a74300b205d56e34bc9d88"),
    "69b39e206edebedf1d06696b87285b879c775e1fd0796c61156c799057a4ecd3":
        ("full", "ad9e8775d81c4aeca648430245b6a63225b55590367fe25b35a2db854d3c7d0e"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, checksum):
    data = path.read_bytes()
    require(digest(data) == checksum, f"Digest mismatch: {path.name}")
    return data


def save(path, data):
    with path.open("xb") as stream:
        stream.write(data)
    require(path.read_bytes() == data, "Write/readback mismatch")


def json_bytes(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def source_records(root, replay):
    data = (root / "manifest.json").read_bytes()
    sha = digest(data)
    require(sha in SOURCES, "Unrecognized source ordinal index")
    phase, replay_sha = SOURCES[sha]
    receipt = json.loads(read(replay, replay_sha))
    manifest = json.loads(data)
    require(receipt["index_manifest_sha256"] == sha and receipt["independent_replay_passed"]
            and receipt["phase"] == phase == manifest["phase"] and receipt["checked_occurrences"] == manifest["occurrences"]
            and receipt["checked_partitions"] == len(manifest["partitions"]), "Source verification is incomplete")
    return manifest, sha, replay_sha


def make(args):
    source, source_sha, replay_sha = source_records(args.source_index, args.replay)
    args.output.mkdir(mode=0o700, exist_ok=False)
    parts = []
    eligible = excluded = 0
    for i, part in enumerate(source["partitions"]):
        flags = zlib.decompress(read(args.source_index / part["file"], part["sha256"]))
        require(len(flags) == part["last"] - part["first"] + 1 and digest(flags) == part["uncompressed_sha256"],
                "Source ordinal block differs")
        bits = bytearray((len(flags) + 7) // 8)
        eligible_here = 0
        for j, flag in enumerate(flags):
            if flag & 3 == 0:
                bits[j // 8] |= 1 << (j % 8)
                eligible_here += 1
        compressed = zlib.compress(bits, level=6)
        name = f"eligibility-{i:04d}.bits.zlib"
        save(args.output / name, compressed)
        excluded_here = len(flags) - eligible_here
        parts.append(dict(index=i, first=part["first"], last=part["last"], eligible=eligible_here,
                          excluded=excluded_here, file=name, sha256=digest(compressed), bitmap_sha256=digest(bits)))
        eligible += eligible_here
        excluded += excluded_here
    manifest = dict(format="edgemech-release-eligibility/v1", rule=RULE, phase=source["phase"],
                    release_manifest_sha256=RELEASE, edge_member_sha256=MEMBER,
                    evidence_index_sha256=source_sha, evidence_replay_sha256=replay_sha,
                    rule_fields=["subject", "predicate", "object", "primary_knowledge_source"],
                    scope="Exclude every exact four-field match to the 14 admitted ontology and ontology-stub "
                          "edge files across all 36 represented predicates, including shared producer tuples.",
                    encoding="One bit per one-based ordinal in shard order, least significant bit first. "
                             "1=eligible, 0=excluded, trailing padding bits=0. Each file is zlib-compressed.",
                    eligible=eligible, excluded=excluded, occurrences=eligible + excluded, partitions=parts,
                    ab_baseline_frozen=False, scientific_review_credit=0)
    data = json_bytes(manifest)
    save(args.output / "selected-scope-manifest.json", data)
    print(digest(data), manifest["occurrences"], eligible, excluded)


def unpack(root, part):
    bits = zlib.decompress(read(root / part["file"], part["sha256"]))
    n = part["last"] - part["first"] + 1
    require(len(bits) == (n + 7) // 8 and digest(bits) == part["bitmap_sha256"], "Wrong bitmap length or digest")
    require(n % 8 == 0 or bits[-1] >> (n % 8) == 0, "Nonzero padding")
    return bits


def validate(root, checksum, source_index=None):
    manifest = json.loads(read(root / "selected-scope-manifest.json", checksum))
    require(SELECTED_MANIFESTS.get(manifest["phase"]) == checksum
            and manifest["format"] == "edgemech-release-eligibility/v1" and manifest["rule"] == RULE
            and manifest["edge_member_sha256"] == MEMBER and manifest["release_manifest_sha256"] == RELEASE,
            "Wrong review scope")
    binding = SOURCES.get(manifest["evidence_index_sha256"])
    require(binding == (manifest["phase"], manifest["evidence_replay_sha256"]), "Unaccepted scope extent or source")
    source = None
    if source_index:
        source = json.loads(read(source_index / "manifest.json", manifest["evidence_index_sha256"]))
    totals = [0, 0]
    next_row = 1
    for i, part in enumerate(manifest["partitions"]):
        n = part["last"] - part["first"] + 1
        require(part["index"] == i and part["first"] == next_row and n > 0
                and part["file"] == f"eligibility-{i:04d}.bits.zlib", "Ordinal continuity mismatch")
        next_row += n
        bits = unpack(root, part)
        yes = sum(b.bit_count() for b in bits)
        require((yes, n - yes) == (part["eligible"], part["excluded"]), "Shard count mismatch")
        if source:
            other = source["partitions"][i]
            original = zlib.decompress(read(source_index / other["file"], other["sha256"]))
            require((part["first"], part["last"], n) == (other["first"], other["last"], len(original))
                    and all(((bits[j // 8] >> (j % 8)) & 1) == ((value & 3) == 0)
                            for j, value in enumerate(original)), "Selection differs from replayed ordinal evidence")
        totals[0] += yes
        totals[1] += n - yes
    expected = (16_044_752, 1_592_683, 882) if manifest["phase"] == "full" else (12_145, 7_855, 1)
    require((*totals, len(manifest["partitions"])) == expected and totals == [manifest["eligible"], manifest["excluded"]]
            and sum(totals) == manifest["occurrences"] == next_row - 1, "Exhaustive totals disagree")
    return dict(selected_manifest_sha256=checksum, selected_rule=RULE, phase=manifest["phase"],
                eligible=totals[0], excluded=totals[1], occurrences=sum(totals), verified_partitions=len(manifest["partitions"]),
                disjoint_and_exhaustive=True, compared_every_ordinal_to_source=source is not None,
                ab_baseline_frozen=False, scientific_review_credit=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    build = modes.add_parser("build")
    for name in ("source-index", "replay", "output"):
        build.add_argument("--" + name, required=True, type=Path)
    check = modes.add_parser("verify")
    check.add_argument("--index", type=Path, required=True)
    check.add_argument("--manifest-sha256", required=True)
    check.add_argument("--source-index", type=Path)
    check.add_argument("--receipt", type=Path)
    get = modes.add_parser("get")
    get.add_argument("--index", type=Path, required=True)
    get.add_argument("--manifest-sha256", required=True)
    get.add_argument("--ordinal", type=int, required=True)
    args = parser.parse_args()
    if args.mode == "build":
        make(args)
    elif args.mode == "verify":
        report = validate(args.index, args.manifest_sha256, args.source_index)
        if args.receipt:
            save(args.receipt, json_bytes(report))
        print(json.dumps(report, sort_keys=True))
    else:
        manifest = json.loads(read(args.index / "selected-scope-manifest.json", args.manifest_sha256))
        require(SELECTED_MANIFESTS.get(manifest["phase"]) == args.manifest_sha256 and manifest["rule"] == RULE
                and 1 <= args.ordinal <= manifest["occurrences"], "Ordinal or released-scope identity mismatch")
        part = next(p for p in manifest["partitions"] if p["first"] <= args.ordinal <= p["last"])
        bits = unpack(args.index, part)
        offset = args.ordinal - part["first"]
        eligible = bool(bits[offset // 8] & (1 << (offset % 8)))
        print(json.dumps(dict(ordinal=args.ordinal, disposition="eligible" if eligible else "excluded_ontology_tuple")))
