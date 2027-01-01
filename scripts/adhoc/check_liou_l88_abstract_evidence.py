"""Compare the curated L88 abstract findings with September BacDive edges.

Inputs: frozen KG and private citation evidence roots. Output: one TSV with
physical identities and source/abstract roles. EdgeMech review, 2026-12-13.
"""

import argparse
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from itertools import islice
from pathlib import Path

SUBJECT = "kgmicrobe.strain:bacdive_164731"
DOI = "10.1099/ijsem.0.003346"
REF = "/87789/Reference/3"
REFERENCE_ID = "67914"
NATIVE_FIRST_LINE = 24657461
NATIVE_LAST_LINE = 24658228
PILOT_ORDINAL = 5926397
CORE = "bacdive-field-med-abstracts-20261210/responses/ab79d806251dd30f93d9e5ff8b5ef4460737ce10104582acfb9e9e77a62d5c09.json"
UNION = "field-citation-map-union-seven-782-20261212-v2/lookup.sqlite"
RELEASED = "release-field-citation-evidence-20261212/full.sqlite"
NONLITERAL = "bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite"
PINS = {
    "data/merged/20260929/merged-kg_edges.tsv": "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
    "data/transformed/bacdive/edges.tsv": "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    "data/raw/bacdive_strains.json": "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2",
    CORE: "ee2cfd8d210eba386c76bf8e50f8202b66f9b41627b9706b403920abc1c42ff6",
    UNION: "98caabb784646acb61f77b0f461a718a596835340b8ba17234ef63f466539230",
    RELEASED: "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030",
    NONLITERAL: "a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5",
}
# Curated from the complete primary abstract. These are endpoint-specific
# observations about L88. The general taxonomic comparison mentions other strains.
HAS = "biolink:has_phenotype"
MENTIONS = {
    (HAS, "METPO:1000698"): "Gram-stain-positive",
    (HAS, "METPO:1000703"): "non-motile",
    (HAS, "METPO:1000681"): "rod-shaped",
    ("METPO:2000303", "EC:1.11.1.6"): "catalase-negative",
    (HAS, "METPO:1000605"): "facultative anaerobic",
    ("biolink:close_match", "kgmicrobe.strain:BCRC-12945"): "BCRC 12945",
    ("biolink:close_match", "kgmicrobe.strain:NBRC-113535"): "NBRC 113535",
}


def check_file(root, name):
    path = root / name
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PINS[name]:
            raise ValueError(f"Input hash differs: {name}")
    return path


def strain_rows(path):
    result = []
    prefix = SUBJECT.encode() + b"\t"
    with path.open("rb") as stream:
        header = next(stream).decode().rstrip("\r\n").split("\t")
        for line, raw in enumerate(stream, 2):
            if raw.startswith(prefix):
                fields = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
                result.append((line, hashlib.sha256(raw).hexdigest(), fields))
    return result


def db(path):
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


def bound_position(db_source, ordinal, family, qualification, occurrence, digest):
    """Resolve the union entry against the owning database's native route schema."""
    if family == "released DOI":
        witness = db_source.execute(
            "select record_pointer,map_status,candidates from originals where ordinal=? and doi=? "
            "and occurrence_id=? and row_sha256=?",
            (ordinal, DOI, occurrence, digest),
        ).fetchone()
        if witness is None:
            raise ValueError(f"Missing matching literal source original: {ordinal}")
        record_pointer, status, blob = witness
        [candidate] = json.loads(blob)
        [route] = candidate["bindings"]
        if not (
            status == qualification == "matched_unique_position"
            and record_pointer == "/87789"
            and route["reference_id"] == REFERENCE_ID
            and route["candidate_items"] == [REF]
            and route["matching_doi_fields"] == [REF + "/doi~1url"]
        ):
            raise ValueError(f"Literal DOI witness differs: {ordinal}")
        return candidate["position"]

    if family != "nonliteral DOI":
        raise ValueError(f"Unexpected source family: {family}")
    witness = db_source.execute(
        "select support,witnesses from works join originals using (ordinal) where ordinal=? "
        "and doi=? and occurrence_id=? and row_sha256=?",
        (ordinal, DOI, occurrence, digest),
    ).fetchone()
    if witness is None:
        raise ValueError(f"Missing matching nonliteral source original: {ordinal}")
    support, blob = witness
    evidence = json.loads(blob)
    [route] = evidence["bindings"]
    position = route["position"]
    if isinstance(position, str):
        classified = (
            support == "direct_field"
            and evidence.get("position_extent") == qualification == "single_matching_field"
        )
    else:
        classified = support == qualification == "matched_unique_position"
    if not (
        classified
        and route["reference_id"] == REFERENCE_ID
        and route["item"] == REF
        and route["doi_field"] == REF + "/doi~1url"
        and evidence["candidate_positions"] == [position]
    ):
        raise ValueError(f"Nonliteral DOI witness differs: {ordinal}")
    return position


def position_from_bound_item(source, n, pos, record, edge):
    if isinstance(pos, str):
        prefix = "/87789/Morphology/cell morphology/"
        name = pos.removeprefix(prefix)
        if name == pos or source != "nonliteral DOI":
            raise ValueError(f"Unexpected literal field {n}: {pos}")
        parent = record["Morphology"]["cell morphology"]
        targets = {
            ("gram stain", "positive"): "METPO:1000698",
            ("motility", "no"): "METPO:1000703",
            ("cell shape", "rod-shaped"): "METPO:1000681",
        }
        if edge["predicate"] != HAS or targets[name, parent[name]] != edge["object"]:
            raise ValueError(f"Morphology endpoint differs: {n}")
        field = pos
    else:
        if (
            not isinstance(pos, list)
            or len(pos) != 3
            or any(type(i) is not int or i < 0 for i in pos)
        ):
            raise ValueError(f"Invalid native field position {n}: {pos}")
        section, index, slot = pos
        if (section, slot) == (3, 3) and source == "released DOI":
            key = "metabolite utilization"
            parent = record["Physiology and metabolism"][key][index]
            if f"CHEBI:{parent['Chebi-ID']}" != edge["object"]:
                raise ValueError(f"Substrate differs: {n}")
            signs = {
                "METPO:2000002": ("assimilation", "+"),
                "METPO:2000003": ("builds acid from", "+"),
                "METPO:2000011": ("fermentation", "+"),
                "METPO:2000027": ("assimilation", "-"),
                "METPO:2000028": ("builds acid from", "-"),
                "METPO:2000030": ("builds gas from", "-"),
                "METPO:2000039": ("hydrolysis", "-"),
                "METPO:2000044": ("reduction", "-"),
            }
            if signs[edge["predicate"]] != (
                parent["kind of utilization tested"],
                parent["utilization activity"],
            ):
                raise ValueError(f"Utilization predicate differs: {n}")
        elif (section, slot) == (5, 2) and source == "nonliteral DOI":
            key = "enzymes"
            parent = record["Physiology and metabolism"][key][index]
            signed_predicate = {"+": "METPO:2000302", "-": "METPO:2000303"}[parent["activity"]]
            if edge["object"] != f"EC:{parent['ec']}" or edge["predicate"] != signed_predicate:
                raise ValueError(f"Enzyme endpoint or sign differs: {n}")
        else:
            raise ValueError(f"Unexpected compact field {n}: {pos}")
        field = f"/87789/Physiology and metabolism/{key}/{index}"
    if parent["@ref"] != 67914:
        raise ValueError(f"Raw field reference differs: {n}")
    return field


def main(kg, evidence, out, pilot):
    paths = {name: check_file(kg if name.startswith("data/") else evidence, name) for name in PINS}
    with paths["data/raw/bacdive_strains.json"].open("rb") as stream:
        raw = b"".join(islice(stream, NATIVE_FIRST_LINE - 1, NATIVE_LAST_LINE))
    record = json.loads(raw.strip().removesuffix(b","))
    ref = record["Reference"][3]
    if (record["General"]["BacDive-ID"], ref["@id"], ref["doi/url"]) != (164731, 67914, DOI):
        raise ValueError("Wrong native record or numbered reference")
    results = json.loads(paths[CORE].read_bytes())["resultList"]["result"]
    [paper] = [
        r
        for r in results
        if (r.get("source"), r.get("pmid"), r.get("doi")) == ("MED", "30888315", DOI)
    ]
    if any(term not in paper["abstractText"] for term in MENTIONS.values()):
        raise ValueError("The curated abstract evidence differs")
    release = strain_rows(paths["data/merged/20260929/merged-kg_edges.tsv"])
    supplier = strain_rows(paths["data/transformed/bacdive/edges.tsv"])
    # Preserve full supplier fields and require exactly one matching supplier row.
    by_values = {}
    for line, _, fields in supplier:
        ident = tuple(sorted(fields.items()))
        if ident in by_values:
            raise ValueError(f"Repeated supplier preimage at {line}")
        by_values[ident] = line
    names = supplier[0][2].keys()
    with db(paths[UNION]) as index, db(paths[RELEASED]) as literal, db(paths[NONLITERAL]) as extra:
        bindings = {
            n: (occurrence, digest, family, qualification)
            for n, occurrence, digest, family, qualification in index.execute(
                "select ordinal,occurrence_id,row_sha256,family,qualification from lookup "
                "where doi=? and sole_or_all=1",
                (DOI,),
            )
        }
        sources = {"released DOI": literal, "nonliteral DOI": extra}
        rows = []
        seen = set()
        for line, digest, fields in release:
            n = line - 1
            if fields["predicate"] == "biolink:subclass_of" or (pilot and n != PILOT_ORDINAL):
                continue
            preimage = tuple(sorted((name, fields[name]) for name in names))
            producer_line = by_values[preimage]
            position = ""
            if n in bindings:
                seen.add(n)
                occurrence, expected, family, qualification = bindings[n]
                if digest != expected:
                    raise ValueError(f"Occurrence row hash differs: {n}")
                pos = bound_position(sources[family], n, family, qualification, occurrence, digest)
                position = position_from_bound_item(family, n, pos, record, fields)
            key = fields["predicate"], fields["object"]
            rows.append((n, digest, producer_line, *key, position, MENTIONS.get(key, "")))
        if seen != ({PILOT_ORDINAL} if pilot else bindings.keys()):
            raise ValueError("Unaccounted strict original")
    headers = (
        "ordinal",
        "row_sha256",
        "producer_line",
        "predicate",
        "object",
        "qualified_native_field",
        "explicit_abstract_finding",
    )
    with out.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    main(args.kg.resolve(), args.evidence.resolve(), args.out, args.pilot)
