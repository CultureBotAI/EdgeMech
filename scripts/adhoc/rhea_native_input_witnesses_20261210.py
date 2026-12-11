"""Export directed native Rhea participant witnesses from the pinned v142 RDF and TSV, 2026-12-10.

The release comparison invokes this offline subprocess in KG-Microbe's environment.
The only output is JSON on stdout. The optional subject restricts chemical traversal
to the selected LR or RL reaction after the native family membership is validated.
"""

import argparse
import hashlib
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

INPUT_SHA256 = {
    "rhea.rdf.gz": "8ee48d7044cf3eef1001fa730dae2a491902ab25b259b519d6826796bb8acedf",
    "rhea-directions.tsv": "deae1911da372c70ee8fc97992809c7923e63b288a8702fc4396edcb2633fb04",
}


def checked_bytes(cache, name):
    data = (cache / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != INPUT_SHA256[name]:
        raise ValueError(f"Unexpected SHA-256 for {name}")
    return data


def project(families, native, subject, *, side_predicate, label, compact_compound):
    rows = []
    labels = {}
    for family in families:
        for member, direction in ((family.lr, "LR"), (family.rl, "RL")):
            if subject is not None and subject != member:
                continue
            record = native.reactions[member]
            (labels[member],) = record[label]
            (side,) = record[side_predicate]
            by_chemical = defaultdict(list)
            for witness in native.chemical_participants(side):
                by_chemical[witness.chebi_id].append(
                    [
                        witness.route,
                        compact_compound(witness.compound_iri),
                        witness.participant_iri,
                        witness.reactive_part_iri,
                    ]
                )
            for chemical, paths in by_chemical.items():
                rows.append([member, chemical, family.master, direction, sorted(paths)])
    if subject is not None and subject not in labels:
        raise ValueError("Selected subject is outside the authenticated LR/RL cohort")
    return {"rows": sorted(rows), "reaction_labels": labels, "input_sha256": INPUT_SHA256}


def export(cache, subject=None, side=None, *, citations=False):
    from kg_microbe.transform_utils.rhea_mappings import native_graph, native_rdf, reaction_families
    from kg_microbe.transform_utils.rhea_mappings.native_graph import native_curie
    from kg_microbe.transform_utils.rhea_mappings.native_rdf import LABEL, RH, load_native_rdf
    from kg_microbe.transform_utils.rhea_mappings.reaction_families import (
        load_reaction_families,
        validate_family_cohort,
    )

    directions = checked_bytes(cache, "rhea-directions.tsv")
    families = load_reaction_families(io.StringIO(directions.decode("utf-8")))
    native = load_native_rdf(io.BytesIO(checked_bytes(cache, "rhea.rdf.gz")), compressed=True)
    validate_family_cohort(families, native.reactions)
    if citations:
        members = {member for family in families for member in (family.lr, family.rl)}
        if subject is not None:
            if subject not in members:
                raise ValueError("Selected reaction is outside the directed family")
            members = {subject}
        result = {"citations": {key: sorted(native.reactions[key].get(RH + "citation", ()))
                                for key in sorted(members)}, "input_sha256": INPUT_SHA256}
    else:
        result = project(
            families,
            native,
            subject,
            side_predicate=RH + {None: "substrates", "input": "substrates", "output": "products"}[side],
            label=LABEL,
            compact_compound=native_curie,
        )
    result["module_sha256"] = {module.__name__.rsplit(".", 1)[-1]: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
                               for module in (native_graph, native_rdf, reaction_families)}
    if side is not None:
        result["participant_side"] = side
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--subject")
    parser.add_argument("--side", choices=("input", "output"))
    parser.add_argument("--citations", action="store_true", help="Export only directed-reaction citation values")
    arguments = parser.parse_args()
    json.dump(
        export(arguments.cache, arguments.subject, arguments.side, citations=arguments.citations),
        sys.stdout,
        sort_keys=True,
        separators=(",", ":"),
    )
    sys.stdout.write("\n")
