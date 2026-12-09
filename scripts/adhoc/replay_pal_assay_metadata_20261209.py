"""Compare the September KG-Microbe assay consumer on two source revisions for #416.

Inputs are local source Git objects, guarded producer code, GO authority and release TSVs.
Write a private count/identity report for one PAL well or for the complete kit metadata.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

BASE = "441eeb4d8c16f70300cbb382980852fb79306464"
KG_REV = "1408e7099d039026d7611c240938d8e177753406"
ASSAY_FILE = "data/assay_kits_simple.json"
BASE_SHA = "bcbbae81696b41691da740f78ec292204f6551675ba01e8d95217a62699e7205"
CANDIDATE_SHA = "0f849cc4be5f8a18154794203ab53f068ae6ec8c1ec8b5e7624a226ab589b64e"
GO_DB = "a3903d4ce168ac79b877891a595fc4ca1dda122e45d969e7b2948126090aa07a"
CODE = "1e35652ef8b9ebb036582b61e063677571a5eeaddb65fe65920b325732cd34c8"
RAW_GUARDS = {
    "raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
    "raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6",
}
MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
ATTEMPT = Path("data/issue1224-quarantine-20260929.xjuS9H/production-rebuild/attempt-5cenu5jq")
KIT, WELL = "API rID32STR", "PAL"
ASSAY = "kgmicrobe.assay:API_rID32STR_PAL"
TARGETS = ({"EC:4.3.1.24", "GO:0004664"}, {"EC:3.1.3.1", "GO:0004035"})


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"Wrong bytes at {path.name}")
    return data


def git(repo, *arguments):
    return subprocess.check_output(["git", "-C", str(repo), *arguments])


def kit_and_well(document):
    kits = [kit for kit in document["api_kits"] if kit["kit_name"] == KIT]
    require(len(kits) == 1, "Expected one selected kit")
    wells = [well for well in kits[0]["wells"] if well["name"] == WELL]
    require(len(wells) == 1, "Expected one PAL in the selected kit")
    require(wells[0] is document["api_kits"][3]["wells"][5], "PAL source pointer changed")
    return kits[0], wells[0]


def project(document, phase):
    kit, well = kit_and_well(document)
    if phase == "full":
        return document
    return {"api_kits": [{**kit, "wells": [well]}]}


def compare_documents(before, after):
    old, new = (kit_and_well(doc)[1] for doc in (before, after))
    masked = deepcopy(after)
    masked["api_kits"][3]["wells"][5] = old
    require(before == masked, "Unexpected source changes outside the exact well")
    require(old != new, "No PAL change")
    return sorted(
        key
        for key in old.keys() | new.keys()
        if old.get(key) != new.get(key) or (key in old) != (key in new)
    )


def original_rows(directory, name, ordinals, member):
    """Scan to the selected physical rows, then hash the rest in blocks."""
    hasher = hashlib.sha256()
    selected = {}
    last = max(ordinals)
    with (directory / name).open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        for number, raw in enumerate(stream, 1):
            hasher.update(raw)
            if number in ordinals:
                selected[number] = (
                    digest(raw),
                    dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True)),
                )
            if number == last:
                break
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            hasher.update(block)
    require(
        hasher.hexdigest() == member["sha256"] and set(selected) == ordinals,
        f"Invalid release member {name}",
    )
    return selected


def native(kg_src, kg_data, scratch, documents, phase):
    for name, sha in RAW_GUARDS.items():
        guard = json.loads(checked(kg_data / ATTEMPT / name, sha))
        require(
            guard["scientific"]["assay_kits_simple.json"]["sha256"] == BASE_SHA
            and guard["caches_or_derived"]["go.db"]["sha256"] == GO_DB,
            "Historical assay or GO input differs",
        )
    code = json.loads(checked(kg_data / ATTEMPT / "code-before.json", CODE))
    for name, entry in code.items():
        if name.startswith("kg_microbe/") and name.endswith(".py"):
            checked(kg_src / name, entry["sha256"])
    require(git(kg_src, "rev-parse", "HEAD").decode().strip() == KG_REV, "Wrong KG checkout")
    sys.path.insert(0, str(kg_src))
    os.environ["KG_SEMSQL_BUILD"] = "off"
    raw_dir = kg_data / "data/raw"
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(raw_dir)
    from kg_microbe.transform_utils.bacdive.bacdive import BacDiveTransform
    from kg_microbe.transform_utils.constants import ORIGINAL_OBJECT_COLUMN, PUBLICATIONS_COLUMN
    from kg_microbe.transform_utils.transform import Transform
    from kg_microbe.utils.mapping_file_utils import load_assay_kit_mappings

    require(
        Path(BacDiveTransform._prepare_assay_outputs.__code__.co_filename)
        .resolve()
        .is_relative_to(kg_src),
        "Imported a different KG checkout",
    )
    # These are the September BacDive constructor's header extensions. Execute its own
    # preparation method without constructing the unrelated organism/chemistry adapters.
    producer = BacDiveTransform.__new__(BacDiveTransform)
    Transform.__init__(producer, "bacdive", input_dir=raw_dir, output_dir=scratch)
    producer.edge_header += ["value", "unit", PUBLICATIONS_COLUMN, ORIGINAL_OBJECT_COLUMN]
    groups = {
        "assay_nodes": producer.node_header,
        "target_nodes": producer.node_header,
        "edges": producer.edge_header,
    }
    results = []
    for doc in documents:
        selected = project(doc, phase)
        source = scratch / "assay.json"
        source.write_text(json.dumps(selected))
        producer.assay_kit_mappings = load_assay_kit_mappings(source)
        producer.assay_raw_data = selected
        producer._prepare_assay_outputs()
        require(producer.go_authority.authority_sha256 == GO_DB, "Unexpected GO database")
        rows = (
            producer.assay_nodes_generated,
            producer.assay_target_nodes_generated,
            producer.assay_edges_generated,
        )
        results.append(
            {
                group: [dict(zip(header, row, strict=True)) for row in data]
                for (group, header), data in zip(groups.items(), rows, strict=True)
            }
        )
    return results


def changes(old, new):
    """Count multi-set differences using all projected columns, including empty cells."""
    output = {}
    for group in old:
        before, after = [
            Counter(json.dumps(row, sort_keys=True) for row in version[group])
            for version in (old, new)
        ]
        types = {"removed": before - after, "added": after - before}
        unrelated = 0
        changed_ids = {}
        for direction, difference in types.items():
            ids = Counter()
            for row, count in difference.items():
                decoded = json.loads(row)
                identifier = decoded["subject"] if group == "edges" else decoded["id"]
                ids[identifier] += count
                allowed = set.union(*TARGETS) if group == "target_nodes" else {ASSAY}
                if identifier not in allowed:
                    unrelated += count
            changed_ids[direction] = dict(sorted(ids.items()))
        output[group] = {
            "before": sum(before.values()),
            "after": sum(after.values()),
            "unchanged": sum((before & after).values()),
            "changed_ids": changed_ids,
            "unrelated_changed_rows": unrelated,
        }
    return output


def pal_rows(version, expected):
    nodes = [row for row in version["assay_nodes"] if row["id"] == ASSAY]
    edges = [row for row in version["edges"] if row["subject"] == ASSAY]
    targets = [row for row in version["target_nodes"] if row["id"] in expected]
    require(
        len(nodes) == 1 and len(edges) == 2 and {row["object"] for row in edges} == expected,
        "PAL edges differ",
    )
    require(
        len(targets) == 2 and {row["id"] for row in targets} == expected,
        "Missing PAL target declarations",
    )
    require(
        all(
            row["predicate"] == row["relation"] == "MICRO:0001206"
            and row["primary_knowledge_source"] == "infores:assay-metadata"
            for row in edges
        ),
        "Assay predicate/source",
    )
    return {
        "node": nodes[0],
        "edges": sorted(edges, key=lambda row: row["object"]),
        "targets": sorted(targets, key=lambda row: row["id"]),
    }


def check_release(directory, control):
    members = json.loads(checked(directory / "manifest.json", MANIFEST))["members"]
    node_file, edge_file = "merged-kg_nodes.tsv", "merged-kg_edges.tsv"
    nodes = original_rows(directory, node_file, {22386}, members[node_file])
    edges = original_rows(directory, edge_file, {7504, 2907413, 2907414}, members[edge_file])
    for row, original in [
        (control["node"], nodes[22386][1]),
        *zip(control["edges"], (edges[i][1] for i in (2907413, 2907414)), strict=True),
    ]:
        require(
            all(original[col] == (value or "") for col, value in row.items()),
            "Baseline differs from release",
        )
    chemical = edges[7504][1]
    expected = ("EC:3.1.3.1", "biolink:has_input", "CHEBI:355715", "infores:bacdive")
    require(
        tuple(chemical[k] for k in ("subject", "predicate", "object", "primary_knowledge_source"))
        == expected,
        "Different chemical-input occurrence",
    )
    return {
        "manifest_sha256": MANIFEST,
        "row_sha256": {str(i): item[0] for rows in (nodes, edges) for i, item in rows.items()},
        "chemical_input_7504": "withheld_for_adjudication",
        "post_fix_release_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("assay-repo", "candidate-file", "kg-code", "kg-data", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--phase", choices=["canary", "full"], required=True)
    args = parser.parse_args()
    raw = [
        git(args.assay_repo, "show", f"{BASE}:{ASSAY_FILE}"),
        checked(args.candidate_file, CANDIDATE_SHA),
    ]
    require(digest(raw[0]) == BASE_SHA, "Unexpected assay baseline")
    documents = [json.loads(data) for data in raw]
    keys = compare_documents(*documents)
    with TemporaryDirectory() as tmp:
        versions = native(
            args.kg_code.resolve(), args.kg_data.resolve(), Path(tmp), documents, args.phase
        )
    pairs = [pal_rows(version, terms) for version, terms in zip(versions, TARGETS, strict=True)]
    original = check_release(args.kg_data / "data/merged/20260929", pairs[0])
    delta = changes(*versions)
    result = {
        "phase": args.phase,
        "assay_baseline_commit": BASE,
        "assay_file_sha256": list(map(digest, raw)),
        "source_pointer": "/api_kits/3/wells/5",
        "source_fields_changed": keys,
        "other_source_fields_changed": 0,
        "source_ko_values": [kit_and_well(doc)[1].get("kegg_ko") for doc in documents],
        "kg_git": KG_REV,
        "guarded_python_inventory_sha256": CODE,
        "go_db_sha256": GO_DB,
        "kg_before": pairs[0],
        "kg_candidate": pairs[1],
        "delta": delta,
        "frozen_release": original,
        "scientific_review_credit": 0,
        "production_credit": 0,
    }
    encoded = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    with NamedTemporaryFile(dir=args.output.parent) as scratch:
        scratch.write(encoded)
        scratch.flush()
        os.fsync(scratch.fileno())
        os.link(scratch.name, args.output)
    require(args.output.read_bytes() == encoded, "Output readback differs")
    print(digest(encoded))


if __name__ == "__main__":
    main()
