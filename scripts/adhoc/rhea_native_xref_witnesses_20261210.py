"""Export exact native EC/GO cross-references and reaction roles for the September comparison.

Called offline in the KG-Microbe runtime with the retained 141/142 directories, 2026-12-10.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from rhea_native_input_witnesses_20261210 import INPUT_SHA256

RDF = {
    "141": "c5ece10984a2f7c4c95c241cde134b108f0dc865335b232bdd77e67e5f074078",
    "142": INPUT_SHA256["rhea.rdf.gz"],
}
DIRECTIONS = {
    "141": "0b62f0cd92991b89e7b6e05707e671e80787527c30192b3d44cf7fc05a5c748f",
    "142": INPUT_SHA256["rhea-directions.tsv"],
}


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Native source changed")
    return data


def export(cache, version, selected):
    from kg_microbe.transform_utils.rhea_mappings import native_graph, native_rdf

    native = native_rdf.load_native_rdf(
        io.BytesIO(checked(cache / "rhea.rdf.gz", RDF[version])), compressed=True
    )
    directions = csv.reader(
        io.StringIO(checked(cache / "rhea-directions.tsv", DIRECTIONS[version]).decode()),
        delimiter="\t",
    )
    if next(directions) != ["RHEA_ID_MASTER", "RHEA_ID_LR", "RHEA_ID_RL", "RHEA_ID_BI"]:
        raise ValueError("Direction headers changed")
    roles = {}
    for n, ids in enumerate(directions, 2):
        for member, direction in zip(ids, ("UN", "LR", "RL", "BI"), strict=True):
            key = "RHEA:" + member
            if key in roles or not member.isdecimal():
                raise ValueError("Ambiguous reaction family")
            roles[key] = ["RHEA:" + ids[0], direction, n]
    rows = []
    for subject, values in native.reactions.items():
        if selected is not None and selected != subject:
            continue
        for target, _ in native_graph.native_xrefs(values):
            predicate = (
                native_rdf.RH + "ec" if target.startswith("EC:") else native_rdf.RDFS + "seeAlso"
            )
            obj = (
                "http://purl.uniprot.org/enzyme/" + target[3:]
                if target.startswith("EC:")
                else "http://purl.obolibrary.org/obo/" + target.replace(":", "_")
            )
            if obj not in values[predicate]:
                raise ValueError("Native cross-reference differs from the original RDF property")
            (status,) = values[native_rdf.RH + "status"]
            rows.append([subject, target, predicate, obj, status, roles.get(subject)])
    return {
        "rows": rows,
        "rdf": RDF[version],
        "directions": DIRECTIONS[version],
        "modules": {
            m.__name__.rsplit(".", 1)[1]: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
            for m in (native_graph, native_rdf)
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--subject")
    args = parser.parse_args()
    print(
        json.dumps({v: export(args.cache / v, v, args.subject) for v in RDF}, separators=(",", ":"))
    )
