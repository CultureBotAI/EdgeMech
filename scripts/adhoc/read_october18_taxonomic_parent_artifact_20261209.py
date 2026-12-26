"""2026-12-09 #224/#418. Read the pinned October graph on its original host.

Stream whole archive and retained BacDive members, emit only the requested taxonomic
subjects, parent claims, matching deposit links and artifact metadata to stdout.
No file is created on the source host. Run first with canary, then full.
"""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

ARCHIVE = "3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c"
FINAL = "e41f0d932c1d946df26df7e4cebe287ba615220cf99b24a39b1bf276ceab8460"
GRAPH = {
    "merged-kg_edges.tsv": "89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147",
    "merged-kg_nodes.tsv": "cefca2fb06272ab4b70ef1918799f8af7905d0c3f4ff210966f6e0e92f7616c4",
}
RECORD = b"kgmicrobe.strain:bacdive_175523"
DEPOSITS = {b"kgmicrobe.strain:CCOS-2103", b"kgmicrobe.strain:DSM-116161"}


def check(condition, description):
    if not condition:
        raise ValueError(description)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def scan(stream, name, targets, pin):
    header = stream.readline()
    whole = hashlib.sha256(header)
    fields = header.rstrip(b"\r\n").split(b"\t")
    is_node = name.endswith("nodes.tsv")
    if is_node:
        check(fields[:3] == [b"id", b"category", b"name"], "node header")
    else:
        check(fields[:3] == [b"subject", b"predicate", b"object"], "edge header")
    names, parents, links = [], [], []
    count, size = 0, len(header)
    for count, line in enumerate(stream, 1):
        whole.update(line)
        size += len(line)
        if line.partition(b"\t")[0] not in targets:
            continue
        cells = line.rstrip(b"\r\n").split(b"\t", 3)
        if is_node:
            names.append([count, *(c.decode() for c in cells[:3]), sha(line)])
        elif cells[1] == b"biolink:subclass_of" and cells[2].startswith(b"NCBITaxon:"):
            parents.append([count, cells[0].decode(), cells[2].decode(), sha(line)])
        elif cells[0] == RECORD and cells[1] == b"biolink:close_match" and cells[2] in targets:
            links.append([count, cells[0].decode(), cells[2].decode(), sha(line)])
    check(whole.hexdigest() == pin, "complete member digest: " + name)
    if is_node:
        check(
            len(names) == len(targets) and {r[1].encode() for r in names} == targets,
            "one node per subject",
        )
    return dict(
        rows=count,
        bytes=size,
        sha256=pin,
        nodes=names,
        ncbi_parent_rows=parents,
        deposit_links=links,
    )


def verify(repo, phase):
    targets = {RECORD} if phase == "canary" else DEPOSITS | {RECORD}
    archive = repo / "data/merged/merged-kg.tar.gz"
    graph = {}
    with archive.open("rb") as handle:
        total = hashlib.sha256()
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            total.update(chunk)
        check(total.hexdigest() == ARCHIVE, "whole archive digest")
        handle.seek(0)
        with tarfile.open(fileobj=handle, mode="r|gz", bufsize=128 * 1024) as tar:
            for member in tar:
                if member.name not in {*GRAPH, "manifest.json"}:
                    continue
                check(member.isfile() and member.name not in graph, "unique regular member")
                stream = tar.extractfile(member)
                if member.name == "manifest.json":
                    check(member.size < 1024 * 1024, "manifest size")
                    graph[member.name] = stream.read()
                else:
                    graph[member.name] = scan(stream, member.name, targets, GRAPH[member.name])
    manifest_bytes = graph.pop("manifest.json")
    manifest = json.loads(manifest_bytes)
    check(set(graph) == set(GRAPH), "all graph members")
    for name, actual in graph.items():
        check(
            all(manifest["members"][name][k] == actual[k] for k in ["sha256", "rows", "bytes"]),
            "manifest match",
        )
    provenance = manifest["provenance"]
    source_dir = repo / "data/transformed/bacdive"
    final_bytes = (source_dir / "source_finalization.json").read_bytes()
    check(sha(final_bytes) == FINAL, "unchanged finalizer")
    final = json.loads(final_bytes)
    marker = provenance["configured_source_markers"]["bacdive"]
    check(
        marker.split()[0] == "code=" + final["producer_code"]["fingerprint"][:20],
        "producer code fingerprint",
    )
    check(
        provenance["source_finalization"] == {"required": True, "diagnostic_opt_out": False},
        "strict finalization",
    )
    producer = {}
    for name in ("nodes.tsv", "edges.tsv"):
        with (source_dir / name).open("rb") as stream:
            producer[name] = scan(stream, name, targets, final["members"][name]["sha256"])
        check(producer[name]["bytes"] == final["members"][name]["bytes"], "producer size")
    return {
        "phase": phase,
        "archive_sha256": ARCHIVE,
        "embedded_manifest_sha256": sha(manifest_bytes),
        "generated_at": provenance["generated_at"],
        "build_commit": provenance["commit"],
        "configured_merge": provenance["merge_config"],
        "configured_bacdive_marker": marker,
        "receipt_producer_code_sha256": final["producer_code"]["fingerprint"],
        "source_finalization_sha256": FINAL,
        "graph": graph,
        "producer": producer,
        "scope": "Saved local build and BacDive source, selected taxonomic rows only",
        "release_publication_verified": False,
        "scientific_credit": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase", choices=["canary", "full"], required=True)
    p.add_argument("--repo", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(verify(a.repo, a.phase), sort_keys=True, indent=2))
