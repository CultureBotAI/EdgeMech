"""Trace September BacDive catalogue classifications to the archived identifier fields (2026-12-11).

Inputs are the selected scope, physical release, finalized producer and its original catalogue.
Output is a private occurrence/field index with separate publication and source citation roles.
"""
import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.compute as pc
from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, ReleaseLookup, checked, digest
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE
from verify_bacdive_med_completeness_20261210 import require

PREFIX = "kgmicrobe.assay:"
SOURCE = "infores:bacdive"
TARGET = "MICRO:0000903"
PREDICATE = "biolink:subclass_of"
RELATION = "rdfs:subClassOf"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
CATALOGUE = "bcbbae81696b41691da740f78ec292204f6551675ba01e8d95217a62699e7205"
CONTROL = "af178df024b5a13643770ebfb0bd369861f27aee12851b8d52028234af78e925"
ARCHIVE = {"raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
           "raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6"}
REVISION = "1408e7099d039026d7611c240938d8e177753406"
CODE = {"kg_microbe/transform_utils/bacdive/bacdive.py": "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e",
        "kg_microbe/utils/mapping_file_utils.py": "c96298af2f9edf7f74be5f50a142039e5b9ac98cf54946d1280930feefe2f122"}
PMID = re.compile(r"(?:\bPMID\s*[:=]?\s*|pubmed(?:\.ncbi\.nlm\.nih\.gov|/?)?/)([0-9]+)\b", re.I)
BIB = re.compile(r"reference|bibliograph|citation|publication|pubmed|pmid|^doi$|^@ref$", re.I)


def citations(value, path="", field=""):
    """Retain bibliographic identifiers, paths and untyped citation-field presence only."""
    found = []
    if isinstance(value, dict):
        for name, item in value.items():
            child = path + "/" + name.replace("~", "~0").replace("/", "~1")
            if BIB.search(name):
                found.append([child, "citation_field"])
            found.extend(citations(item, child, name))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found.extend(citations(item, f"{path}/{i}", field))
    elif type(value) in (str, int):
        text = str(value)
        found.extend([path, "doi", raw, normalized] for raw, _, _, normalized in doi_literals(text))
        pmids = set(PMID.findall(text))
        if field.lower() in ("pmid", "pubmed", "pubmed_id") and text.isascii() and text.isdecimal():
            pmids.add(text)
        found.extend([path, "pmid", pmid] for pmid in sorted(pmids))
    return found


def catalogue_owners(data, subjects):
    owners = defaultdict(list)
    for i, kit in enumerate(data["api_kits"]):
        name = kit.get("kit_name")
        if not name:
            continue
        for j, item in enumerate(kit.get("wells", [])):
            types, label = item.get("type"), item.get("name")
            if not label or not types or types[0] not in ("enzyme", "chemical"):
                continue
            subject = (PREFIX + name + "_" + label).replace(" ", "_")
            if subject not in subjects:
                continue
            base = f"/api_kits/{i}"
            parent = f"{base}/wells/{j}"
            kit_fields = {key: val for key, val in kit.items() if key != "wells"}
            owners[subject].append(dict(kit_name_pointer=base + "/kit_name", item_name_pointer=parent + "/name",
                eligible_type_pointer=parent + "/type/0", item_citations=citations(item, parent),
                enclosing_kit_citations=citations(kit_fields, base)))
    return owners


def selected(f):
    return (f["subject"].startswith(PREFIX) and f["primary_knowledge_source"] == SOURCE
            and (f["predicate"], f["object"], f["relation"]) == (PREDICATE, TARGET, RELATION))


def released(reader, ordinal):
    rows, excluded = [], 0
    for i, part in enumerate(reader.census["partitions"]):
        if ordinal is not None and not part["first_row"] <= ordinal <= part["last_row"]:
            continue
        table, bits = reader.shard(i)
        if ordinal is not None:
            table = table.slice(ordinal - part["first_row"], 1)
        for entry in table.filter(pc.starts_with(table["source_row"], PREFIX.encode())).to_pylist():
            raw = entry["source_row"]
            fields = dict(zip(reader.census["source"]["header"], raw.rstrip(b"\r\n").decode().split("\t"), strict=True))
            if not selected(fields):
                continue
            n = entry["row_number"]
            h = digest(raw)
            urn = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                                row_number=n, row_sha256=h)
            require((entry["row_sha256"], entry["occurrence_id"]) == (h, urn), "Physical identity differs")
            offset = n - part["first_row"]
            if not bits[offset // 8] & (1 << (offset % 8)):
                excluded += 1
                continue
            rows.append((dict(ordinal=n, occurrence_id=urn, row_sha256=h, subject=fields["subject"],
                              shard_sha256=part["sha256"], release_publications=fields["publications"]), fields))
    return rows, excluded


def producer_rows(path, subjects):
    result = defaultdict(list)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        header = next(stream)
        h.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        for line, raw in enumerate(stream, 2):
            h.update(raw)
            if not raw.startswith(PREFIX.encode()):
                continue
            fields = dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            if fields["subject"] in subjects and selected(fields):
                result[fields["subject"]].append((line, digest(raw), fields))
    require(h.hexdigest() == PRODUCER, "Finalized producer differs")
    return result


def trace(reader, catalogue, producer, ordinal):
    enrolled, excluded = released(reader, ordinal)
    subjects = {row["subject"] for row, _ in enrolled}
    owners = catalogue_owners(catalogue, subjects)
    historical = producer_rows(producer, subjects)
    counts = Counter()
    rows = []
    for row, fields in enrolled:
        subject = row["subject"]
        candidates = owners[subject]
        row["catalogue_owners"] = candidates
        row["producer_witnesses"] = []
        for line, h, previous in historical[subject]:
            require(all(fields[k] == v for k, v in previous.items()), "Finalized producer fields differ")
            row["producer_witnesses"].append([line, h])
        counts["with_one_producer"] += len(row["producer_witnesses"]) == 1
        counts["with_one_catalogue_owner"] += len(candidates) == 1
        counts["with_any_item_citation_evidence"] += any(c["item_citations"] for c in candidates)
        counts["with_any_enclosing_kit_citation_evidence"] += any(c["enclosing_kit_citations"] for c in candidates)
        counts["with_release_publications"] += bool(row["release_publications"])
        rows.append(row)
    require(len(rows) == len({r["ordinal"] for r in rows}) == len({r["occurrence_id"] for r in rows}),
            "Nonunique physical identities")
    return dict(rows=rows, counts=counts, eligible=len(rows), excluded=excluded, distinct_subjects=len(subjects),
                category_target=TARGET, producer_category_source="constant in archived BacDive writer",
                eligibility_rule="frozen exact admitted ontology tuple filter",
                semantic_disposition="catalogue hierarchy declaration outside ordinary organism review",
                ordinary_originals_added=0,
                strain_record_scope="no strain endpoint or strain-record input to this classification",
                new_assessments=0, inputs=dict(catalogue=CATALOGUE, census=CENSUS, scope=SCOPE, release=RELEASE,
                    release_member=MEMBER, producer=PRODUCER, archive=ARCHIVE, code=CODE, revision=REVISION))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "kg", "archive", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--control-ordinal", type=int, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    previous = protected(args.verified_pilot) if args.verified_pilot else None
    for file, pin in CODE.items():
        data = subprocess.check_output(["git", "-C", str(args.kg), "show", f"{REVISION}:{file}"])
        require(digest(data) == pin, "Archived decoder changed")
    for file, pin in ARCHIVE.items():
        registry = json.loads(checked(args.archive / file, pin))["scientific"]
        require(registry["assay_kits_simple.json"]["sha256"] == CATALOGUE, "Producer input identity changed")
    catalogue = json.loads(checked(args.kg / "data/raw/assay_kits_simple.json", CATALOGUE))
    reader = ReleaseLookup(args.census, args.scope, json.loads(checked(args.census / "census-manifest.json", CENSUS)),
        json.loads(checked(args.scope / "selected-scope-manifest.json", SCOPE)), None, {})
    producer = args.kg / "data/transformed/bacdive/edges.tsv"
    control = trace(reader, catalogue, producer, args.control_ordinal)
    row, = control["rows"]
    identity = "|".join(str(row[k]) for k in ("ordinal", "occurrence_id", "row_sha256"))
    require(digest(identity.encode()) == CONTROL and len(row["producer_witnesses"]) == 1
            and len(row["catalogue_owners"]) == 1, "Control differs")
    result = packed(encode(control), 6)
    if previous is not None:
        require(previous == result, "Saved one-original control differs")
        full = trace(reader, catalogue, producer, None)
        require([r for r in full["rows"] if r["ordinal"] == row["ordinal"]] == [row], "Pilot/full differs")
        result = packed(encode(full), 6)
    publish(args.out, result)
    require(protected(args.out) == result, "Persisted result differs")
    print(digest(result))


if __name__ == "__main__":
    main()
