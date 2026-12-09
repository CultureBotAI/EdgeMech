"""Resolve the six external definition-source locators in the #376 matrix, 2026-12-09.

Inputs are the published audit matrix and pinned PATO JSON, OMP OBO and CMPO OBO.
Output is a private term-level JSON projection. No METPO definitions are inferred.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from prepare_bacdive_citation_20261208 import save_once

MATRIX_SHA256 = "a473b5be3877ee72d866cdbbc8caf9c9d29611b35701a4cbd8e7cd2096f94bf2"
PATO_SHA256 = "b129f5f5e968e4a8675bb9d6cb3a40668f1c5a2783bef81b30c86c563ce5d46d"
OBO_BLOBS = {
    "OMP": "034322fc43547c1f9b4093ef95841a9ad92a62b5",
    "CMPO": "7134ac180db4942fedddfff102b81bd098eed3ae",
}
OBO_SHA256 = {
    "OMP": "d31f1a993c392ef038278b1f3ed98689d32e0c7b67db8591a238e7a927997061",
    "CMPO": "18a968c6d886352239d887a7cf94b49d93f321ad142801439588375e8c4619df",
}
EBI_VERSION_SHA256 = "c6e35a9c0c2535bfb225864124f53e3c935641ebd8f5ec4d3b725b000b154ea0"
EBI_TERM_SHA256 = "9609273381900077028072111c721ce5752abe779cc1aa53a43e5e4636be9375"
PILOT = "METPO:1000669"


def pinned_json(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"JSON source digest differs for {path.name}")
    return json.loads(raw)


def obo_terms(path, prefix, wanted):
    raw = path.read_bytes()
    git_blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    file_sha256 = hashlib.sha256(raw).hexdigest()
    if git_blob != OBO_BLOBS[prefix] or file_sha256 != OBO_SHA256[prefix]:
        raise ValueError(f"{prefix} file differs from the pinned Git blob")
    header, *blocks = re.split(r"(?m)^\[", raw.decode().replace("\r\n", "\n"))
    version = next((s.removeprefix("data-version: ") for s in header.splitlines()
                    if s.startswith("data-version: ")), None)
    selected = {}
    for block in blocks:
        if not block.startswith("Term]\n"):
            continue
        identifier = re.search(r"(?m)^id: (.+)$", block)
        if identifier is None or identifier[1] not in wanted:
            continue
        fields = {}
        for line in block.splitlines()[1:]:
            key, sep, value = line.partition(": ")
            if sep:
                fields.setdefault(key, []).append(value)
        ids = fields.get("id", [])
        curie = ids[0]
        if len(ids) != 1 or curie in selected or len(fields.get("name", [])) != 1:
            raise ValueError(f"Ambiguous {curie}")
        defs = fields.get("def", [])
        if len(defs) > 1 or fields.get("is_obsolete", ["false"]) != ["false"]:
            raise ValueError(f"Unexpected definition or obsolete term {curie}")
        definition = re.fullmatch(r'"((?:[^"\\]|\\.)*)"\s*\[.*\]', defs[0]) if defs else None
        if defs and not definition:
            raise ValueError(f"Unparsed definition for {curie}")
        selected[curie] = {"label": fields["name"][0], "definition": definition[1] if defs else None,
                           "parent_ids": sorted(p.split(" ! ")[0] for p in fields.get("is_a", []))}
    if set(selected) != wanted:
        raise ValueError(f"Missing requested {prefix} term")
    return {"git_blob": git_blob, "data_version": version, "file_sha256": file_sha256}, selected


def check_ebi_cmpo(directory, term):
    metadata = pinned_json(directory / "cmpo-ebi-version.json", EBI_VERSION_SHA256)
    response = pinned_json(directory / "cmpo-ebi-term.json", EBI_TERM_SHA256)
    record, = response["_embedded"]["terms"]
    iri = "http://www.ebi.ac.uk/cmpo/CMPO_0000365"
    version = "http://www.ebi.ac.uk/cmpo/releases/2017-12-19/cmpo.owl"
    count = response["page"]["totalElements"]
    if (metadata["ontologyId"] != "cmpo" or metadata["config"]["versionIri"] != version
            or type(count) is not int or count != 1 or record["iri"] != iri
            or record["ontology_name"] != "cmpo" or record["is_obsolete"] is not False
            or record["is_defining_ontology"] is not True or record["obo_id"] != "CMPO:0000365"
            or record["label"] != term["label"] or record["description"] != [term["definition"]]):
        raise ValueError("EBI term or release differs from the tagged CMPO authority")
    return {"version_iri": version, "version_response_sha256": EBI_VERSION_SHA256,
            "term_response_sha256": EBI_TERM_SHA256}


def resolve(args):
    matrix = pinned_json(args.matrix, MATRIX_SHA256)
    selected = [t for t in matrix["terms"] if not args.first or t["id"] == PILOT]
    if len(selected) != (1 if args.first else 9):
        raise ValueError("Unexpected cohort size")
    rows = []
    for term in selected:
        sheet = term["public_sheet"]
        if sheet != term["committed_template"] or sheet["definition"] or any(
            node["explicit_definition"] is not None for node in term["ontology_nodes"].values()
        ):
            raise ValueError("Unexpected METPO source bindings")
        literal = sheet["definition source"]
        locators = [s.replace("http://www.ebi.ac.uk/cmpo/CMPO_", "CMPO:") for s in literal.split("|") if s]
        if any(not re.fullmatch(r"(PATO|OMP|CMPO):[0-9]{7}", s) for s in locators):
            raise ValueError("Unexpected external locator")
        rows.append({"id": term["id"], "occurrences": term["occurrences"], "label": sheet["label"],
                     "source_field": literal, "locators": locators, "metpo_definition": None})
    wanted = {s for t in rows for s in t["locators"]}
    graph, = pinned_json(args.pato, PATO_SHA256)["graphs"]
    versions = {"PATO": {"version_iri": graph["meta"]["version"], "file_sha256": PATO_SHA256}}
    terms = {}
    prefix = "http://purl.obolibrary.org/obo/"
    for node in graph["nodes"]:
        curie = node["id"].removeprefix(prefix).replace("_", ":")
        if curie in wanted:
            if curie in terms or node["type"] != "CLASS":
                raise ValueError(f"Ambiguous {curie}")
            terms[curie] = {"label": node["lbl"], "definition": node["meta"]["definition"]["val"],
                            "parent_ids": sorted(e["obj"].removeprefix(prefix).replace("_", ":")
                                                 for e in graph["edges"] if e["sub"] == node["id"]
                                                 and e["pred"] == "is_a")}
    for namespace, path in (("OMP", args.omp), ("CMPO", args.cmpo)):
        group = {curie for curie in wanted if curie.startswith(namespace + ":")}
        if group:
            if path is None:
                raise ValueError(f"Supply the {namespace} OBO file")
            versions[namespace], result = obo_terms(path, namespace, group)
            terms.update(result)
    if set(terms) != wanted:
        raise ValueError("Term coverage differs from requested source fields")
    if "CMPO" in versions:
        if not args.ebi:
            raise ValueError("Supply the two EBI CMPO response files with --ebi")
        versions["CMPO"]["ebi"] = check_ebi_cmpo(args.ebi, terms["CMPO:0000365"])
    return {"matrix_sha256": MATRIX_SHA256, "rows": rows, "external_terms": terms, "sources": versions,
            "occurrences": sum(t["occurrences"] for t in rows), "scientific_review_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("matrix", "pato", "omp", "cmpo", "ebi", "output"):
        parser.add_argument("--" + option, required=option in ("matrix", "pato", "output"), type=Path)
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    encoded = json.dumps(resolve(args), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    save_once(args.output, encoded.encode("utf-8"))


if __name__ == "__main__":
    main()
