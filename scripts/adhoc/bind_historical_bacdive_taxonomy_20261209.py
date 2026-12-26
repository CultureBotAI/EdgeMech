"""Map the October BacDive taxonomy archive to September release rows for #224 (2026-12-09).

Inputs are pinned #390 and #410 receipts and the producer's original 813 witnesses,
212 automated dispositions and three rejected parent assertions. Output is private JSON.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from io import BytesIO
from pathlib import Path

from prepare_bacdive_citation_20261208 import save_once

WITNESSES = "fa0a8c117bb576ab40e47f61c00595c8dcd0debb3ce3daa7c614459405b8b188"
DISPOSITIONS = "1761c94f7ad97031e067237150a7bf2f175d9ff77f2b6222ef8dea82224670ce"
PARENTS = "96e91a78b73a30476838b6dd8c79c533a857895ad0d6bd50d0287359af61b31b"
MEMO = "0d8359f72551a7d1c4bc2b788312ef332b578c033ec412e11818fbd98f659392"
REPORT = "d3b8b980c8b85a92b4edb619de4294ca1934493d5fb51189f8302adbd757c3bb"
OCCURRENCES = "bf271c1078ba65b67e89bc35e0246d98f65c210b60467b0e00bbc69e12848292"
RAW_TAXONOMY = "48fcdbbd3b60aeec1a63a6589772ccaddbbd709c79c72d8426b9db695a461a56"
PARTITION = "36d2b549ff4aec09e9a86f3e0a9b27bc2bab4629c5eb53e31c0b00462171e027"
HEADER = (
    "subject predicate object relation primary_knowledge_source knowledge_level agent_type "
    "go_reference_context original_object original_subject publications unit value"
).split()
CANARY = "kgmicrobe.strain:bacdive_175523"
# These identifiers are individually discussed in the dated October narrative.
# Other rows receiving an automated classification are left outside this set.
NAMED_TARGETS = {
    135102: ("NCBITaxon:2", "unresolved_bacterial_parent", [48, 51]),
    158112: ("NCBITaxon:356", "supported_inferred_order", [52, 55]),
    174638: ("NCBITaxon:203683", "supported_inferred_class", [56, 58]),
    174639: ("NCBITaxon:203683", "supported_inferred_class", [56, 58]),
    161530: ("NCBITaxon:201174", "supported_inferred_phylum", [59, 62]),
    162179: ("NCBITaxon:201174", "supported_inferred_phylum", [59, 62]),
    163484: ("NCBITaxon:201174", "supported_inferred_phylum", [59, 62]),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def pinned(path, digest):
    data = path.read_bytes()
    check(sha(data) == digest, f"Input differs: {path}")
    return data


def lines(data):
    with gzip.GzipFile(fileobj=BytesIO(data)) as source:
        for line in source:
            yield json.loads(line)


def collect(root, single):
    native = root / "bacdive212-native-review-20261001-round02"
    witnesses = list(
        lines(
            pinned(
                root / "bacdive-taxonomy-fix-plans-20261001" / "fallback-record-witnesses.jsonl.gz",
                WITNESSES,
            )
        )
    )
    decisions = json.loads(pinned(native / "records.json", DISPOSITIONS))
    wrong = json.loads(pinned(native / "moorella-runtime-path-evidence.json", PARENTS))
    pinned(root / "MOORELLA-FALLBACK-INDEPENDENT-REVIEW-20261001.txt", MEMO)
    pinned(root / "BACDIVE212-NATIVE-DISPOSITION-REVIEW-20261001.txt", REPORT)
    rows = {}
    for rec in witnesses:
        line = rec["source_line"]
        check(line not in rows, "Duplicate fallback witness")
        rows[line] = dict(
            source=rec["source_row"],
            raw_index=rec["native_array_index"],
            bacdive_id=int(rec["bacdive_id"]),
            automated_disposition=None,
            independent_rejection=False,
            deposit=False,
        )
    for decision in decisions:
        old = decision["original"]
        row = rows[old["source_line"]]
        check(
            row["source"] == old["source_row"]
            and row["raw_index"] == old["native_array_index"]
            and row["bacdive_id"] == int(old["bacdive_id"])
            and row["automated_disposition"] is None,
            "Disposition differs from the original source witness",
        )
        row["automated_disposition"] = decision["disposition"]
    for entry in wrong["saved_wrong_target_edges"]:
        line, source = entry["physical_line"], entry["full_row"]
        if line not in rows:
            rows[line] = dict(
                source=source,
                raw_index=98575,
                bacdive_id=175523,
                automated_disposition=None,
                independent_rejection=False,
                deposit=True,
            )
        row = rows[line]
        check(
            source == row["source"]
            and row["bacdive_id"] == 175523
            and not row["independent_rejection"],
            "Independent rejection cannot be bound",
        )
        row["independent_rejection"] = True
    for row in rows.values():
        evidence = None
        if row["independent_rejection"]:
            check(
                row["source"]["object"] == "NCBITaxon:216400", "Wrong historical rejection target"
            )
            evidence = dict(
                disposition="rejected_cross_kingdom_parent", source_sha256=MEMO, lines=[4, 15]
            )
        elif row["bacdive_id"] in NAMED_TARGETS:
            target, disposition, span = NAMED_TARGETS[row["bacdive_id"]]
            check(row["source"]["object"] == target, "Narrative target differs")
            evidence = dict(disposition=disposition, source_sha256=REPORT, lines=span)
        row["individual_producer_review"] = evidence
    check(
        len(witnesses) == 813
        and len(decisions) == 212
        and len(rows) == 815
        and len(wrong["saved_wrong_target_edges"]) == 3,
        "Historical extent differs",
    )
    return {k: v for k, v in rows.items() if not single or v["source"]["subject"] == CANARY}


def bind(rows, cohort, index_path):
    index = json.loads(gzip.decompress(pinned(index_path, PARTITION)))
    historical = {w["ordinal"]: w for part in index["partitions"] for w in part["historical_rows"]}
    wanted = {r["raw_index"] for r in rows.values()}
    owners = {
        r["record_index"]: r
        for r in lines(pinned(cohort / "raw-taxonomy.jsonl.gz", RAW_TAXONOMY))
        if r["record_index"] in wanted
    }
    check(owners.keys() == wanted, "Missing original BacDive record")
    result = {}
    for edge in lines(pinned(cohort / "occurrences.jsonl.gz", OCCURRENCES)):
        relevant = [p for p in edge["producer"] if p["ordinal"] + 1 in rows]
        if not relevant:
            continue
        check(len(edge["producer"]) == 1, "Ambiguous producer projection")
        producer = relevant[0]
        line = producer["ordinal"] + 1
        row = rows[line]
        old = row["source"]
        check(line not in result and set(old) == set(HEADER), "Duplicate or malformed producer row")
        body = "\t".join(old[name] for name in HEADER).encode()
        check(
            sha(body) == edge["producer_projection_sha256"]
            and producer["sha256"] in {sha(body + b"\n"), sha(body + b"\r\n")},
            "Original full row differs",
        )
        check(
            old["object"] == "NCBITaxon:" + edge["target"]
            and old["relation"] == edge["relation"]
            and old["predicate"] == edge["predicate"]
            and old["primary_knowledge_source"] == edge["source"],
            "Original assertion or source differs",
        )
        raw = owners[row["raw_index"]]
        check(raw["bacdive_id"] == row["bacdive_id"], "BacDive identity differs")
        if not row["deposit"]:
            check(
                raw["bacdive_id"] == edge["bacdive_id"]
                and edge["raw_record_indices"] == [row["raw_index"]]
                and old["subject"] == f"kgmicrobe.strain:bacdive_{row['bacdive_id']}",
                "Direct subject differs",
            )
        witness = historical.get(edge["ordinal"])
        if witness:
            check(
                witness["occurrence_id"] == edge["occurrence_id"], "Historical occurrence differs"
            )
        result[line] = dict(
            **row,
            producer=producer,
            release_ordinal=edge["ordinal"],
            occurrence_id=edge["occurrence_id"],
            release_row_sha256=edge["release_row_sha256"],
            existing_historical_witness=witness,
            raw_citation_inventory=raw["record_doi_inventory"],
            raw_classifications=raw["classification"],
        )
    check(
        result.keys() == rows.keys(),
        f"Missing producer lines: {sorted(rows.keys() - result.keys())[:10]}",
    )
    return sorted(result.values(), key=lambda row: row["release_ordinal"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", type=Path, required=True)
    parser.add_argument("--taxon-cohort", type=Path, required=True)
    parser.add_argument("--baseline-index", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = bind(
        collect(args.historical, args.phase == "canary"), args.taxon_cohort, args.baseline_index
    )
    check(len(rows) == (1 if args.phase == "canary" else 815), "Output extent differs")
    counts = dict(
        release_occurrences=len(rows),
        source_classifications=dict(
            Counter(r["automated_disposition"] for r in rows if r["automated_disposition"])
        ),
        explicit_moorella_rejections=sum(r["independent_rejection"] for r in rows),
        named_individual_producer_reviews=sum(
            r["individual_producer_review"] is not None for r in rows
        ),
        in_four_baseline_inventories=sum(
            r["existing_historical_witness"] is not None for r in rows
        ),
    )
    report = dict(
        phase=args.phase,
        counts=counts,
        rows=rows,
        scientific_credit=0,
        production_credit=0,
        formal_queues_assigned=False,
        notes="Citations are source locators. Classifications include rule output.",
    )
    payload = (
        json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()
    save_once(args.out, payload)
    print(json.dumps(dict(counts=counts, sha256=sha(payload)), sort_keys=True))


if __name__ == "__main__":
    main()
