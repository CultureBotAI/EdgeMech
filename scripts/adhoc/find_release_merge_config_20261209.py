"""Locate exact release merge configuration bytes for the post-PR299 scope audit, 2026-12-09.

Search reachable Git config versions and ignored/untracked merge YAML files
in named roots; save the compact search receipt and any matching bytes privately.
"""

import argparse
import hashlib
import io
import json
import subprocess
from pathlib import Path

EXPECTED = "ee7f2adcc45c7cc0d89d32545faa9bf8bca1351b25529112ded00d41428ebb18"
RELEASE_MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
ACCEPTANCE = "8a8453f2e899dc78ad90bd883ddd03db376f49685664f1bc1961ac80a7dd2547"


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def release_authority(repo, acceptance):
    if file_hash(acceptance) != ACCEPTANCE:
        raise ValueError("Historical archive acceptance receipt mismatch")
    record = json.loads(acceptance.read_bytes())
    release = repo / "data/merged/20260929"
    manifest = release / "manifest.json"
    if file_hash(manifest) != RELEASE_MANIFEST:
        raise ValueError("Frozen release manifest mismatch")
    frozen = json.loads(manifest.read_bytes())
    if not (record["members"] == frozen["members"] and record["provenance"] == frozen["provenance"]
            and record["status"] == "PASS_ARCHIVE_STRUCTURE_PROVENANCE_STATS_AND_SOURCE_ADMISSION"
            and record["guards_unchanged"] and record["protected_artifacts_unchanged"]
            and {"ontologies", "ontologies_stubs"} <= set(record["actual_transform_sources"])
            and frozen["provenance"]["merge_config"]["sha256"] == EXPECTED):
        raise ValueError("Release/source admission mismatch")
    graph_files = set(record["configured_graph_files"])
    checked = {}
    for key, input_record in record["inputs"].items():
        path = Path(key)
        if key in graph_files and path.parent.name in ("ontologies", "ontologies_stubs") and path.name.endswith("_edges.tsv"):
            relative = path.relative_to(repo)
            if path.stat().st_size != input_record["bytes"] or file_hash(path) != input_record["sha256"]:
                raise ValueError(f"Configured edge transform changed: {relative}")
            checked[str(relative)] = input_record
    configs = [Path(key) for key, value in record["inputs"].items()
               if Path(key).name == "merge.yaml" and value.get("sha256") == EXPECTED]
    if len(checked) != 14 or len(configs) != 1 or file_hash(configs[0]) != EXPECTED:
        raise ValueError("The fourteen configured ontology edge inputs and config must match")
    archive = release / "merged-kg.tar.gz"
    if file_hash(archive) != record["archive"]["sha256"] or archive.stat().st_size != record["archive"]["bytes"]:
        raise ValueError("Archive differs from the source-admission receipt")
    return dict(acceptance_receipt_sha256=ACCEPTANCE, release_manifest_sha256=RELEASE_MANIFEST,
                archive=record["archive"], members=frozen["members"], merge_config_sha256=EXPECTED,
                config_path=str(configs[0]), admitted_ontology_edge_files=checked,
                source_admission_status=record["status"], scope=record["scope"],
                release_authorized=record["release_authorized"], exclusive_row_origin_established=False)


def main(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    if args.acceptance is not None:
        authority = release_authority(args.repository, args.acceptance)
        with args.output.open("x") as stream:
            json.dump(authority, stream, indent=2)
            stream.write("\n")
        if json.loads(args.output.read_bytes()) != authority:
            raise ValueError("Release authority readback failed")
        print(args.output, file_hash(args.output), len(authority["admitted_ontology_edge_files"]))
        return
    if not args.roots:
        raise ValueError("Provide either search roots or the recovered acceptance receipt")
    found = []
    last_match = None
    patterns = ("*merge*.yaml", "*merge*.yml", "*merge*.yaml.*", "*merge*.yml.*")
    command = ["git", "-C", str(args.repository), "rev-list", "--objects", "--all", "--reflog",
               "--", *patterns]
    inventory = subprocess.check_output(command, text=True)
    blobs = {}
    for line in inventory.splitlines():
        oid, space, path = line.partition(" ")
        if space and any(Path(path).match(pattern) for pattern in patterns):
            blobs[oid] = path
    git = ["git", "-C", str(args.repository), "cat-file"]
    sizes = subprocess.check_output(git + ["--batch-check"], text=True,
                                    input="".join(oid + "\n" for oid in blobs))
    eligible = []
    for line in sizes.splitlines():
        oid, kind, size = line.split()
        if kind == "blob" and int(size) <= 1024 * 1024:
            eligible.append(oid)
    # Batch object reads to share pack indexes and bound the maximum buffer.
    for index in range(0, len(eligible), 16):
        group = eligible[index:index + 16]
        request = "".join(oid + "\n" for oid in group).encode()
        stream = io.BytesIO(subprocess.check_output(git + ["--batch"], input=request))
        for oid in group:
            actual, kind, size = stream.readline().split()
            if actual.decode() != oid or kind != b"blob":
                raise ValueError("Git object reply mismatch")
            data = stream.read(int(size))
            if stream.read(1) != b"\n":
                raise ValueError("Truncated Git object reply")
            if hashlib.sha256(data).hexdigest() == EXPECTED:
                found.append(dict(object=oid, name=blobs[oid]))
                last_match = data
    counts = {}
    for root in args.roots:
        command = ["rg", "--files", "--null", "--hidden", "--no-ignore", "-g", "!**/.git/**"]
        for pattern in patterns:
            command.extend(["-g", pattern])
        command.append(str(root))
        search = subprocess.run(command, capture_output=True, check=False)
        if search.returncode not in (0, 1) or search.stderr:
            raise RuntimeError(search.stderr.decode())
        files = [Path(item.decode()) for item in search.stdout.split(b"\0") if item]
        hashed = 0
        for path in files:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
                continue
            data = path.read_bytes()
            hashed += 1
            if hashlib.sha256(data).hexdigest() == EXPECTED:
                found.append(dict(path=str(path)))
                last_match = data
        counts[str(root)] = hashed
    out = dict(expected_sha256=EXPECTED, git_repository=str(args.repository),
               eligible_maximum_bytes=1024 * 1024, reachable_and_reflog_merge_blobs_scanned=len(eligible),
               ignored_and_untracked_config_files_scanned=counts, matches=found)
    if last_match is not None:
        config = args.output.with_suffix(".merge.yaml")
        with config.open("xb") as stream:
            stream.write(last_match)
        if hashlib.sha256(config.read_bytes()).hexdigest() != EXPECTED:
            raise ValueError("Recovered configuration differs on readback")
        out["recovered_config"] = str(config)
    with args.output.open("x") as stream:
        json.dump(out, stream, indent=2)
        stream.write("\n")
    if out != json.loads(args.output.read_bytes()):
        raise ValueError("Search receipt differs on readback")
    print(args.output, len(blobs), sum(counts.values()), len(found))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--roots", nargs="+", type=Path)
    parser.add_argument("--acceptance", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args())
