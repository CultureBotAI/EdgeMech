"""Compare one #345 control between two finalized BacDive producers, 2026-12-09.

Source mode reads a KG checkout and writes a single restricted JSON projection
to stdout. The paired CLI runs it locally and via foreground read-only SSH,
persists one private receipt locally and reopens it. No raw strain content is
read beyond hashing the retained file. No M5 files are written.
"""
import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

RAW = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
FINAL = {"historical": "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725",
         "current": "e41f0d932c1d946df26df7e4cebe287ba615220cf99b24a39b1bf276ceab8460"}
FINGERPRINT = {"historical": "5445a83540c511026e4a02531083c5292ca3b892a8b750532033388e03b9594f",
               "current": "8ef0810ec0efb67e711fd02fb3082fa7b2acb9ac91471121f1fa7b88a0266ad4"}
SUBJECT = b"kgmicrobe.strain:bacdive_140893"
EDGE = [SUBJECT, b"biolink:has_phenotype", b"METPO:1000681", b"RO:0002200", b"infores:bacdive"]
FROZEN_RELEASE = (4421356, "0a44bf2d5f896a824bc9c79b8a2a8dd875756b9e6eeac00c41d98fe526b2a42d")
FROZEN_PRODUCER = (1727627, "4322e050666212e8d3d9e48bbf12ee8d6ac1860e342570bd56d2b20eada97d71")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"Unrecognized {path.name}")
    return json.loads(data)


def pinned_member(path, member, target):
    checksum = hashlib.sha256()
    prefix = b"\t".join(EDGE if target == "edge" else [SUBJECT]) + b"\t"
    hits = []
    size = 0
    with path.open("rb") as handle:
        header = handle.readline()
        checksum.update(header)
        size += len(header)
        columns = header.rstrip(b"\r\n").decode().split("\t")
        expected_start = ["subject", "predicate", "object", "relation", "primary_knowledge_source"] if target == "edge" else ["id"]
        require(columns[:len(expected_start)] == expected_start and len(set(columns)) == len(columns), "Unexpected TSV schema")
        for number, row in enumerate(handle, 1):
            checksum.update(row)
            size += len(row)
            if row.startswith(prefix):
                cells = row.rstrip(b"\r\n").split(b"\t")
                hits.append({"row_number": number, "row_sha256": digest(row),
                             "field_hashes": dict(zip(columns, map(digest, cells), strict=True))})
    require(checksum.hexdigest() == member["sha256"] and size == member["bytes"], f"Changed member {path.name}")
    return {"member_sha256": member["sha256"], "member_bytes": size, "rows": hits}


def inspect(kind, kg):
    producer = kg / "data/transformed/bacdive"
    fp = metadata(producer / "source_fingerprint.json", FINGERPRINT[kind])
    final = metadata(producer / "source_finalization.json", FINAL[kind])
    require(final["source"] == "bacdive" and final["producer_code"]["fingerprint"] == fp["code"], "Producer metadata differs")
    raw = kg / "data/raw/bacdive_strains.json"
    with raw.open("rb") as handle:
        require(hashlib.file_digest(handle, "sha256").hexdigest() == RAW, "Retained raw differs")
    pins = [x["sha256"] for x in final["inputs"]
            if Path(x["path"]).parts[-3:] == ("data", "raw", "bacdive_strains.json")]
    require(pins == ([RAW] if kind == "current" else []), "Raw declaration differs")
    members = {role: pinned_member(producer / name, final["members"][name], role)
               for role, name in (("edge", "edges.tsv"), ("node", "nodes.tsv"))}
    if kind == "historical":
        hits = members["edge"]["rows"]
        require(len(hits) == 1 and (hits[0]["row_number"], hits[0]["row_sha256"]) == FROZEN_PRODUCER,
                "Original producer control differs")
    source_marker = {k: fp["schema"]["digest"] if k == "schema" else fp[k]
                     for k in ("code", "shared", "data", "upstream", "schema")}
    inventory = []
    merged = kg / "data/merged"
    require(merged.is_dir() and not merged.is_symlink(), "Expected a real merged directory")
    for directory, directories, files in os.walk(merged, onerror=raise_error):
        require(all(not (Path(directory) / d).is_symlink() for d in directories), "Symlinked merged directory needs inspection")
        for name in sorted(files):
            if "manifest" not in name.lower():
                continue
            path = Path(directory) / name
            require(not path.is_symlink(), "Symlinked manifest needs inspection")
            data = path.read_bytes()
            require(name == "manifest.json", "Additional manifest format requires inspection")
            manifest = json.loads(data)
            marker = manifest["provenance"]["configured_source_markers"]["bacdive"]
            parts = dict(item.split("=") for item in marker.split())
            require(parts.keys() == source_marker.keys() and all(len(s) == 20 for s in parts.values()), "Unknown marker format")
            artifact = {"path": str(path.relative_to(merged)), "manifest_sha256": digest(data),
                        "generated_at": manifest["provenance"]["generated_at"], "bacdive_marker": marker,
                        "matches_this_producer_marker": all(source_marker[k].startswith(v) for k, v in parts.items())}
            if kind == "historical" and digest(data) == MANIFEST:
                for role, member in (("edge", "merged-kg_edges.tsv"), ("node", "merged-kg_nodes.tsv")):
                    artifact[role] = pinned_member(path.parent / member, manifest["members"][member], role)
                hits = artifact["edge"]["rows"]
                require(any((r["row_number"], r["row_sha256"]) == FROZEN_RELEASE for r in hits),
                        "Original release control differs")
            inventory.append(artifact)
    require(any(m["manifest_sha256"] == MANIFEST for m in inventory), "September release not retained")
    return {"finalizer_sha256": FINAL[kind], "fingerprint_sha256": FINGERPRINT[kind],
            "raw_file_sha256": RAW, "raw_input_declarations": pins, "marker_components": source_marker,
            "producer_members": members, "merged_manifest_inventory": sorted(inventory, key=lambda x: x["path"])}


def raise_error(error):
    raise error


def compare(first, second):
    def one(rows):
        require(len(rows) == 1, "Single control lacks unique occurrence in a member")
        return rows[0]
    left = one(first["rows"])
    right = one(second["rows"])
    a, b = left["field_hashes"], right["field_hashes"]
    return {"same_physical_row_bytes": left["row_sha256"] == right["row_sha256"],
            "different_shared_fields": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "only_in_first": sorted(a.keys() - b.keys()), "only_in_second": sorted(b.keys() - a.keys())}


def paired(args):
    from prepare_bacdive_citation_20261208 import encoded, save_once
    old = inspect("historical", args.kg)
    script = Path(__file__).read_bytes()
    command = shlex.join([args.remote_python, "-", "current", str(args.remote_kg)])
    proc = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", args.host, command],
                          input=script, capture_output=True, check=False)
    require(proc.returncode == 0, "M5 read failed: " + proc.stderr.decode(errors="replace")[-400:])
    new = json.loads(proc.stdout)
    frozen = [m for m in old["merged_manifest_inventory"] if m["manifest_sha256"] == MANIFEST]
    require(len(frozen) == 1 and frozen[0]["matches_this_producer_marker"], "Original producer marker differs")
    for row in new["merged_manifest_inventory"]:
        require(row["manifest_sha256"] == MANIFEST, "New retained manifest requires separate original-release comparison")
    result = {"scope": "one previously verified original cell-shape occurrence", "scientific_review_credit": 0,
              "historical": old, "current": new,
              "historical_release_to_historical_producer": {role: compare(frozen[0][role], old["producer_members"][role])
                    for role in ("edge", "node")},
              "historical_producer_to_current_producer": {role: compare(old["producer_members"][role], new["producer_members"][role])
                    for role in ("edge", "node")},
              "generating_raw_version_for_september_release_certified": False}
    data = encoded(result)
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Persisted receipt differs")
    print(digest(data))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "current":
        print(json.dumps(inspect("current", Path(sys.argv[2]))))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for name in ("kg", "remote-kg", "output"):
            parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--host", required=True)
        parser.add_argument("--remote-python", required=True)
        paired(parser.parse_args())
