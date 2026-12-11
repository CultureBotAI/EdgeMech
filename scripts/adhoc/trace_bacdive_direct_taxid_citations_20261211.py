"""Join the verified September direct strain→NCBI cohort to native taxdump citations, 2026-12-11.

Address individual strain records, distinct field owners and taxon-level references in one
private compressed source index. Leave historical MEDLINE and PubMed namespaces separate.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from ncbi_taxdump_citation_rows_20261211 import native
from trace_bacdive_deposit_producer_encoding_20261210 import verify_history
from trace_bacdive_deposit_taxonomy_20261210 import (
    OLD_RAW,
    OLD_ROWS,
    OLD_VERIFIED,
    checked,
    records,
)

TAXDUMP = "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1"
GUARDS = ("750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
          "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6")
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
HISTORICAL = "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a"
PILOT_FILES = ("4a441e71e0f77a0e73ba678377223a04072c28c27e4279989a5cadb9e208d320",
               "f8d667af8ce2396614722357c0f514d90d26ab6fc6c0bc8420b4fd97ea69df4b",
               "93f17390a0085ac860481cd9181275d84ec3bd03af41d422df862f36684d91b6")
PILOT = "bfe54dde67a04b88fa0d663f04a4e2f110ca4289f58d3ce6a31fc80ef4acbdad"


def private_pilot(path, pin):
    if pin is None:
        raise ValueError("Pilot digest has not been enrolled")
    first = path.lstat()
    if not stat.S_ISREG(first.st_mode) or stat.S_IMODE(first.st_mode) != 0o600:
        raise ValueError("Expected private regular pilot")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        current = os.fstat(f.fileno())
        data = f.read()
        last = path.lstat()
        if (hashlib.sha256(data).hexdigest() != pin or any(
                not os.path.samestat(s, current) or s.st_mode != current.st_mode or s.st_uid != current.st_uid
                for s in (first, last))):
            raise ValueError("Pilot digest or private identity differs")
    return json.loads(gzip.decompress(data))


def checked_dump(kg, guards):
    for f, pin in zip(("raw-before.json", "raw-after.json"), GUARDS, strict=True):
        if json.loads(checked(guards / f, pin))["scientific"]["taxdump.tar.gz"]["sha256"] != TAXDUMP:
            raise ValueError("Archived taxdump guard differs")
    return checked(kg / "data/raw/taxdump.tar.gz", TAXDUMP)


def source_rows(root, full, ordinal=None):
    folder = root / "taxonomy-source-cohort" / ("full" if full else "pilot")
    rows_sha, raw_sha, proof_sha = (OLD_ROWS, OLD_RAW, OLD_VERIFIED) if full else PILOT_FILES
    proof = json.loads(checked(folder / "verified-post391.json", proof_sha))
    if not proof["verified"] or proof["excluded"] or proof["eligible"] != (251003 if full else 1):
        raise ValueError("Different verified source population")
    original = [r for r in records(folder / "occurrences.jsonl.gz", rows_sha)
                if r["release_producer_raw_bound"] and (ordinal is None or r["ordinal"] == ordinal)]
    expected = 99381 if full and ordinal is None else 1
    if len(original) != expected or len({r["ordinal"] for r in original}) != len(original):
        raise ValueError("Different direct cohort")
    indices = {r["raw_record_indices"][0] for r in original}
    raw = {r["record_index"]: r for r in records(folder / "raw-taxonomy.jsonl.gz", raw_sha) if r["record_index"] in indices}
    if set(raw) != indices or any(r["raw_record_indices"] != [raw[r["raw_record_indices"][0]]["record_index"]]
                                  or raw[r["raw_record_indices"][0]]["bacdive_id"] != r["bacdive_id"]
                                  or len(r["producer"]) != 1 for r in original):
        raise ValueError("Original record or physical producer mismatch")
    return original, raw, [rows_sha, raw_sha, proof_sha]


def selected_owner(raw):
    nums = raw["numeric"]
    # September accepts the singleton object as-is; in arrays it picks the earliest strain, then species.
    singleton = "/General/NCBI tax id"
    if len(nums) == 1 and nums[0]["owner"].endswith(singleton):
        return nums[0] if nums[0]["id"] is not None else None
    for level in ("strain", "species"):
        for n in nums:
            if n["level"] == level:
                return n
    return None


def bind(r, raw, taxon, citations, previous):
    target = r["target"]
    s = selected_owner(raw)
    sel = "no_selected_raw_id" if not s else ("same_target" if str(s["id"]) == target else "different_target")
    label = r["release_nodes"][0]["name"] if len(r["release_nodes"]) == 1 else None
    matches = [n for n in taxon["names"] if n["value"] == label and label]
    state = "active" if len(taxon["nodes"]) == 1 else "merged" if taxon["merged"] else "deleted" if taxon["deleted"] else "no_node"
    if len(taxon["nodes"]) > 1 or sum(bool(taxon[k]) for k in ("nodes", "merged", "deleted")) > 1:
        raise ValueError("Conflicting native TaxID status")
    pmids = set(r["name_owner_identifiers"]["pmid"])
    medline_same, pubmed_same = [], []
    for x in taxon["citations"]:
        cid = x["cit_id"]
        if citations[cid]["medline_id"] in pmids:
            medline_same.append(cid)
        if citations[cid]["pubmed_id"] in pmids:
            pubmed_same.append(cid)
    hist = previous.get(r["ordinal"])
    if hist and (r["occurrence_id"], r["release_row_sha256"]) != (hist["occurrence_id"], hist["release_row_sha256"]):
        raise ValueError("Previous case has a different physical identity")
    return dict(ordinal=r["ordinal"], occurrence_id=r["occurrence_id"], row_sha256=r["release_row_sha256"],
                bacdive_id=r["bacdive_id"], target=target, producer=r["producer"], release_nodes=r["release_nodes"],
                record_index=raw["record_index"], field_disposition=r["disposition"],
                exact_numeric_indices=r["matching_numeric_indices"], exact_species_indices=r["exact_species_indices"],
                numeric_field_identifiers=r["numeric_owner_identifiers"], name_field_identifiers=r["name_owner_identifiers"],
                archived_selected_numeric_pointer=s["id_pointer"] if s else None, selected_numeric_status=sel,
                native_taxid_status=state, native_label_match_classes=sorted({n["name_class"] for n in matches}),
                matching_native_pubmed_citation_ids=pubmed_same,
                native_medline_token_equal_to_name_owner_pmid=medline_same,
                historical_418=(dict(ordinal=hist["release_ordinal"], independent_rejection=hist["independent_rejection"],
                                     dated_individual_review=bool(hist["individual_producer_review"])) if hist else None))


def summary(rows, raw, taxa, citations, roster):
    counts, dispositions, memberships = Counter(), Counter(), defaultdict(set)
    selected_status = Counter()
    all_name = set()
    for r in rows:
        tax = taxa[r["target"]]
        items = [citations[x["cit_id"]] for x in tax["citations"]]
        field = r["name_field_identifiers"]
        all_name.update(field["doi"])
        typed = {x["doi"] for x in raw[r["record_index"]]["record_doi_inventory"]
                 if x["role"] in ("reference_doi", "bibliography_doi")}
        keys = {x["key"] for c in items for x in c["doi_literals"]}
        labels = {"taxon_has_native_citation": bool(items), "native_pubmed_nonzero": any(c["pubmed_id"] != "0" for c in items),
                  "native_medline_nonzero": any(c["medline_id"] != "0" for c in items),
                  "taxon_citation_but_no_unique_name_or_numeric_doi_pmid":
                      bool(items) and not any(r[k][f] for k in ("numeric_field_identifiers", "name_field_identifiers")
                                              for f in ("doi", "pmid")),
                  "native_pubmed_equals_raw_name_pmid": bool(r["matching_native_pubmed_citation_ids"]),
                  "native_medline_token_equals_raw_name_pmid": bool(r["native_medline_token_equal_to_name_owner_pmid"]),
                  "native_doi_literal_in_record_typed_keys": bool(keys & typed),
                  "native_doi_literal_in_name_owner_keys": bool(keys & set(field["doi"])),
                  "taxon_citation_source_has_doi_literal": bool(keys),
                  "previous_418": bool(r["historical_418"]), "previous_418_rejected":
                      bool(r["historical_418"] and r["historical_418"]["independent_rejection"])}
        counts.update(k for k, ok in labels.items() if ok)
        dispositions[r["native_taxid_status"]] += 1
        selected_status[r["selected_numeric_status"]] += 1
    for rec in raw.values():
        for item in rec["record_doi_inventory"]:
            memberships[item["role"]].add(item["doi"])
    memberships["numeric_owner_doi"] = {k for r in rows for k in r["numeric_field_identifiers"]["doi"]}
    memberships["name_owner_doi"] = all_name
    memberships["name_owner_registry_doi"] = {k for r in rows for k in r["name_field_identifiers"]["registry_doi"]}
    memberships["all_record_typed"] = memberships["reference_doi"] | memberships["bibliography_doi"]
    memberships["taxdump_citation_doi_literals"] = {a["key"] for c in citations.values() for a in c["doi_literals"]}
    overlaps = {k: {"distinct": len(v), "in_typed_bacdive_roster": len(v & roster),
                    "outside": len(v - roster)} for k, v in memberships.items()}
    return dict(originals=len(rows), distinct_taxids=len(taxa), taxids_with_citations=sum(bool(t["citations"]) for t in taxa.values()),
                native_citation_records=len(citations), distinct_native_pubmed_ids=len({v["pubmed_id"] for v in citations.values()} - {"0"}),
                distinct_native_medline_ids=len({v["medline_id"] for v in citations.values()} - {"0"}),
                selected_numeric_status=dict(selected_status), native_taxid_status=dict(dispositions),
                counts=dict(counts), doi_scopes=overlaps, scientific_review_credit=0)


def encode(doc):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=5, mtime=0) as gz:
        with io.TextIOWrapper(gz, encoding="utf-8") as out:
            json.dump(doc, out, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            out.write("\n")
    return buf.getvalue()


def run(a, full, ordinal=None):
    verify_history(a.root, a.kg)
    originals, raw, pins = source_rows(a.root, full, ordinal)
    targets, cites, members = native(checked_dump(a.kg, a.archive), {r["target"] for r in originals})
    prev = json.loads(checked(a.root / "taxonomy-cache-review/private-full.json", HISTORICAL))["rows"]
    previous = {r["release_ordinal"]: r for r in prev}
    roster = set(gzip.decompress(checked(a.root / "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
                                         ROSTER)).decode().splitlines())
    if len(roster) != 84671:
        raise ValueError("Wrong literal roster")
    rows = [bind(r, raw[r["raw_record_indices"][0]], targets[r["target"]], cites, previous) for r in originals]
    return dict(originals=rows, raw_records={str(k): v for k, v in raw.items()}, taxa=targets, citations=cites,
                inputs=dict(taxdump=TAXDUMP, taxdump_members=members, archives=GUARDS, old_source=pins,
                            earlier_taxonomy=HISTORICAL, roster=ROSTER),
                summary=summary(rows, raw, targets, cites, roster))


def select(report, row):
    tax = report["taxa"][row["target"]]
    ids = {ref["cit_id"] for ref in tax["citations"]}
    return dict(original=row, raw_record=report["raw_records"][str(row["record_index"])], taxon=tax,
                citations={cid: report["citations"][cid] for cid in ids})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "kg", "archive", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--verified-pilot", type=Path)
    modes.add_argument("--source-control-ordinal", type=int, help="Read one selected direct original using its complete frozen source inputs")
    a = p.parse_args()
    prior = private_pilot(a.verified_pilot, PILOT) if a.verified_pilot else None
    product = run(a, prior is not None or a.source_control_ordinal is not None, a.source_control_ordinal)
    if prior:
        sample, = prior["originals"]
        (actual,) = [r for r in product["originals"] if r["ordinal"] == sample["ordinal"]]
        if select(product, actual) != select(prior, sample) or product["inputs"]["taxdump_members"] != prior["inputs"]["taxdump_members"]:
            raise ValueError("Expanded lookup does not reproduce saved pilot")
    publish(a.out, encode(product))
    print(json.dumps(product["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
