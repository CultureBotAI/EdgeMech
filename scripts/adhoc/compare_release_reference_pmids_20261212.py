"""Compare September BacDive originals' numbered-reference PMIDs with retained MED metadata.

EdgeMech #321, 2026-12-12. Inputs: pinned release/owner rosters, typed citation
positions, historical paired DOI/PMID summaries and exact-780. Run pilot (6867146)
then full in the same private output directory. Output units are original, item and DOI.
"""

import argparse
import csv
import gzip
import heapq
import io
import json
import re
import sqlite3
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

CONTROL = 6867146
CONTROL_DOI = "10.1099/00207713-37-4-465"
POSITION_PATH = "bacdive-doi-item-pmid-positions-20261212/full/positions.tsv.gz"
PINS = {
    POSITION_PATH: "e70818ab45b57991e76770ee31d1685f03a4fbcf761778193dc48193ffa7a4d9",
    "release-field-citation-evidence-20261212/full.sqlite": "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030",
    "release-publication-reference-owners-20261212/full.jsonl.gz": "d7143feb45f649e7b2043a668d06653622c920907754caab2f4a5cec71c1ebea",
    "released-doi-retained-diagnostic-361-20261211/full.json": "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0",
    "release-field-citation-evidence-20261212/diagnostic-5990711.json": "7722d2c1e04de11999ebbe85bbbce58dedf8f597a6fefbf1139ee2a0f7f4a31e",
    "all-release-doi-reference-owners-3304-20261212/all-3304.tsv": "a9dc175d3062f0f4862917eba14ac0abfb216697988b997e76186f413e2a8f2e",
    "m5-same-item-pmid-acquisition-20261209/full-v3.json.gz": "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b",
    "bacdive-pubmed-identity-20261210/full.json.gz": "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da",
    "task189-census-289-20261212/handoff/exact-780.tsv": "643c12c07bf8b0d7ad34f1bfd883e956caa3ad76070798c55d41ccb28f18ba02",
}
AUTHORIZED = {"paired", "paired_with_invalid"}
UNPAIRED = {"missing_pmid", "invalid_pmid", "withheld_multiple_dois"}


def data(root, name):
    raw = (root / name).read_bytes()
    require(digest(raw) == PINS[name], f"Pinned input differs: {name}")
    return raw


def gz_text(blob):
    return io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(blob)), encoding="utf-8", newline="")


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def table(rows):
    target = io.StringIO()
    writer = csv.DictWriter(target, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return target.getvalue().encode()


def reference_key(pointer, ref, record):
    require(
        re.fullmatch(r"/(?:0|[1-9]\d*)/Reference(?:/(?:0|[1-9]\d*))?", pointer)
        and pointer.split("/")[1] == str(record)
        and str(ref).isdigit(),
        "Expected same-record numbered item and reference ID",
    )
    return pointer, str(ref)


def positions(blob, targets):
    items = {}
    seen_pmids = defaultdict(set)
    with gz_text(blob) as source:
        for row in csv.DictReader(source, delimiter="\t"):
            doi = row["doi"]
            if doi not in targets or row["role"] != "reference_doi":
                continue
            pointer, ref = reference_key(
                row["item_pointer"], row["reference_id"], row["record_index"]
            )
            require(
                row["doi_pointer"] == pointer + "/doi~1url"
                and str(json.loads(row["raw_reference_id_json"])) == ref,
                "Numbered DOI pointer or native identifier missing",
            )
            pmids = json.loads(row["valid_pmids_json"])
            fields = json.loads(row["pmid_fields_json"])
            state = row["pair_status"]
            require(
                isinstance(fields, dict)
                and isinstance(pmids, list)
                and all(isinstance(p, str) and re.fullmatch(r"[1-9]\d*", p) for p in pmids)
                and len(set(pmids)) == len(pmids)
                and state in AUTHORIZED | UNPAIRED,
                "Invalid native PMID projection",
            )
            if state in AUTHORIZED:
                require(bool(pmids), "Authorized pair lacks a PMID")
                seen_pmids[doi].update(pmids)
            if state == "missing_pmid":
                require(not fields and not pmids, "Missing PMID unexpectedly has field evidence")
            pos = {
                "doi_pointer": row["doi_pointer"],
                "raw_token": row["raw_doi_token"],
                "start_char": int(row["start_char"]),
                "end_char": int(row["end_char"]),
            }
            key = doi, pointer, ref
            item = {
                "bacdive_id": int(row["bacdive_id"]),
                "pmid_fields": fields,
                "valid_pmids": pmids,
                "pair_status": state,
                "raw_reference_id": json.loads(row["raw_reference_id_json"]),
            }
            if key in items:
                prior, tokens = items[key]
                require(
                    item == prior and pos not in tokens,
                    "Inconsistent or duplicate numbered DOI position",
                )
                tokens.append(pos)
            else:
                items[key] = item, [pos]
    return items, seen_pmids


def source_owners(root, pilot):
    def enumerated():
        with gz_text(
            data(root, "release-publication-reference-owners-20261212/full.jsonl.gz")
        ) as src:
            for line in src:
                row = json.loads(line)
                n = row["ordinal"]
                if not pilot or n == CONTROL:
                    refs = sorted({(hit["item"], hit["ref"]) for hit in row["matched"]})
                    yield n, row["doi"], row["row_sha256"], row["occurrence_id"], "enumerated", refs
                if pilot and n >= CONTROL:
                    break

    extra = []
    if not pilot:
        for row in json.loads(
            data(root, "released-doi-retained-diagnostic-361-20261211/full.json")
        )["rows"]:
            require(
                row["status"] == "matched_item_reference_doi"
                and row["numbered_doi_pointer"].endswith("/doi~1url"),
                "Retained diagnostic owner differs",
            )
            refs = [
                (
                    row["numbered_doi_pointer"].removesuffix("/doi~1url"),
                    str(row["numbered_reference_id"]),
                )
            ]
            extra.append(
                (row["ordinal"], row["doi"], row["row_sha256"], None, "diagnostic_361", refs)
            )
        require(len(extra) == 361, "Diagnostic population differs")
        row = json.loads(
            data(root, "release-field-citation-evidence-20261212/diagnostic-5990711.json")
        )
        diag, source = row["diagnostic"], row["frozen_source"]
        require(
            row["ordinal"] == 5990711
            and source["same_literal_in_both"] == diag["item_publication_doi"]
            and source["reference_doi_pointer"] == source["unique_reference_item"] + "/doi~1url",
            "Held-target diagnostic reference differs",
        )
        extra.append(
            (
                row["ordinal"],
                diag["item_publication_doi"],
                row["row_sha256"],
                row["occurrence_id"],
                "diagnostic_5990711_target_held",
                [(source["unique_reference_item"], diag["reference_id"])],
            )
        )
    yield from heapq.merge(enumerated(), sorted(extra))


def med_pairs(root):
    audit = json.loads(gzip.decompress(data(root, "bacdive-pubmed-identity-20261210/full.json.gz")))
    pairs = {}
    for row in audit["pairs"]:
        k = row["raw_doi"], row["raw_pmid"]
        status = row["status"]
        indexed = row.get("indexed_doi")
        require(
            k not in pairs
            and (
                (status == "DOI_MATCH" and indexed == k[0])
                or (status == "DOI_DIFFERS" and indexed and indexed != k[0])
                or (status == "PMID_NOT_RETURNED" and not indexed)
            ),
            "Inconsistent retained MED identity",
        )
        pairs[k] = (status, indexed)
    require(
        len(pairs) == 38313
        and audit["roster_sha256"]
        == PINS["m5-same-item-pmid-acquisition-20261209/full-v3.json.gz"],
        "MED pair roster differs",
    )
    return pairs


def classify(doi, record, refs, items, med):
    evidence = []
    outcomes = set()
    for pointer, ref in refs:
        key = reference_key(pointer, ref, record)
        require((doi, *key) in items, "Physical reference has no exact numbered DOI position")
        item, tokens = items[(doi, *key)]
        state = item["pair_status"]
        results = []
        if state in AUTHORIZED:
            for pmid in item["valid_pmids"]:
                status, indexed = med.get((doi, pmid), ("NO_RETAINED_MED_PAIR", None))
                results.append({"pmid": pmid, "status": status, "indexed_doi": indexed})
        evidence.append(
            {
                "pointer": pointer,
                "reference_id": ref,
                **item,
                "doi_positions": tokens,
                "med": results,
            }
        )
        outcomes.add((state, tuple(sorted((r["pmid"], r["status"]) for r in results))))
    require(evidence and len(set(refs)) == len(refs), "Missing or duplicate numbered item")
    if len(outcomes) > 1:
        return "mixed_reference_outcomes", "mixed_reference_outcomes", evidence
    state, pairs = outcomes.pop()
    statuses = {status for _, status in pairs}
    med_status = (
        (next(iter(statuses)) if len(statuses) == 1 else "multiple_med_outcomes")
        if pairs
        else state
    )
    return state, med_status, evidence


def process(args):
    root, out = args.root, args.out
    pilot = args.phase == "pilot"
    if not pilot:
        saved = (out / "pilot.tsv").read_bytes()
        require(
            digest(saved) == "8a47f8a149c4e922f9dde2f94277efabcef32d9a2b92600eb1cbb622cecbf622",
            "Saved physical pilot differs",
        )
    controls = {
        r["doi"]: r
        for r in csv.DictReader(
            io.StringIO(
                data(root, "all-release-doi-reference-owners-3304-20261212/all-3304.tsv").decode()
            ),
            delimiter="\t",
        )
    }
    targets = {CONTROL_DOI} if pilot else set(controls)
    legacy = json.loads(
        gzip.decompress(data(root, "m5-same-item-pmid-acquisition-20261209/full-v3.json.gz"))
    )
    earlier = {
        d: {
            p
            for p, roles in legacy["doi_keys"][d]["same_item_pmids"].items()
            if "reference_doi" in roles
        }
        for d in targets
    }
    del legacy
    items, seen_pmids = positions(data(root, POSITION_PATH), targets)
    require(
        all(earlier[d] == seen_pmids[d] for d in targets),
        "Numbered PMID keys differ from prior whole-archive roster",
    )
    med = med_pairs(root)
    census = {
        int(n): (urn, sha, role)
        for n, urn, sha, role in csv.reader(
            io.StringIO(data(root, "task189-census-289-20261212/handoff/exact-780.tsv").decode()),
            delimiter="\t",
        )
    }
    require(len(census) == 780, "Exact-780 roster differs")
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(data(root, "release-field-citation-evidence-20261212/full.sqlite"))
        selection = " WHERE ordinal=?" if pilot else ""
        physical = db.execute(
            "SELECT ordinal,occurrence_id,row_sha256,doi,record_pointer,map_status FROM originals"
            + selection
            + " ORDER BY ordinal",
            (CONTROL,) if pilot else (),
        )
        valid, proof = write_comparison(
            physical, source_owners(root, pilot), items, med, census, controls, earlier, pilot
        )
    finally:
        db.close()
    if pilot:
        save_once(out / "pilot.tsv", proof)
    else:
        require(proof == saved, "Full output differs from saved pilot")
        for name, content in valid.items():
            save_once(out / name, content)


def write_comparison(physical, owners, items, med, census, controls, earlier, pilot):
    counts = defaultdict(Counter)
    groups = Counter()
    census_rows = []
    prior_n = 0
    pilot_bytes = None
    sink = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=sink, mode="wb", mtime=0) as packed,
        io.TextIOWrapper(packed, encoding="utf-8", newline="") as stream,
    ):
        writer = None
        for record, owner in zip_longest(physical, owners):
            require(
                record is not None and owner is not None,
                "Unequal physical and citation populations",
            )
            n, urn, sha, doi, record_ptr, map_status = record
            num, owner_doi, owner_sha, owner_urn, cohort, refs = owner
            require(
                (n, doi, sha) == (num, owner_doi, owner_sha)
                and (owner_urn is None or owner_urn == urn)
                and n > prior_n,
                "Physical original and owner identities differ",
            )
            require(
                (
                    cohort == "diagnostic_361"
                    and map_status == "outside_physically_mapped_population"
                )
                or (
                    cohort == "diagnostic_5990711_target_held"
                    and map_status == "unresolved_source_position"
                )
                or (cohort == "enumerated" and map_status.startswith("matched_")),
                "Owner cohort differs",
            )
            prior_n = n
            state, med_status, evidence = classify(
                doi, record_ptr.removeprefix("/"), refs, items, med
            )
            census_role = ""
            if n in census:
                require(census[n][:2] == (urn, sha), "Dated census identity differs")
                census_role = census[n][2]
            has_key_pmid = bool(earlier[doi])
            row = {
                "ordinal": n,
                "occurrence_id": urn,
                "row_sha256": sha,
                "doi": doi,
                "owner_cohort": cohort,
                "compatible_numbered_items": len(evidence),
                "key_has_numbered_pmid": int(has_key_pmid),
                "original_pair_status": state,
                "original_med_status": med_status,
                "census_780_role": census_role,
                "numbered_item_evidence": compact(evidence),
            }
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=row, delimiter="\t", lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            if census_role:
                census_rows.append(row)
            if n == CONTROL:
                require(
                    doi == CONTROL_DOI
                    and refs == [("/5086/Reference/3", "22945")]
                    and med_status == "DOI_DIFFERS"
                    and evidence[0]["med"]
                    == [
                        {
                            "pmid": "10319519",
                            "status": "DOI_DIFFERS",
                            "indexed_doi": "10.1099/00207713-49-2-927",
                        }
                    ],
                    "Genuine mismatching PMID control differs",
                )
                pilot_bytes = table([row])
            c = counts[doi]
            c["originals"] += 1
            c[cohort] += 1
            c[f"references_{len(refs)}"] += 1
            c["with_authorized_pair"] += any(e["pair_status"] in AUTHORIZED for e in evidence)
            c["census_780"] += bool(census_role)
            c[("med", med_status)] += 1
            groups[(has_key_pmid, state, med_status, census_role or "outside_exact_780")] += 1
    require(pilot_bytes is not None, "Physical pilot absent from result")
    if pilot:
        return {}, pilot_bytes
    by_doi = []
    for doi in sorted(controls):
        c = counts[doi]
        expected = controls[doi]
        for key, field in (
            ("originals", "total_released_originals"),
            ("enumerated", "enumerated_originals"),
            ("diagnostic_361", "diagnostic_361_originals"),
            ("diagnostic_5990711_target_held", "diagnostic_5990711_originals"),
            ("references_1", "one_compatible_numbered_reference"),
            ("references_2", "two_compatible_numbered_references"),
        ):
            require(c[key] == int(expected[field]), f"Per-work control differs: {doi} {field}")
        by_doi.append(
            {
                "doi": doi,
                "originals": c["originals"],
                "prior_numbered_pmids": compact(sorted(earlier[doi])),
                "with_authorized_item_pmid": c["with_authorized_pair"],
                "without_authorized_item_pmid": c["originals"] - c["with_authorized_pair"],
                "one_reference": c["references_1"],
                "two_references": c["references_2"],
                "exact_780": c["census_780"],
                "med_status_counts": compact(
                    {key[1]: n for key, n in c.items() if isinstance(key, tuple)}
                ),
            }
        )
    totals = {
        "physical_originals": sum(c["originals"] for c in counts.values()),
        "release_dois": len(counts),
        "prior_keys_with_numbered_pmid": sum(bool(p) for p in earlier.values()),
        "prior_originals_on_keys_with_numbered_pmid": sum(
            counts[d]["originals"] for d in earlier if earlier[d]
        ),
        "prior_keys_without_numbered_pmid": sum(not p for p in earlier.values()),
        "prior_originals_on_keys_without_numbered_pmid": sum(
            counts[d]["originals"] for d in earlier if not earlier[d]
        ),
    }
    require(
        tuple(totals.values()) == (198494, 3304, 2492, 159926, 812, 38568),
        "Legacy work-level comparison differs",
    )
    totals.update(
        originals_with_authorized_item_pmid=sum(c["with_authorized_pair"] for c in counts.values()),
        two_distinct_references=sum(c["references_2"] for c in counts.values()),
        overlap_with_exact_780=len(census_rows),
        classifications=[
            {
                "key_has_numbered_pmid": k,
                "original_pair_status": s,
                "med_status": m,
                "census_780": r,
                "originals": n,
            }
            for (k, s, m, r), n in sorted(groups.items())
        ],
    )
    return {
        "originals.tsv.gz": sink.getvalue(),
        "doi-summary.tsv": table(by_doi),
        "exact-780-intersection.tsv": table(census_rows),
        "summary.json": (json.dumps(totals, indent=2) + "\n").encode(),
    }, pilot_bytes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    process(p.parse_args())


if __name__ == "__main__":
    main()
