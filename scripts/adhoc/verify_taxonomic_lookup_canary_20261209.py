"""Select and replay one explicit taxonomic citation lookup for BacDive 140893, 2026-12-09.

Selection reads the frozen bridge, census and scope; it prints one ordinal/ID.
Verification compares the persisted positive lookup with all bibliographic
pointers, roles, spans and owner links in the original, digest-checked download.
No biological values or source-row text are written.
"""

import argparse
import hashlib
import json
import zlib
from bisect import bisect_left
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, checked
from prepare_bacdive_citation_20261208 import save_once
from summarize_bacdive_locator_join_20261209 import PHASES, RAW
from verify_bacdive_doi_catalog_20261209 import iter_records, source_rows

STRAIN = 140893
PAPER = "10.1099/ijsem.0.000893"
EXPECTED_ORDINAL = 4_421_370
EXPECTED_ID = "urn:kg-microbe:occurrence:v1:d2e4938c296a373f1079d353a0de98429432739e45bb5c30cee928440979aca0"
IDENTIFIERS = {"NCBITaxon:1743261", "kgmicrobe.strain:bacdive_140893",
               "kgmicrobe.strain:KACC-16954", "kgmicrobe.strain:JCM-30862"}
# These pins are independent of the report under test. The row digest is
# recomputed directly from the original census bytes in the selection step.
PROVENANCE = {
    "row_sha256": "8407c398bc9405a9666a4e16e6c7f847722e8b67eab01cc83a2925ed9f24dc56",
    "census_partition_sha256": "4dac6f5d5736faddfa2d69e68d7b5e3883d8d9050547da48826e0b164dd1ba84",
    "release_manifest_sha256": "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2",
    "edge_member_sha256": "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
    "census_manifest_sha256": "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e",
    "scope_manifest_sha256": "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    "raw_bacdive_sha256": "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2",
    "catalog_sha256": "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8",
    "catalog_verifier_sha256": "1ae7b69465c191bb9dffff6b5897349ebc796f114c9873a3ae7a2d40fae4ae41",
}
LOCATORS = [dict(release_field=role, token_index=0, bacdive_id=STRAIN) for role in ("subject", "publications")]


def select(bridge, census_directory, scope_directory):
    locators = pq.read_table(pa.BufferReader(checked(bridge, PHASES["full"]["parquet"])),
                             columns=["row_number", "occurrence_id"], filters=[("bacdive_id", "=", STRAIN)])
    census = json.loads(checked(census_directory / "census-manifest.json", CENSUS))
    scope = json.loads(checked(scope_directory / "selected-scope-manifest.json", SCOPE))
    end_rows = [p["last_row"] for p in census["partitions"]]
    columns = [census["source"]["header"].index(column) for column in ("subject", "predicate", "object")]
    previous = None
    for ordinal, oid in sorted(set(zip(locators["row_number"].to_pylist(), locators["occurrence_id"].to_pylist(),
                                       strict=True))):
        i = bisect_left(end_rows, ordinal)
        part = census["partitions"][i]
        if i != previous:
            table = pq.read_table(pa.BufferReader(checked(census_directory / part["path"], part["sha256"])),
                                  columns=["occurrence_id", "source_row"])
            descriptor = scope["partitions"][i]
            bits = zlib.decompress(checked(scope_directory / descriptor["file"], descriptor["sha256"]))
            previous = i
        index = ordinal - part["first_row"]
        if not bits[index // 8] & (1 << (index % 8)):
            continue
        row = table.slice(index, 1).to_pylist()[0]
        if row["occurrence_id"] != oid:
            raise ValueError("Locator/census identity mismatch")
        fields = row["source_row"].decode().split("\t")
        subject, predicate, obj = (fields[n] for n in columns)
        if (predicate in {"biolink:subclass_of", "biolink:same_as", "biolink:exact_match"}
                and subject in IDENTIFIERS and obj in IDENTIFIERS):
            publications = fields[census["source"]["header"].index("publications")]
            if ((ordinal, oid) != (EXPECTED_ORDINAL, EXPECTED_ID)
                    or hashlib.sha256(row["source_row"]).hexdigest() != PROVENANCE["row_sha256"]
                    or part["sha256"] != PROVENANCE["census_partition_sha256"]
                    or subject != "kgmicrobe.strain:bacdive_140893" or "bacdive" in obj.lower()
                    or publications != "https://bacdive.dsmz.de/strain/140893"):
                raise ValueError("Positive control identity or explicit locator differs in original source row")
            return dict(ordinal=ordinal, occurrence_id=oid, predicate=predicate, bacdive_id=STRAIN)
    raise ValueError("No eligible explicit taxonomic assertion between the frozen identifiers")


def verify_identity(report):
    if (any(report.get(k) != v for k, v in PROVENANCE.items())
            or (report["ordinal"], report["occurrence_id"]) != (EXPECTED_ORDINAL, EXPECTED_ID)
            or (report["scope_disposition"], report["record_resolution"], report["scientific_review_credit"])
            != ("eligible", "all_ids_have_raw_records", 0)
            or type(report["scientific_review_credit"]) is not int
            or report["evidence_extent"] != "record_level_citation_leads"
            or Counter(json.dumps(loc, sort_keys=True) for loc in report["release_locators"])
            != Counter(json.dumps(loc, sort_keys=True) for loc in LOCATORS)
            or report["unresolved_release_inputs"]
            or [s["bacdive_id"] for s in report["strains"]] != [STRAIN]):
        raise ValueError("Unexpected positive lookup selection")


def verify(raw, output):
    report = json.loads(output.read_bytes())
    verify_identity(report)
    records = report["strains"][0]["records"]
    if len(records) != 1 or report["strains"][0]["resolution"] != "unique_raw_record":
        raise ValueError("Expected one target strain record")
    item, = records
    actual = Counter((x["pointer"], x["role"], x["raw_doi"], *x["character_span"], x["normalized_doi"],
                      x["reference_pointer"], x["reference_id"]) for x in item["doi_occurrences"])
    has_paper = any(key[1] in {"reference_doi", "bibliography_doi"} and key[5] == PAPER for key in actual)
    if not has_paper:
        raise ValueError("Target bibliography entry missing")
    matches = 0
    for index, record in iter_records(raw):
        if record["General"]["BacDive-ID"] != STRAIN:
            continue
        matches += 1
        malformed = []
        expected = source_rows(index, record, malformed)
        entries = Counter((x["pointer"], x["reference_id"], int(x["contains_literal_doi"]))
                          for x in item["doi_related_reference_entries"])
        links = Counter((x["owner_pointer"], x["ref_pointer"], x["reference_id"])
                        for x in item["record_internal_field_reference_links"])
        if (item["record_pointer"] != f"/{index}" or actual != Counter(expected["doi_occurrences"])
                or entries != Counter((p, ref, has_doi) for p, ref, _, has_doi in expected["reference_entries"])
                or links != Counter((owner, ptr, ref) for owner, ptr, ref, _ in expected["field_reference_links"])
                or malformed or item["malformed_source_doi_leads"]):
            raise ValueError("Positive lookup does not match original raw bibliography")
    # The streaming reader checks the original download hash on exhaustion.
    if matches != 1:
        raise ValueError("Target strain is absent or duplicated in frozen source")
    roles = Counter()
    for key, count in actual.items():
        roles[key[1]] += count
    return dict(ordinal=report["ordinal"], occurrence_id=report["occurrence_id"], raw_sha256=RAW,
                doi_roles=roles, checked_reference_entries=sum(entries.values()), checked_links=sum(links.values()),
                verification="passed", scientific_review_credit=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    selection = modes.add_parser("select")
    for name in ("bridge", "census", "scope"):
        selection.add_argument("--" + name, type=Path, required=True)
    replay = modes.add_parser("verify")
    replay.add_argument("--raw", type=Path, required=True)
    replay.add_argument("--lookup", type=Path, required=True)
    replay.add_argument("--receipt", type=Path, help="Save an independent, private no-clobber replay receipt")
    args = parser.parse_args()
    result = (select(args.bridge, args.census, args.scope) if args.mode == "select" else verify(args.raw, args.lookup))
    serialized = json.dumps(result, sort_keys=True)
    if args.mode == "verify" and args.receipt:
        save_once(args.receipt, (serialized + "\n").encode())
    print(serialized)
