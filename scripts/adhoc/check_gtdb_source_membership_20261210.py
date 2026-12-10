"""Compare eligible September assembly classifications with retained GTDB taxonomy, 2026-12-10.

Extends #556. Read two frozen taxonomy files, the September graph and its scope.
Save a private one-original or full comparison. No sequences or scientific verdicts.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from compare_gtdb_assembly_relations_20261210 import (
    ASSEMBLY,
    MEMBER,
    OLD,
    PILOT,
    PILOT_OLD,
    SEPT,
    SEPT_EDGE,
    SOURCE,
    scan,
)
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, checked, eligibility
from prepare_bacdive_citation_20261208 import encoded

TAXONOMY = {
    "ar53_taxonomy.tsv": "f20b8005ba2e0363ae00a3169211155f6b869787f6053a43e2558ced18acd844",
    "bac120_taxonomy.tsv": "12de91fa3b1267cc2aeec843d6b9382aa98175b1e1d64804095eb09db80b3c4f",
}
ACCESSION = re.compile(rb"(?:RS_(GCF_[0-9]+\.[0-9]+)|GB_(GCA_[0-9]+\.[0-9]+))")
PILOT_ASSEMBLY = b"GCF_000378165.1"
PILOT_NATIVE = "b37c98c2432923c41d98020672ef358ee6c85766d4104e515a279a865fbf69fc"


def taxonomy_rows(directory, only_accession):
    """Index exact versions and terminal species, keeping a physical file and line locator."""
    rows = {}
    for filename, expected in TAXONOMY.items():
        checksum = hashlib.sha256()
        with (directory / filename).open("rb") as stream:
            for number, line in enumerate(stream, 1):
                checksum.update(line)
                raw_id, lineage = line.rstrip(b"\r\n").split(b"\t")
                match = ACCESSION.fullmatch(raw_id)
                if match is None:
                    raise ValueError(f"Unexpected GTDB accession at {filename}:{number}")
                accession = match[1] or match[2]
                if only_accession is not None and accession != only_accession:
                    continue
                species = lineage.rsplit(b";", 1)[-1]
                if not species.startswith(b"s__") or len(species) == 3 or accession in rows:
                    raise ValueError(f"Missing species or repeated accession at {filename}:{number}")
                rows[accession] = (
                    b"GTDB:" + species.replace(b" ", b"_"), filename, number,
                    hashlib.sha256(line).hexdigest() if accession == PILOT_ASSEMBLY else None,
                )
        if checksum.hexdigest() != expected:
            raise ValueError(f"Different retained taxonomy file: {filename}")
    return rows


def compare(release, scope, directory, full):
    manifest = json.loads(checked(release / "manifest.json", SEPT))
    mask, first, last, scope_metadata = eligibility(scope, None)
    if (scope_metadata["release_manifest_sha256"], scope_metadata["edge_member_sha256"],
            first, last) != (SEPT, SEPT_EDGE, 1, 17637435):
        raise ValueError("Different September eligibility mask")
    rows = taxonomy_rows(directory, None if full else PILOT_ASSEMBLY)
    seen = set()
    counts = Counter()
    by_file = Counter()
    exceptions = []
    pilot = None

    def visit(ordinal, line, pair, direction, predicate, relation, source):
        nonlocal pilot
        if not full and ordinal != PILOT:
            return
        if direction != "forward" or source != SOURCE or (predicate, relation) != OLD or not mask[ordinal - 1]:
            return
        identifier, target = pair
        accession = identifier.removeprefix(ASSEMBLY)
        if accession in seen:
            raise ValueError(f"Multiple eligible species edges on one assembly at ordinal {ordinal}")
        seen.add(accession)
        native = rows.get(accession)
        if native is None:
            status = "missing_accession"
        else:
            status = "same_species" if target == native[0] else "different_species"
            by_file[native[1]] += 1
        counts[status] += 1
        if ordinal == PILOT or status != "same_species":
            witness = {
                "ordinal": ordinal, "release_row_sha256": hashlib.sha256(line).hexdigest(),
                "accession": accession.decode(), "released_species": target.decode(), "status": status,
                "native_species": native[0].decode() if native else None,
                "native_file": native[1] if native else None, "native_line": native[2] if native else None,
            }
            if ordinal == PILOT:
                if (accession != PILOT_ASSEMBLY or status != "same_species" or
                        witness["release_row_sha256"] != PILOT_OLD or native[3] != PILOT_NATIVE):
                    raise ValueError("Different pilot source or release occurrence")
                pilot = {**witness, "native_row_sha256": native[3]}
            if status != "same_species":
                exceptions.append(witness)

    with (release / MEMBER).open("rb") as stream:
        measured = scan(stream, visit)
    if measured["sha256"] != SEPT_EDGE or measured != manifest["members"][MEMBER]:
        raise ValueError("Different September edge member")
    if pilot is None or len(seen) != (901341 if full else 1):
        raise ValueError("Different eligible assembly classification cohort")
    return {
        "release_manifest_sha256": SEPT, "release_member_sha256": SEPT_EDGE,
        "scope_manifest_sha256": SCOPE, "scope_verification_sha256": SCOPE_REPLAY,
        "taxonomy_files_sha256": TAXONOMY, "eligible_occurrences_checked": len(seen),
        "same_species": counts["same_species"], "different_species": counts["different_species"],
        "missing_accession": counts["missing_accession"], "matched_accessions_by_file": dict(by_file),
        "source_accessions_without_an_eligible_edge": len(rows.keys() - seen), "pilot": pilot,
        "exceptions": exceptions, "individual_assessments_added": 0, "production_credit_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "scope", "taxonomy", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = compare(args.release, args.scope, args.taxonomy, False)
    result = pilot
    if args.verified_pilot is not None:
        if args.verified_pilot.read_bytes() != encoded(pilot):
            raise ValueError("Saved physical pilot differs")
        result = compare(args.release, args.scope, args.taxonomy, True)
        if result["pilot"] != pilot["pilot"]:
            raise ValueError("Pilot differs in the full comparison")
    payload = encoded(result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    publish(args.out, payload, allow_identical=True)
    checksum = hashlib.sha256(payload).hexdigest()
    print(checksum, result["eligible_occurrences_checked"], result["same_species"])


if __name__ == "__main__":
    main()
