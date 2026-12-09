"""Trace the bounded #1224 assembly retention to original release ordinal 8143194.

2026-12-09, EdgeMech #224. Input is the frozen KG, scope/history, dated decision
and original taxonomic data. Output is one private history-only receipt. Only
taxon, assembly, source-row identities and the scope of the judgment are retained.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import zlib
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from trace_bacdive_corrected_enzyme_substrates_20261209 import (
    ARCHIVE,
    MANIFEST,
    Pinned,
    digest,
    one,
    require,
    save,
)

LPSN = "lpsn:12054"
ASM = "ncbi.assembly:GCF_027571405.1"
TAX = "GTDB:s__Methylocystis_parva"
PAIR = (LPSN, "biolink:close_match", ASM)
GTDB = (ASM, "biolink:subclass_of", TAX)
RAW = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
SOURCE = f"sha256:{RAW}#record=10902"
GTDB_RAW = "1650d3164666e5839c20ee15d82511909a5bbd5269035a7b564b9048dd777893"
DECISION = "5da3544e6ee7672cc7d2c7bc3ef016db48a07384e18e08d8f57bd5fb22f03fd4"
CORRECTION_BASELINES = {
    "dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5",
    "9a9b61b007188adae69090f21358173e530eb5ee86beda7ea9e9956c0873737b",
}
CORRECTION_CONTENT = "162b565a61e00823d01f034bd605af1df1193f6c1d5f32677596f0a80d92db4a"


def read_corrections(path):
    """Authenticate a published #422 generation, then compare its historical fields."""
    data = path.read_bytes()
    sha = digest(data)
    require(sha in CORRECTION_BASELINES, "unknown #422 baseline")
    historical = json.loads(data)
    del historical["format"]
    for row in historical["rows"]:
        del row["case_sha256"]
    canonical = json.dumps(historical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    require(
        digest((canonical + "\n").encode()) == CORRECTION_CONTENT, "historical baseline content"
    )
    return sha, historical


def read_decision(path):
    data = path.read_bytes()
    if digest(data) == DECISION:
        return json.loads(data)
    comment = json.loads(data)
    body = comment["body"]
    projection = {
        "cited_scope_note": "crosswalk1224-scope-review.md" in body,
        "cited_upstream_commit": "872726c257b39d14ffb1827df09127b5c8ef72bb" in body,
        "created_at": comment["created_at"],
        "explicit_record_scope": "record 10902's\nexact GTDB assembly is corroborated as Methylocystis and must remain."
        in body,
        "html_url": comment["html_url"],
        "id": comment["id"],
        "updated_at": comment["updated_at"],
        "comment_body_utf8_sha256": digest(body.encode()),
    }
    require(
        digest((json.dumps(projection, indent=2) + "\n").encode()) == DECISION,
        "September historical decision",
    )
    return projection


def members(asset, keys):
    """Hash complete member while retaining only exact triple matches."""
    prefixes = {("\t".join(k) + "\t").encode(): k for k in keys}
    found = {k: [] for k in keys}
    with asset.path.open("rb") as stream:
        header = stream.readline()
        sha = hashlib.sha256(header)
        fields = header.decode().rstrip("\r\n").split("\t")
        for n, line in enumerate(stream, 1):
            sha.update(line)
            if line.startswith(tuple(prefixes)):
                row = dict(zip(fields, line.decode().rstrip("\r\n").split("\t"), strict=True))
                key = (row["subject"], row["predicate"], row["object"])
                found[key].append((n, digest(line), row))
        require(sha.hexdigest() == asset.sha, "member digest")
    return {k: one(v) for k, v in found.items()}


def main(kg, evidence, decision_file, output, corrections=None):
    pins = {}
    corrections = (
        corrections or evidence / "alpha-glucosidase-7526/history-alone/two-case-historical.json"
    )
    pins["two_september_corrections"], subs = read_corrections(corrections)

    def asset(role, path, sha):
        pins[role] = sha
        return Pinned(path, sha)

    def load(role, path, sha):
        return json.loads(asset(role, path, sha).read_bytes())

    arch = kg / "data/issue1224-quarantine-20260929.xjuS9H"
    run = arch / "production-rebuild/merge-attempt-9faxocfp"
    graph = kg / "data/merged/20260929"
    merge = load(
        "merge_run",
        run / "run-receipt.json",
        "1d67f1061b9edb4cfca88c78e97402e36776e9ab46ec22240e90bf9d0e6bffc5",
    )
    require(
        merge["candidate"]["archive"]["sha256"] == ARCHIVE
        and merge["candidate"]["manifest_identity"]["sha256"] == MANIFEST
        and merge["terminal_guards_passed"],
        "archive admission",
    )
    admission = load(
        "before_after_admission",
        run / "source-admission.json",
        merge["source_admission_envelope"]["sha256"],
    )
    require(
        admission["guards_unchanged"] and admission["expected_commit"] == merge["expected_head"],
        "admission commit",
    )
    manifest = load("release_manifest", graph / "manifest.json", MANIFEST)
    # Check actual archive against its published manifest plus the September run.
    asset("release_archive", graph / "merged-kg.tar.gz", ARCHIVE).verify()

    def admitted(relative):
        p = kg / relative
        before_names = admission["admission_before"]["identities"]
        name = one(k for k in before_names if k.endswith("/" + relative))
        before = before_names[name]
        after = admission["admission_after"]["identities"][name]
        require(before == after and p.stat().st_size == before["bytes"], relative)
        return asset(relative, p, before["sha256"])

    released = members(
        asset(
            "edge_member",
            graph / "merged-kg_edges.tsv",
            manifest["members"]["merged-kg_edges.tsv"]["sha256"],
        ),
        [PAIR, GTDB],
    )
    projected = members(admitted("data/transformed/microbedecoder/edges.tsv"), [PAIR])[PAIR]
    gtdb_producer = members(admitted("data/transformed/gtdb/edges.tsv"), [GTDB])[GTDB]
    before = load(
        "post_quarantine_comparison",
        arch / "source-replay/attempt-61wnnzqd/independent-comparison/result.json",
        "aafa84f411f4de3bddc20245a07f560687903daf13f2d51e1538c19cb93f9337",
    )
    named = one(
        r
        for r in before["record10902_preserved_outgoing_rows"]
        if (r["subject"], r["predicate"], r["object"]) == PAIR
    )
    require(
        named == projected[2]
        and projected[0] == 28261
        and released[PAIR][0] == 8143194
        and named["source_record"] == SOURCE,
        "exact historical source & original ordinal",
    )
    for key, p in [(PAIR, projected), (GTDB, gtdb_producer)]:
        require(
            all(released[key][2][field] == value for field, value in p[2].items())
            and all(v == "" for field, v in released[key][2].items() if field not in p[2]),
            "producer projection",
        )
    require(
        named["primary_knowledge_source"] == "infores:microbedecoder"
        and named["relation"] == "skos:closeMatch"
        and gtdb_producer[2]["primary_knowledge_source"] == "infores:gtdb",
        "producer roles",
    )

    raw_bytes = asset("original_microbedecoder_csv", kg / "data/raw/database.csv", RAW).read_bytes()
    csv.field_size_limit(20_000_000)
    raw_ordinal, raw = one(
        (
            n,
            {
                f: r[f]
                for f in ("LPSN_ID", "LPSN_Page_link", "GTDB_ID", "GTDB_Genus", "GTDB_Species")
            },
        )
        for n, r in enumerate(
            csv.DictReader(
                io.StringIO(raw_bytes.decode("ascii", errors="surrogateescape"), newline="")
            ),
            1,
        )
        if r["LPSN_ID"] == "12054"
    )
    require(
        raw_ordinal == 10902
        and raw["GTDB_ID"] == "RS_GCF_027571405.1"
        and raw["GTDB_Species"] == "monacha",
        "raw locator or literal source disagreement",
    )
    lpsn = load(
        "cached_lpsn_record",
        kg / "data/raw/lpsn/api_cache/12054.json",
        "5eb6eb7783c54bbb5735be6fac00fe7424a3a0c36ff9b1b99ad7a5a4a8ac7e25",
    )
    require(
        lpsn["id"] == 12054
        and lpsn["full_name"] == "Methylocystis parva"
        and "OBBP" in lpsn["type_strain_names"],
        "LPSN species/type strain",
    )
    compressed = asset(
        "gtdb_bac120_metadata", kg / "data/raw/gtdb/bac120_metadata.tsv.gz", GTDB_RAW
    ).read_bytes()
    wanted = (
        "accession",
        "ncbi_organism_name",
        "ncbi_strain_identifiers",
        "ncbi_taxid",
        "gtdb_taxonomy",
        "ncbi_type_material_designation",
    )
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        fields = stream.readline().decode().rstrip("\r\n").split("\t")
        indices = [fields.index(k) for k in wanted]
        n, line = one(
            (n, line)
            for n, line in enumerate(stream, 1)
            if line.startswith(b"RS_GCF_027571405.1\t")
        )
        values = line.decode().rstrip("\r\n").split("\t")
        gtdb = {k: values[i] for k, i in zip(wanted, indices, strict=True)}
    require(
        gtdb["gtdb_taxonomy"].endswith("s__Methylocystis parva")
        and gtdb["ncbi_organism_name"] == "Methylocystis parvus OBBP"
        and "OBBP" in gtdb["ncbi_strain_identifiers"]
        and gtdb["ncbi_taxid"] == "1134912"
        and gtdb["ncbi_type_material_designation"] == "assembly from type material",
        "assembly identity",
    )

    decision = read_decision(decision_file)
    pins["public_decision_projection"] = DECISION
    require(
        decision["explicit_record_scope"]
        and decision["cited_scope_note"]
        and decision["created_at"] == decision["updated_at"] == "2026-09-29T07:09:56Z",
        "dated named decision",
    )
    note = asset(
        "historical_scope_note",
        kg / "data/curation-goal-20260928.LFUKxk/crosswalk1224-scope-review.md",
        "9335d42f4db37e5a4e0085631883dc19452426fb3b61b415c0919e2e92545868",
    ).read_text()
    require(
        "Exact GTDB assembly declaration has `subclass_of GTDB:s__Methylocystis_parva`" in note
        and "Corroborated identity/lineage" in note,
        "secondary evidence role",
    )
    scope_dir = evidence / "selected-review-scope-v1"
    scope = load(
        "scope_manifest",
        scope_dir / "selected-scope-manifest.json",
        "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    )
    original = released[PAIR][0]
    part = one(p for p in scope["partitions"] if p["first"] <= original <= p["last"])
    bitmap = zlib.decompress(
        asset("scope_partition", scope_dir / part["file"], part["sha256"]).read_bytes()
    )
    offset = original - part["first"]
    require(
        digest(bitmap) == part["bitmap_sha256"] and bitmap[offset // 8] & (1 << (offset % 8)),
        "eligibility",
    )

    def oid(key):
        ordinal, sha, _ = released[key]
        return occurrence_id(
            manifest_sha256=MANIFEST,
            member="merged-kg_edges.tsv",
            member_sha256=pins["edge_member"],
            row_number=ordinal,
            row_sha256=sha,
        )

    previous = json.loads(
        gzip.decompress(
            asset(
                "four_history_inventories",
                evidence / "evidence-status-partition-224/full.json.gz",
                "36d2b549ff4aec09e9a86f3e0a9b27bc2bab4629c5eb53e31c0b00462171e027",
            ).read_bytes()
        )
    )
    older = [
        (r["ordinal"], r["occurrence_id"])
        for p in previous["partitions"]
        for r in p["historical_rows"]
    ]
    taxonomy = load(
        "october_named_archive",
        evidence / "taxonomy-cache-review/named-full.json",
        "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
    )
    ten = [
        (r["release_ordinal"], r["occurrence_id"])
        for r in taxonomy["rows"]
        if r["individual_producer_review"] is not None
    ]
    two = [(r["release_ordinal"], r["release_occurrence_id"]) for r in subs["rows"]]
    require(
        [len(older), len(ten), len(two)] == [600, 10, 2]
        and subs["cutoff"] == previous["cutoff"]
        and subs["manifest_sha256"] == MANIFEST
        and subs["edge_member_sha256"] == pins["edge_member"]
        and not any(n == original or rid == oid(PAIR) for n, rid in older + ten + two),
        "historical overlap",
    )
    save(
        output,
        {
            "format": "edgemech-historical-assembly-retention/v1",
            "cutoff": previous["cutoff"],
            "prior_eligible_minimum": subs["eligible_historical_minimum"],
            "increment": 1,
            "eligible_minimum": subs["eligible_historical_minimum"] + 1,
            "original": {
                "ordinal": original,
                "occurrence_id": oid(PAIR),
                "sha256": released[PAIR][1],
                "assertion": list(PAIR),
                "eligible": True,
                "producer_data_ordinal": projected[0],
                "producer_row_sha256": projected[1],
                "relation": named["relation"],
                "source": named["primary_knowledge_source"],
                "source_record": SOURCE,
            },
            "historical_decision": {
                "comment": decision,
                "disposition": "retain_the_named_assembly_link_for_record_10902",
                "source_review_locator": "crosswalk1224-scope-review.md lines 109–120",
                "archive_completion_utc": merge["completed_utc"],
                "build_commit": merge["expected_head"],
            },
            "identity": {
                "raw_microbedecoder": raw,
                "raw_data_record": raw_ordinal,
                "lpsn_name": lpsn["full_name"],
                "lpsn_type_strain": "OBBP",
                "lpsn_url": "https://lpsn.dsmz.de/species/methylocystis-parva",
                "ncbi_url": "https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_027571405.1/",
                "gtdb_metadata_row": n,
                "gtdb_metadata": gtdb,
                "gtdb_metadata_row_sha256": digest(line),
            },
            "gtdb_corroborating_occurrence": {
                "ordinal": released[GTDB][0],
                "occurrence_id": oid(GTDB),
                "sha256": released[GTDB][1],
                "assertion": list(GTDB),
                "producer_data_ordinal": gtdb_producer[0],
                "producer_row_sha256": gtdb_producer[1],
                "historical_increment": 0,
            },
            "limits": "The assembly is from a type strain of the LPSN species. The dated decision retained the MicrobeDecoder link. It did not assess the appropriateness of a species-to-assembly skos:closeMatch or issue a distinct disposition on the GTDB subclass assertion used for corroboration. The raw MicrobeDecoder GTDB species text differs. No scientific, calibration or production review is added.",
            "dedup": {
                "four_source_ids_checked": 600,
                "october_named_checked": 10,
                "substrate_corrections_checked": 2,
                "overlap": 0,
            },
            "calibration_credit": 0,
            "scientific_credit": 0,
            "production_credit": 0,
            "formal_queues_assigned": False,
            "source_sha256": pins,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "evidence", "decision-file", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument(
        "--corrections", type=Path, help="Authenticated #422 baseline (defaults to history-only)."
    )
    args = p.parse_args()
    main(args.kg, args.evidence, args.decision_file, args.output, args.corrections)
