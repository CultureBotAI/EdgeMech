r"""Prepare the single Madin habitat occurrence 13906828 for ordinary review, 2026-12-11.

READER is the EdgeMech checkout at db889e01609b1dcccbe3cc324b30895d415eec50.
Use the project Python, absolute paths, a private operator directory and a fresh pilot path:

    "$PYTHON" -B "$READER/scripts/adhoc/check_pending_native_original_ids_20261210.py" \
        --root "$EVIDENCE" --release "$KG/data/merged/20260929" \
        --comparison "$EVIDENCE/native-local-task52-check-20261210/compare-task52-three-706.json" \
        --comparison-sha256 0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4 \
        --ordinal 13906828 --out "$OUTPUT/operator/physical-pilot.json"

Reopen that pilot first. Stage the original private operator/CHECKED-INTAKES.sha256
and operator/READBACK.md alongside it. The former names the archived files in
--returns, and the latter carries the operator's private reading record.
--root is the M1 evidence directory, --kg the KG-Microbe checkout, and --admission its archived September
candidate-metadata-02/result.json. All other input locations are relative to
these roots. The helper writes the neutral and operator sections privately.
"""

import argparse
import csv
import json
import re
import subprocess
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, checked, digest
from prepare_bactotraits_gc_1698245_20261211 import (
    GROUPS,
    QUEUE,
    as_fields,
    checked_identity,
    json_bytes,
    require,
    select_lines,
)

ORDINAL = 13906828
SOURCE = "infores:madin_etal"
PREDICATE = "biolink:location_of"
TRIPLE = ("ENVO:00000035", PREDICATE, "NCBITaxon:466153")
PHYSICAL = "370da32c6bcb5b8f3e956b1996a499b6603c13e6aba650389eb0d0d3250d5c91"
CENSUS = "8010e943a07cd183ac2180da760eb87553f5cb9f92edc719e8ce2cb87a757d31"
EXCLUDED = "52295838e6598037355c569af55ef30237f03afbac5f9ec8fd5928d5524db45f"
INTAKES = "2450fb2cf4d2b6c981d5f873176611b653913358690a22b924e8e2205509f921"
PRIVATE_READBACK = "ae098469e8b06ec438baf67a59988e06ef299ab4d096b26b12b024e2f695c2d4"
ADMISSION = "8a8453f2e899dc78ad90bd883ddd03db376f49685664f1bc1961ac80a7dd2547"
PDF = "983b8b1dc6350e7592c1f9be6fbf639e6658a7e4f60dde2a8aacebef8c613804"
COMMIT = "1408e7099d039026d7611c240938d8e177753406"
GENERATOR = "kg_microbe/transform_utils/madin_etal/madin_etal.py"


def csv_projection(path, pin, index, columns):
    lines = checked(path, pin).splitlines(keepends=True)
    header, row = next(csv.reader([lines[0].decode()])), lines[index - 1]
    values = dict(zip(header, next(csv.reader([row.decode()])), strict=True))
    return dict(
        file=path.name,
        file_sha256=pin,
        physical_line=index,
        row_sha256=digest(row),
        fields={key: values[key] for key in columns},
    )


def source_chain(args, fields):
    kg, root = args.kg, args.root
    provenance = json.loads(checked(args.admission, ADMISSION))["inputs"]
    directory = Path("data/transformed/madin_etal")
    pins = {}
    for name in ("edges.tsv", "source_finalization.json"):
        suffix = (directory / name).parts
        candidates = [
            entry["sha256"]
            for path, entry in provenance.items()
            if Path(path).parts[-len(suffix) :] == suffix
        ]
        require(len(candidates) == 1, f"Missing or ambiguous admission for {name}")
        pins[name] = candidates[0]
    producer = kg / directory / "edges.tsv"
    member_sha = pins["edges.tsv"]
    descriptor = json.loads(
        checked(kg / directory / "source_finalization.json", pins["source_finalization.json"])
    )
    require(descriptor["members"]["edges.tsv"]["sha256"] == member_sha, "Finalization differs")
    header, rows = select_lines(producer, member_sha, {1360})
    cols = as_fields(header, rows[1360])
    require(all(fields[k] == v for k, v in cols.items()), "Admitted producer differs")
    require(
        tuple(cols[k] for k in ("subject", "predicate", "object")) == TRIPLE
        and cols["primary_knowledge_source"] == SOURCE
        and not cols["publications"],
        "Case or released publication field differs",
    )
    raw = csv_projection(
        kg / "data/raw/madin_etal.csv",
        "6100fc11679cd9facae65cad37a2969978bc64c3e57984d896f8147f78db6440",
        29099,
        (
            "tax_id",
            "species_tax_id",
            "data_source",
            "org_name",
            "species",
            "isolation_source",
            "ref_id",
        ),
    )
    env = csv_projection(
        kg / "data/raw/environments.csv",
        "99299fe635159712f95568783ad3b484230fb31781262f1f6f8bd84db4bc3048",
        8,
        ("Type", "ENVO_terms", "ENVO_ids"),
    )
    ref = csv_projection(
        root / "madin-fermentation-reference-1166-20261210/references.csv",
        "728a55c552d5cb6d0311a9103efc159de32b676288e6405996a1bbde00ce0cea",
        5004,
        ("ref_id", "ref_type", "reference"),
    )
    r, e, citation = raw["fields"], env["fields"], ref["fields"]
    require(
        "NCBITaxon:" + r["tax_id"] == TRIPLE[2]
        and r["isolation_source"] == e["Type"]
        and r["data_source"] == "fierer"
        and r["ref_id"] == citation["ref_id"] == "5003"
        and citation["reference"] == "doi.org/10.1099/ijs.0.65593-0"
        and list(zip(e["ENVO_ids"].split(", "), e["ENVO_terms"].split(", "), strict=True))
        == [("ENVO:00001998", "soil"), (TRIPLE[0], "marsh")],
        "Native source chain differs",
    )
    source = subprocess.run(
        ["git", "-C", str(kg), "show", COMMIT + ":" + GENERATOR], check=True, capture_output=True
    ).stdout
    require(
        digest(source) == "8c58f16615db47c622ff33e327b6939182db30cc536fa0065d3f9d2a9e270cf5",
        "Retained generator differs",
    )
    paper = checked(root / "singulisphaera-3221149-primary/publisher-pdf.response", PDF)
    limits = dict(
        producer_file_sha256=member_sha,
        producer_physical_line=1361,
        producer_row_sha256=digest(rows[1360]),
        admission_sha256=ADMISSION,
        finalization_sha256=pins["source_finalization.json"],
        retained_generator=GENERATOR,
        retained_generator_commit=COMMIT,
        retained_generator_sha256=digest(source),
        release_commit_label="1408e7099-dirty",
        historical_dirty_execution_verified=False,
        madin_reference_table_upstream_commit="396dcd4d98ca20b613ba280f5514611651b6fb91",
        primary_work_doi="10.1099/ijs.0.65593-0",
        primary_work_pmid="18450711",
        retained_pdf_sha256=PDF,
        retained_pdf_bytes=len(paper),
    )
    return {
        "neutral/PRODUCER.tsv": header + rows[1360],
        "neutral/NATIVE-FIELDS.json": json_bytes(
            {"compendium": raw, "mapping": env, "reference": ref}
        ),
        "neutral/SOURCE-PROVENANCE.json": json_bytes(limits),
    }


def packet(args):
    root, out = args.root, args.output
    pilot = checked(out / "operator/physical-pilot.json", PHYSICAL)
    (p,) = json.loads(pilot)["rows"]
    require(
        p["eligible"]
        and p["ordinal"] == ORDINAL
        and not any(p[k] for k in ("already_observed", "frozen_overlap", "historical_overlap")),
        "Physical pilot differs",
    )
    ledger = checked(root / "task110-census-242-20261211/handoff/exact-733.tsv", CENSUS)
    members = {
        int(n): (u, s, role)
        for n, u, s, role in (line.split("\t") for line in ledger.decode().splitlines())
    }
    excluded = set(
        map(
            int,
            checked(
                root / "pr410-task110-scheduling-262-20261211/exclusions-737.txt", EXCLUDED
            ).splitlines(),
        )
    )
    require(
        len(members) == 733
        and len(excluded) == 737
        and set(members) <= excluded
        and ORDINAL not in excluded,
        "Scheduling coverage differs",
    )
    release = args.kg / "data/merged/20260929"
    checked(release / "manifest.json", RELEASE)
    hdr, lines = select_lines(release / "merged-kg_edges.tsv", MEMBER, set(members) | {ORDINAL})
    require(
        checked_identity(ORDINAL, lines[ORDINAL]) == (p["occurrence_id"], p["row_sha256"]),
        "Pilot and release differ",
    )
    historical = []
    for n, (urn, sha, role) in members.items():
        require(checked_identity(n, lines[n]) == (urn, sha), "Changed physical census member")
        fields = as_fields(hdr, lines[n])
        if (fields["primary_knowledge_source"], fields["predicate"]) == (SOURCE, PREDICATE):
            require(role == "historical_only", "Matching group already authored or reported")
            historical.append(n)
    base = json.loads(checked(root / "source-predicate-coverage-720-20261211/full.json", GROUPS))
    (group,) = [g for g in base["groups"] if (g["source"], g["predicate"]) == (SOURCE, PREDICATE)]
    require(
        len(historical) == group["historical"] == 24 and group["eligible"] == 26080,
        "Denominator or historical population differs",
    )
    queue = checked(root / "m1-recent-queued-ordinals-20261211/queued-targets.tsv", QUEUE)
    require(
        all(line.split(b"\t", 1)[0] != str(ORDINAL).encode() for line in queue.splitlines()),
        "Prior queued original",
    )
    manifest = checked(out / "operator/CHECKED-INTAKES.sha256", INTAKES)
    for line in manifest.decode().splitlines():
        expected, name = line.split("  ", 1)
        require(
            not re.search(rb"(?<!\d)13906828(?!\d)", checked(args.returns / name, expected)),
            "Earlier case reference in " + name,
        )
    coverage = dict(
        source=SOURCE,
        predicate=PREDICATE,
        eligible=group["eligible"],
        checked_physical_census=len(members),
        authored=0,
        historical_only=historical,
        reported_only=0,
        census_sha256=CENSUS,
        denominator_sha256=GROUPS,
        exclusions_sha256=EXCLUDED,
        dated_queue_table_sha256=QUEUE,
        checked_local_intakes=len(manifest.splitlines()),
        intake_manifest_sha256=INTAKES,
        scope="Archived M1 administrative copies; refresh at dispatch.",
    )
    files = source_chain(args, as_fields(hdr, lines[ORDINAL]))
    files.update(
        {
            "neutral/RELEASE.tsv": hdr + lines[ORDINAL],
            "neutral/IDENTITY.json": json_bytes(
                {k: p[k] for k in ("ordinal", "occurrence_id", "row_sha256")}
            ),
            "neutral/PAPER-LOCATOR.md": b"Kulichevskaya et al. (2008), DOI 10.1099/ijs.0.65593-0, PMID 18450711. The abstract is on printed page 1186. The sampling account is in the left column of printed page 1187. The release and producer publications cells are empty. The paper locator comes from the separate Madin reference table.\n",
            "operator/physical-pilot.json": pilot,
            "operator/CHECKED-INTAKES.sha256": manifest,
            "operator/COVERAGE.json": json_bytes(coverage),
            "operator/READBACK.md": checked(out / "operator/READBACK.md", PRIVATE_READBACK),
        }
    )
    for directory in ("neutral", "operator"):
        files[directory.upper() + ".sha256"] = file_manifest(
            {name: data for name, data in files.items() if name.startswith(directory + "/")}
        )
    files["HANDOFF.sha256"] = file_manifest(files)
    for name, data in files.items():
        dest = out / name
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        publish(dest, data, allow_identical=True)


def file_manifest(files):
    return "".join(f"{digest(data)}  {name}\n" for name, data in sorted(files.items())).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "kg", "returns", "admission", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    packet(parser.parse_args())
