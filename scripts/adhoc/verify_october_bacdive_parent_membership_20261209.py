"""2026-12-09 #224. Independently replay October parents against producer/release TSV bytes.

Inputs are original KG-Microbe members and October sources, December frozen scopes,
authenticated citation projections, and the original writer result. Save only an
aggregate private verification. No verdict transfer or biological text output.
"""

import argparse
import gzip
import hashlib
import json
import re
import zlib
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once

WRITER = {
    "canary": "7156e5d1880475c0415d7259dbf0877ce48308dde3888bc775547e9cea3975be",
    "full": "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
}
DISPOSITION_REPORT = "d3b8b980c8b85a92b4edb619de4294ca1934493d5fb51189f8302adbd757c3bb"
INDEPENDENT_REPORT = "0d8359f72551a7d1c4bc2b788312ef332b578c033ec412e11818fbd98f659392"


def check(x, label):
    if not x:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def data(path, pin):
    contents = path.read_bytes()
    check(digest(contents) == pin, f"unrecognized {path.name}")
    return contents


def hashes(obj):
    return digest(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def decisions_from_source(october):
    """Recover the exact subject, predicate and taxon for the individually narrated cases."""
    lines = (
        data(october / "BACDIVE212-NATIVE-DISPOSITION-REVIEW-20261001.txt", DISPOSITION_REPORT)
        .decode()
        .splitlines()
    )
    result = {}
    groups = [
        (48, 51, 1, 2, "Preserve unresolved status", "unresolved_bacterial_parent"),
        (52, 55, 1, 356, "inferred order-level parent", "supported_inferred_order"),
        (56, 58, 2, 203683, "retain class-level inferred status", "supported_inferred_class"),
        (59, 62, 3, 201174, "curated-name/rank inference", "supported_inferred_phylum"),
    ]
    for start, end, count, taxid, wording, decision in groups:
        paragraph = " ".join(line.strip() for line in lines[start - 1 : end])
        match = re.match(r"(\d+)\s+BacDive(\d+(?:/\d+)*)[:,]", paragraph)
        check(match and int(match[1]) == count and wording in paragraph, "count and source passage")
        ids = match[2].split("/")
        check(len(set(ids)) == len(ids) == count, "all explicitly named records")
        if taxid != 2:
            check(str(taxid) in paragraph, "named target in original rank passage")
        for bid in ids:
            key = (f"kgmicrobe.strain:bacdive_{bid}", "biolink:subclass_of", f"NCBITaxon:{taxid}")
            check(key not in result, "duplicate narrative subject and target")
            result[key] = dict(
                disposition=decision, lines=[start, end], source_sha256=DISPOSITION_REPORT
            )
    independent = (
        data(october / "MOORELLA-FALLBACK-INDEPENDENT-REVIEW-20261001.txt", INDEPENDENT_REPORT)
        .decode()
        .splitlines()
    )
    opening = " ".join(line.strip() for line in independent[3:15])
    check(
        "NCBITaxon:216400 parent for BacDive175523 is wrong" in opening
        and "Its two derived deposit-parent claims inherit the same wrong selection." in opening,
        "named rejection scope",
    )
    rejected_edges = re.findall(
        r"(kgmicrobe\.strain:[\w-]+)\s+->\s+(NCBITaxon:\d+),?\s+(?:edge )?line\s*(\d+)",
        "\n".join(independent[61:68]),
    )
    check(
        len(rejected_edges) == 3 and len({s for s, _, _ in rejected_edges}) == 3,
        "three named original source rows",
    )
    source_ordinals = {}
    for subject, obj, physical in rejected_edges:
        check(obj == "NCBITaxon:216400", "rejected parent")
        source_ordinals[(subject, "biolink:subclass_of", obj)] = int(physical) - 1
        result[(subject, "biolink:subclass_of", obj)] = dict(
            disposition="rejected_cross_kingdom_parent",
            lines=[4, 15],
            source_sha256=INDEPENDENT_REPORT,
        )
    check(len(result) == 10, "ten narrated release-assertion candidates")
    return result, source_ordinals


def tsv_index(path, targets, expected, is_release):
    result = defaultdict(list)
    hash_ = hashlib.sha256()
    subjects = {a[0] for a in targets}
    with path.open("rb", buffering=1024 * 1024) as stream:
        header_bytes = stream.readline()
        hash_.update(header_bytes)
        header = header_bytes.rstrip(b"\r\n").decode().split("\t")
        check(
            len(header) == (30 if is_release else 13)
            and len(set(header)) == len(header)
            and header[:3] == ["subject", "predicate", "object"],
            "TSV header",
        )
        for ordinal, line in enumerate(stream, 1):
            hash_.update(line)
            if line.partition(b"\t")[0] not in subjects:
                continue
            cells = line.rstrip(b"\r\n").split(b"\t")
            key = tuple(cells[:3])
            if key in targets:
                check(len(cells) == len(header), "row width")
                result[key].append(
                    (ordinal, digest(line), dict(zip(header, (c.decode() for c in cells))))
                )
    check(hash_.hexdigest() == expected, f"full member mismatch {path.name}")
    return header, result


def verify(kg, proofs, phase, writer_path=None):
    if writer_path is None:
        writer_path = proofs / "taxonomy-cache-review" / f"named-{phase}.json"
    writer_bytes = data(writer_path, WRITER[phase])
    writer = json.loads(writer_bytes)
    october = kg / "data/resolve93-20260930.2qMze1"
    narrated, named_producer_ordinals = decisions_from_source(october)
    fallback = data(
        october / "bacdive-taxonomy-fix-plans-20261001/fallback-record-witnesses.jsonl.gz",
        "fa0a8c117bb576ab40e47f61c00595c8dcd0debb3ce3daa7c614459405b8b188",
    )
    native = json.loads(
        data(
            october / "bacdive212-native-review-20261001-round02/records.json",
            "1761c94f7ad97031e067237150a7bf2f175d9ff77f2b6222ef8dea82224670ce",
        )
    )
    rejected = json.loads(
        data(
            october
            / "bacdive212-native-review-20261001-round02/moorella-runtime-path-evidence.json",
            "96e91a78b73a30476838b6dd8c79c533a857895ad0d6bd50d0287359af61b31b",
        )
    )
    dispositions = {int(item["original"]["bacdive_id"]): item["disposition"] for item in native}
    check(len(dispositions) == len(native) == 212, "native record inventory")
    criteria = {}

    def key(row):
        return tuple(row[c].encode() for c in ("subject", "predicate", "object"))

    for line in gzip.decompress(fallback).splitlines():
        source = json.loads(line)
        bid = int(source["bacdive_id"])
        if phase == "canary" and bid != 175523:
            continue
        row = source["source_row"]
        k = key(row)
        check(k not in criteria, "duplicate original-record key")
        criteria[k] = dict(
            row=row,
            producer=source["source_line"] - 1,
            bid=bid,
            index=source["native_array_index"],
            deposit=False,
            reject=False,
        )
    for reference in rejected["saved_wrong_target_edges"]:
        row = reference["full_row"]
        k = key(row)
        if k in criteria:
            check(criteria[k]["bid"] == 175523 and criteria[k]["row"] == row, "named rejection")
            criteria[k]["reject"] = True
        elif phase == "full":
            criteria[k] = dict(
                row=row,
                producer=reference["physical_line"] - 1,
                bid=175523,
                index=98575,
                deposit=True,
                reject=True,
            )
    check(len(criteria) == (1 if phase == "canary" else 815), "original cohort")
    release_manifest = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
    release_dir = kg / "data/merged/20260929"
    member = "merged-kg_edges.tsv"
    meta = json.loads(data(release_dir / "manifest.json", release_manifest))
    release_sha = meta["members"][member]["sha256"]
    producer_dir = kg / "data/transformed/bacdive"
    final = json.loads(
        data(
            producer_dir / "source_finalization.json",
            "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725",
        )
    )
    producer_sha = final["members"]["edges.tsv"]["sha256"]
    phead, producer = tsv_index(producer_dir / "edges.tsv", criteria, producer_sha, False)
    rhead, release = tsv_index(release_dir / member, criteria, release_sha, True)
    check(set(phead) <= set(rhead), "projection columns")
    scope_dir = proofs / "selected-review-scope-v1"
    scope_pin = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
    scope = json.loads(data(scope_dir / "selected-scope-manifest.json", scope_pin))
    check(
        (scope["release_manifest_sha256"], scope["edge_member_sha256"])
        == (release_manifest, release_sha),
        "scope source",
    )
    prior_doc = json.loads(
        data(
            proofs / "historical-source-time-224/full.json",
            "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9",
        )
    )
    prior = {r["ordinal"]: r for r in prior_doc["rows"]}
    check(
        len(prior) == 600
        and prior_doc["source_manifest_sha256"] == release_manifest
        and prior_doc["member_sha256"] == release_sha,
        "four historical sources",
    )
    taxonomy = proofs / "taxonomy-source-cohort/full"
    summary = json.loads(
        data(
            taxonomy / "summary.json",
            "c8472a5a60acb552d0ad100bf18905d025a4c3127cc0f104ab009f2357ba0ac8",
        )
    )
    verified = json.loads(
        data(
            taxonomy / "verified-post391.json",
            "7de3a75ab87ee73eaec84d156aad9f1a065ff8862bd506ed5e11b0a7c87c0b47",
        )
    )
    check(
        verified["verified"] is True
        and (
            summary["release_manifest_sha256"],
            summary["producer_edge_sha256"],
            summary["selected_scope_sha256"],
        )
        == (release_manifest, producer_sha, scope_pin),
        "taxonomic projections",
    )
    needed = {x["index"] for x in criteria.values()}
    projections = {}
    archive = data(taxonomy / "raw-taxonomy.jsonl.gz", summary["raw_projection_stream_sha256"])
    with gzip.open(BytesIO(archive), "rb") as f:
        for line in f:
            row = json.loads(line)
            ix = row["record_index"]
            if ix in needed:
                check(ix not in projections, "ambiguous raw projection")
                projections[ix] = row
    observed = {r["release_ordinal"]: r for r in writer["rows"]}
    check(len(observed) == len(writer["rows"]) == len(criteria), "writer multiplicity")
    check(
        writer["phase"] == phase
        and writer["formal_queues_assigned"] is False
        and writer["scientific_credit"] == writer["production_credit"] == 0,
        "writer scope",
    )
    masks, tally, citations = {}, Counter(), Counter()
    independent = []
    named_rows = []
    automated = Counter()
    for k, item in criteria.items():
        candidates = [r for r in producer[k] if r[2] == item["row"]]
        check(len(candidates) == 1 and candidates[0][0] == item["producer"], "exact producer row")
        rp = [r for r in release[k] if all(r[2][c] == item["row"][c] for c in phead)]
        check(len(rp) == 1, "exact release match multiplicity")
        ordinal, row_sha, _ = rp[0]
        identity = occurrence_id(
            manifest_sha256=release_manifest,
            member=member,
            member_sha256=release_sha,
            row_number=ordinal,
            row_sha256=row_sha,
        )
        low, offset = divmod(ordinal - 1, 20000)
        part = scope["partitions"][low]
        if low not in masks:
            bits = zlib.decompress(data(scope_dir / part["file"], part["sha256"]))
            check(digest(bits) == part["bitmap_sha256"], "bitmap raw")
            masks[low] = bits
        check(
            part["first"] + offset == ordinal
            and ordinal <= part["last"]
            and (masks[low][offset // 8] >> (offset % 8)) & 1,
            "selected eligibility",
        )
        w = observed[ordinal]
        check(
            (
                w["release_row_sha256"],
                w["occurrence_id"],
                w["producer"]["ordinal"],
                w["producer"]["sha256"],
                w["source"],
                w["bacdive_id"],
                w["deposit"],
                w["independent_rejection"],
                w["raw_index"],
            )
            == (
                row_sha,
                identity,
                candidates[0][0],
                candidates[0][1],
                item["row"],
                item["bid"],
                item["deposit"],
                item["reject"],
                item["index"],
            ),
            "writer physical identity",
        )
        if phase == "canary":
            check(ordinal == 6505244 and item["bid"] == 175523, "original control")
        check(
            w["automated_disposition"]
            == (None if item["deposit"] else dispositions.get(item["bid"])),
            "original automated outcome",
        )
        if w["automated_disposition"] is not None:
            automated[w["automated_disposition"]] += 1
        named_key = tuple(cell.decode() for cell in k)
        decision = narrated.get(named_key)
        if named_key in named_producer_ordinals:
            check(
                candidates[0][0] == named_producer_ordinals[named_key],
                "original physical row in independent memo",
            )
        check(
            w["individual_producer_review"] == decision,
            "case-specific disposition and source lines",
        )
        if decision is not None:
            named_rows.append(
                dict(
                    release_ordinal=ordinal,
                    occurrence_id=identity,
                    disposition=decision["disposition"],
                    source_lines=decision["lines"],
                )
            )
        history = prior.get(ordinal)
        if history:
            check(
                history["occurrence_id"] == identity and history["row_sha256"] == row_sha,
                "prior ID",
            )
        check((w["existing_historical_witness"] is None) == (history is None), "prior overlap")
        raw = projections[item["index"]]
        check(
            int(raw["bacdive_id"]) == item["bid"]
            and w["raw_classifications"] == raw["classification"]
            and w["raw_citation_inventory"] == raw["record_doi_inventory"],
            "typed original citation and raw owners",
        )
        citations.update([entry["role"] for entry in raw["record_doi_inventory"]])
        independent.append(
            [
                ordinal,
                identity,
                row_sha,
                candidates[0][0],
                candidates[0][1],
                item["index"],
                hashes(raw["classification"]),
                hashes(raw["record_doi_inventory"]),
            ]
        )
        tally["eligible_occurrences"] += 1
        tally["deposits"] += int(item["deposit"])
        tally["four_source_overlap"] += int(history is not None)
        tally["named_rejections"] += int(item["reject"])
    check(len({r[0] for r in independent}) == len(independent), "occurrence deduplication")
    check(len(named_rows) == (1 if phase == "canary" else len(narrated)), "named assertion roster")
    check(
        writer["counts"]
        == dict(
            release_occurrences=tally["eligible_occurrences"],
            explicit_moorella_rejections=tally["named_rejections"],
            named_individual_producer_reviews=len(named_rows),
            source_classifications=dict(automated),
            in_four_baseline_inventories=tally["four_source_overlap"],
        ),
        "writer summary",
    )
    return dict(
        phase=phase,
        release_manifest_sha256=release_manifest,
        release_member_sha256=release_sha,
        producer_member_sha256=producer_sha,
        scope_sha256=scope_pin,
        writer_sha256=digest(writer_bytes),
        verified=True,
        counts=dict(tally),
        literal_doi_roles_per_occurrence=dict(citations),
        named_individual_assertions=sorted(named_rows, key=lambda row: row["release_ordinal"]),
        fingerprint_of_sorted_ordinal_identity_producer_and_citation_bindings=hashes(
            sorted(independent)
        ),
        original_control=independent[0][:5] if phase == "canary" else None,
        historical_policy_admissions_issued=0,
        scientific_credit=0,
        production_credit=0,
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase", choices=["canary", "full"], required=True)
    p.add_argument(
        "--writer",
        type=Path,
        help="Writer receipt (default: PROOFS/taxonomy-cache-review/named-PHASE.json)",
    )
    for name in ["kg", "proofs", "output"]:
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args(argv)
    result = verify(a.kg, a.proofs, a.phase, a.writer)
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8")
    save_once(a.output, raw)
    check(a.output.read_bytes() == raw, "persisted verification")
    print(digest(raw))


if __name__ == "__main__":
    main()
