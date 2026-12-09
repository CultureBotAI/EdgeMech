"""Verify the one WSM2073 endpoint citation lead, paper and prior inventory, 2026-12-09.

Takes the single-case source projection, private evidence root and public JATS article.
Prints one history- and source-bounded receipt. Published bytes exclude article text.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from check_metatraits_embedded_atcc_20261209 import checked, sha
from inspect_gtdb_metatraits_2549277_20261209 import OCC, ORDINAL, ROW
from verify_bacdive_citation_sidecars_20261208 import require

ARTICLE = "3f01dae9457fb813bcc84bcdbbbeaac40cb378a0ba823e2bc24fa32ba814a215"
SOURCE_EVIDENCE = "b0baaab98932c2ddbbe85fb55518a0e35f251c6946374feae019b96b91d0f45e"
SELECTION = "227f44be6b2d3f4f06c20c039f8682ef8582de31f0eb8b48e0ab8b3dc265e34b"
SCOPE_SCREEN = "99539a25d294bd278a076b382d705a5486c6a7a20ca9614756e4199f4bc595c9"
PAPER_DOI = "10.4056/sigs.4568282"
PINS = {
    "historical-source-time-224/full.json": "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9",
    "taxonomy-cache-review/named-full.json": "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
    "alpha-glucosidase-7526/history-alone/two-case-historical.json": "dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5",
    "assembly-crosswalk-8143194/history-only.json": "5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb",
    "historical-candidates.json": "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be",
    "food-cell-shape-wave-20261209/history-six.json": "ad53d7b7688061a7d9f599693815635de9c985e02c9b9096f9a32adfa95745c4",
    "m5-prospective-calibration-213-readonly/package215-02-identity-only.txt": "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2",
    "metatraits-citation-extent-20261209/nice/full.json": "5a1c867b59449f36eeae13d69875f79c71a913447e4f01b77bf23ccfd977a24a",
    "metatraits-embedded-collection-20261209/single-occurrence-union.json": "1fe04eb94b6588a8185f896b83f40f186cb4b95293793208a263720c8c416516",
}


def history_and_routes(root):
    def source(key):
        return checked((root / key).read_bytes(), PINS[key])

    four, ten, two, one, candidates, history, frozen, extent, union = PINS
    rows = [
        (r["ordinal"], r["occurrence_id"])
        for r in json.loads(source(four))["rows"]
        if r["eligible"]
    ]
    rows.extend(
        (r["release_ordinal"], r["occurrence_id"])
        for r in json.loads(source(ten))["rows"]
        if r["individual_producer_review"] is not None
    )
    rows.extend(
        (r["release_ordinal"], r["release_occurrence_id"]) for r in json.loads(source(two))["rows"]
    )
    single = json.loads(source(one))["original"]
    rows.append((single["ordinal"], single["occurrence_id"]))
    require(
        len(rows) == len({v for k, v in rows}) == len({k for k, v in rows}) == 488,
        "Unexpected historical populations",
    )
    require(
        all(k != ORDINAL and v != OCC for k, v in rows),
        "Original already in historical lower bound",
    )
    c = set(json.loads(source(candidates))["candidate_union_ids"])
    require(len(c) == 1287 and OCC not in c, "Historical candidate intersection")
    ids = set(source(frozen).decode().splitlines())
    require(len(ids) == 10 and OCC not in ids, "Frozen case intersection")
    checks = json.loads(source(history))["other_m1_checks"]
    require(len(checks) == 58, "Unexpected nonblind inventory")
    needle = re.compile(
        rb"(?<![A-Za-z0-9])(?:"
        + b"|".join(map(re.escape, [OCC.encode(), str(ORDINAL).encode(), b"2,549,277"]))
        + rb")(?![A-Za-z0-9])"
    )
    for row in checks:
        data = checked((root / row["file"]).read_bytes(), row["sha256"])
        require(not needle.search(data), "Matched existing nonblind work")
    gt = json.loads(source(extent))["producer_counts"]["infores:gtdb-metatraits"]
    require(
        gt["occurrences"] == gt["residual_lower_bound"] == gt["residual_upper_bound"] == 3417267,
        "Earlier coverage bound differs",
    )
    before = json.loads(source(union))
    require(
        before["added_original"]["occurrence_id"] != OCC
        and before["occurrences_with_measured_route"] == 4571856,
        "Later route overlaps",
    )
    return {
        "dated_historical": 488,
        "candidate_ids": len(c),
        "current_frozen_ids": len(ids),
        "dated_nonblind_files": len(checks),
        "named_overlaps": 0,
        "global_prior_union": before["occurrences_with_measured_route"],
        "original_eligible": before["eligible"],
        "input_sha256": PINS,
    }


def paper(raw):
    doc = ET.fromstring(checked(raw, ARTICLE))
    require(doc.findtext(".//article-id[@pub-id-type='doi']") == PAPER_DOI, "Wrong article")
    [table] = [t for t in doc.findall(".//table-wrap") if t.findtext("label") == "Table 1"]
    [cells] = [
        [("".join(c.itertext())).strip() for c in tr.findall("td")]
        for tr in table.findall(".//tr")
        if any("".join(c.itertext()).strip() == "Cell shape" for c in tr.findall("td"))
    ]
    require(
        cells[1:3] == ["Cell shape", "Rod"] and "TAS" in cells[3],
        "Wrong morphology or evidence extent",
    )
    [p] = [
        x
        for x in doc.findall(".//body//p")
        if "LMG 24608" in "".join(x.itertext()) and "HAMBI 3006" in "".join(x.itertext())
    ]
    require("WSM2073" in "".join(p.itertext()), "Missing independently named strain/deposits")
    return {
        "doi": PAPER_DOI,
        "pmid": "24976896",
        "pmcid": "PMC4062642",
        "article_sha256": ARTICLE,
        "scope": "named type strain WSM2073",
        "identity_locator": "Introduction, type-strain deposits LMG 24608 and HAMBI 3006",
        "morphology_locator": "Table 1, Cell shape",
        "cell": cells[2],
        "table_evidence": cells[3],
    }


def decision(evidence, prior):
    original = evidence["release"]
    require(
        (
            original["data_ordinal"],
            original["occurrence_id"],
            original["original_row_sha256"],
            original["eligible"],
        )
        == (ORDINAL, OCC, ROW, True),
        "Unbound original",
    )
    cluster = evidence["gtdb_members"]
    target = cluster["target"]
    require(
        (cluster["cluster_assemblies"], cluster["cluster_taxids"]) == (17, 17)
        and (
            target["ncbi_taxid"],
            target["ncbi_strain_identifiers"],
            target["accession"],
            target["ncbi_genbank_assembly_accession"],
        )
        == ("754035", "WSM2073", "RS_GCF_000230995.2", "GCA_000230995.3"),
        "Wrong versioned strain member",
    )
    rec = evidence["bacdive"]
    require(
        (rec["bacdive_id"], rec["index"], rec["numeric"]["id"], rec["numeric"]["level"])
        == (133469, 56433, 754035, "strain"),
        "Wrong BacDive strain",
    )
    [deposits] = rec["deposits"]
    tokens = {x.strip() for x in deposits["literal"].split(",")}
    require({"LMG 24608", "HAMBI 3006", "WSM 2073"} <= tokens, "Missing corroborating deposits")
    roles = Counter(r["role"] for r in rec["record_doi_mentions"])
    paper_roles = [r["role"] for r in rec["record_doi_mentions"] if r["doi"] == PAPER_DOI]
    [shape] = rec["shape_owners"]
    [ref] = shape["reference_entries"]
    require(
        roles == {"reference_doi": 4, "bibliography_doi": 5, "record_doi": 1}
        and paper_roles == ["bibliography_doi"]
        and ref["id"] == 29081
        and [r["doi"] for r in ref["doi_mentions"]] == ["10.1128/msphere.00237-17"],
        "Source DOI roles disagree",
    )
    summary = evidence["raw_summary"]
    require(
        summary["source_keys"] == ["summaries", "tax_name"]
        and summary["shape"][0]["percentages"] == {"rod-shaped": 100.0},
        "Wrong native field extent",
    )
    require(
        evidence["producer"]["cells"][:5]
        == [
            "NCBITaxon:754035",
            "biolink:has_phenotype",
            "METPO:1000666",
            "RO:0002200",
            "infores:gtdb-metatraits",
        ]
        and evidence["producer"]["cells"][7] == "0.0",
        "Wrong producer model",
    )
    return {
        "verified_original": ORDINAL,
        "independent_strain_endpoint_record_increment": 1,
        "candidate_union_including_this_one": prior["global_prior_union"] + 1,
        "candidate_residual": prior["original_eligible"] - prior["global_prior_union"] - 1,
        "native_species_observation_strain_owner": "unresolved: summary gives no strain or assembly",
        "possible_native_observation_donor_count": None,
        "retained_gtdb_cluster_assembly_count": cluster["cluster_assemblies"],
        "raw_field_doi": "10.1128/msphere.00237-17",
        "raw_field_paper_read": False,
        "reviewed_paper_role": "record bibliography",
        "source_cases_examined": 1,
        "role_counts": dict(roles),
        "scientific_review_credit": 0,
        "production_credit": 0,
        "calibration_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "evidence", "article", "selection", "scope-screen"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    prior = history_and_routes(args.root)
    data = checked(args.evidence.read_bytes(), SOURCE_EVIDENCE)
    selected = json.loads(checked(args.selection.read_bytes(), SELECTION))["first"]
    screen = json.loads(checked(args.scope_screen.read_bytes(), SCOPE_SCREEN))
    require(
        selected["taxid"] == 754035
        and selected["record"]["record_index"] == 56433
        and selected["record"]["typed_key_count"] == 9
        and len(screen["other_raw_records_verified_without_numeric_fields"]) == 5
        and screen["raw_records"] == 99392,
        "Membership or missing-record closure differs",
    )
    result = {
        "source_evidence_sha256": sha(data),
        "selection_sha256": SELECTION,
        "scope_screen_sha256": SCOPE_SCREEN,
        "history_and_routes": prior,
        "paper": paper(args.article.read_bytes()),
        "decision": decision(json.loads(data), prior),
    }
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
