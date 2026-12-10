"""Trace #763's explicit-field gaps to September source keywords and physical rows (2026-12-10).

Use the pinned historical KG Python checkout with its local METPO templates and runtime.
Only the target phenotype and its source metadata are projected. The report is private.
"""

import argparse
import gzip
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries, require

REPORT = "cb3c46aec7d4968d69aec83297ea3b530ea2dde5f22527f406680d7901c06a34"
CHAIN = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
COMMIT = "1408e7099d039026d7611c240938d8e177753406"
PILOT = 3095123
TARGET = "METPO:1000702"
PREFIX = "kgmicrobe.strain:bacdive_"
SOURCE = "infores:bacdive"
PREDICATE = "biolink:has_phenotype"
TEMPLATES = {
    "metpo_sheet.tsv": "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409",
    "metpo-properties.tsv": "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, f"Different input: {path.name}")
    return raw


def private_bytes(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode) == 0o600,
            "Expected private file",
        )
        data = stream.read()
        after = path.lstat()
        require(
            os.path.samestat(before, after) and before.st_mode == after.st_mode,
            "Private file changed",
        )
    return data


def native_mapper(checkout, templates, chain):
    """Use the real September keyword and context resolvers, with local inputs only."""
    checkout = checkout.resolve()
    head = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip()
    require(head == COMMIT == chain["git_revision"], "Different historical source revision")
    members = {
        "kg_microbe/transform_utils/bacdive/bacdive.py": chain["runtime_module_sha256"][
            "kg_microbe.transform_utils.bacdive.bacdive"
        ]
    }
    for name in (
        "kg_microbe/utils/mapping_file_utils.py",
        "kg_microbe/transform_utils/custom_curies.yaml",
        "mappings/canonical/metpo_alias_mappings.tsv",
        "mappings/bacdive_phenotype_routing.tsv",
    ):
        members[name] = digest(
            subprocess.check_output(["git", "-C", checkout, "show", f"{COMMIT}:{name}"])
        )
    for name, value in members.items():
        checked(checkout / name, value)
    for name, value in TEMPLATES.items():
        checked(templates / name, value)
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(templates.resolve())
    import yaml
    from kg_microbe.transform_utils.bacdive import bacdive
    from kg_microbe.utils import mapping_file_utils as mappings

    require(
        Path(bacdive.__file__).resolve()
        == checkout / "kg_microbe/transform_utils/bacdive/bacdive.py"
        and Path(mappings.__file__).resolve()
        == checkout / "kg_microbe/utils/mapping_file_utils.py",
        "Wrong producer module loaded",
    )
    mapper = object.__new__(bacdive.BacDiveTransform)
    mapper.bacdive_metpo_tree = mappings._build_metpo_tree()
    mapper.bacdive_metpo_mappings = mappings.load_metpo_mappings("bacdive keyword synonym")
    mapper.metpo_iri_to_mapping = mapper._build_metpo_iri_index()
    config = yaml.safe_load(
        (checkout / "kg_microbe/transform_utils/custom_curies.yaml").read_bytes()
    )
    return mapper, config, members


def source_row(record, index, mapper, config):
    g = record["General"]
    keywords = g.get("keywords", [])
    require(isinstance(keywords, list), "Unknown keyword layout")
    morphology = list(nested_entries(record, "Morphology", f"/{index}"))
    literal = [
        cell_path
        for path, group in morphology
        for cell_path, cell in nested_entries(group, "cell morphology", path)
        if "motility" in cell
    ]
    require(not literal, "An enrolled residual contains a literal morphology motility field")
    keyword_map = mapper._build_keyword_map_from_record(record, config)
    routes = []
    for pos, word in enumerate(keywords):
        mapped = keyword_map.get(word.lower().replace(" ", "_").replace("-", "_"), {})
        context = mapper._phenotype_mapping(
            word, mapper.bacdive_metpo_tree["METPO:1000870"], "General.keywords"
        )
        if mapped.get("curie") == TARGET or (context or {}).get("curie") == TARGET:
            routes.append(
                {
                    "pointer": f"/{index}/General/keywords/{pos}",
                    "literal": word,
                    "keyword_map_target": mapped.get("curie"),
                    "keyword_map_predicate": mapped.get("predicate"),
                    "shared_tag_path_target": (context or {}).get("curie"),
                }
            )
    refs = g.get("@ref", [])
    if not isinstance(refs, list):
        refs = [refs]
    owners = [
        {"pointer": path, "id": item["@id"], "raw_doi_or_url": item.get("doi/url")}
        for path, item in nested_entries(record, "Reference", f"/{index}")
        if str(item.get("@id")) in {str(ref) for ref in refs}
    ]
    return {
        "raw_index": index,
        "keyword_routes": routes,
        "general_parent_reference_ids": refs,
        "general_parent_reference_items": owners,
    }


def physical(path, pin, selected, release):
    h = hashlib.sha256()
    result = {n: [] for n in selected}
    subjects = {f"{PREFIX}{row['bacdive_id']}".encode(): n for n, row in selected.items()}
    require(len(subjects) == len(selected), "Two selected originals share one subject")
    with path.open("rb") as stream:
        header = stream.readline()
        h.update(header)
        names = header.rstrip(b"\r\n").decode().split("\t")
        for n, line in enumerate(stream, 1):
            h.update(line)
            if release:
                if n not in selected:
                    continue
                key = n
            else:
                if b"\tMETPO:1000702\t" not in line:
                    continue
                key = subjects.get(line.split(b"\t", 1)[0])
                if key is None:
                    continue
            cells = dict(zip(names, line.rstrip(b"\r\n").decode().split("\t"), strict=True))
            if (cells["predicate"], cells["object"], cells["primary_knowledge_source"]) != (
                PREDICATE,
                TARGET,
                SOURCE,
            ):
                require(not release, "Wrong physical release row")
                continue
            require(
                cells["subject"] == PREFIX + str(selected[key]["bacdive_id"]),
                "Wrong release subject",
            )
            result[key].append(
                {
                    "physical_line": n + 1,
                    "row_sha256": digest(line),
                    "relation": cells["relation"],
                    "publications": cells["publications"],
                }
            )
    require(h.hexdigest() == pin, "Wrong physical member")
    return result


def run(args):
    root = args.root
    chain = json.loads(checked(root / "historical-bacdive-build-input/whole-file.json", CHAIN))
    original = json.loads(
        gzip.decompress(checked(root / "motility-field-citations-20261210/full.json.gz", REPORT))
    )
    rows = {r["ordinal"]: r for r in original["rows"] if r["status"] == "no_matching_sign"}
    require(
        len(rows) == 113
        and all(r["sign"] == "yes" and not r["matching_fields"] for r in rows.values()),
        "Changed #763 source cohort",
    )
    if args.verified_pilot is None:
        rows = {PILOT: rows[PILOT]}
    raw = args.kg_data / "raw"
    mapper, config, source_files = native_mapper(args.historical, raw, chain)
    selected = {r["bacdive_id"] for r in rows.values()}
    sources = {}
    for index, record in iter_records(raw / "bacdive_strains.json"):
        strain = record["General"]["BacDive-ID"]
        if strain in selected:
            require(strain not in sources, "Ambiguous raw identity")
            sources[strain] = source_row(record, index, mapper, config)
    require(
        sources.keys() == selected and chain["raw_file"]["sha256"] == RAW_SHA,
        "Missing source record",
    )
    prod = physical(
        args.kg_data / "transformed/bacdive/edges.tsv",
        chain["admitted_bacdive_members"]["edges.tsv"]["sha256"],
        rows,
        False,
    )
    rel = physical(
        args.kg_data / "merged/20260929/merged-kg_edges.tsv",
        original["inputs"]["release"],
        rows,
        True,
    )
    items = []
    for n, r in sorted(rows.items()):
        require(
            len(rel[n]) == 1 and rel[n][0]["row_sha256"] == r["row_sha256"],
            "Release proof mismatch",
        )
        require(
            prod[n]
            and all(
                x["relation"] == rel[n][0]["relation"]
                and x["publications"] == rel[n][0]["publications"]
                for x in prod[n]
            ),
            "Producer release metadata differs",
        )
        items.append(
            {
                "ordinal": n,
                "occurrence_id": r["occurrence_id"],
                "bacdive_id": r["bacdive_id"],
                "release": rel[n][0],
                "producer": prod[n],
                **sources[r["bacdive_id"]],
            }
        )
    anchors = {
        "historical_revision": COMMIT,
        "source_files": source_files,
        "metpo_templates": TEMPLATES,
        "release_and_citation_inputs": original["inputs"],
        "historical_chain": CHAIN,
        "source_enrollment": REPORT,
    }
    pilot = {**anchors, "rows": [next(x for x in items if x["ordinal"] == PILOT)]}
    require(
        any(
            v["literal"] == "motile" and v["keyword_map_target"] == TARGET
            for v in pilot["rows"][0]["keyword_routes"]
        ),
        "Pilot did not exercise the keyword emitter",
    )
    if args.verified_pilot is not None:
        require(
            private_bytes(args.verified_pilot) == encoded(pilot), "Private checked pilot differs"
        )
    return {**anchors, "rows": items}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg-data", "historical", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--verified-pilot", type=Path)
    args = a.parse_args()
    raw = encoded(run(args))
    save_once(args.out, raw)
    require(private_bytes(args.out) == raw, "Private readback failed")
    print(digest(raw))


if __name__ == "__main__":
    main()
