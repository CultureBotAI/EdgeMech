"""Add three work attributions from numbered reference titles to the private DOI lookup.

EdgeMech #321, 2026-12-11. Reads the frozen v2 TSV, native item/source receipts,
two retained MED responses and the dated catalog. No publication or provider access.
"""

import argparse
import csv
import gzip
import io
import json
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from append_pubmed_doi_spellings_20261211 import CATALOG, TABLE_HEADER, as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import require

INDEX = ("portable-bacdive-doi-union-ibj-20261211/doi-lookup-v2.tsv.gz",
         "192ca757e0594d3f88d9498cc7fb9c4dd9e7b374c1313f986ba89fd0cfed1698")
NATIVE = ("native-noid-citation-title-inventory-20261211/singleton-full.json",
          "43342a2d8124d2af90b5fb18d460eb13de13c1fc693139afde08088ac98c667a")
ASM = ("three-native-title-citation-identities-20261211/ASM-43429-M1-READBACK.json",
       "f8be996ae34e8b3f7d4beabe1711cc44e2b22576882a823d7ef4f0bbad7ff108")
MED_DIR = "bacdive-pubmed-identity-20261210/pages/"
MED = {
    "43427": (MED_DIR + "c01ba252dc5268655d8efe9aa4000395f5916833d44d37b1009fe644714974d6.json",
              "2f8f94029570d4407e5326cfd8ca2fd44b618b66a5b1182c20b10f5987b53d73"),
    "43428": (MED_DIR + "94438440c0200cd574bf0339dbce2a43b723868e4381185ff4f17caffaf63c47.json",
              "fa29947152860a93df662b95e2fa2a4a367ea3b00423b608a4021913a029be7d"),
}
NEW_PTR = "/22736/Reference/2"
HEADER = (*TABLE_HEADER, "all_source_routes", "numbered_title_items", "numbered_title_pointer",
          "numbered_title_reference_id", "numbered_title_attributed_pmid", "numbered_title_evidence")
ROUTES = {"both": "literal+pmid_only_item", "literal_only": "literal", "external_only": "pmid_only_item"}


def folded(title):
    return " ".join(unicodedata.normalize("NFC", title).casefold().split()).rstrip(".")


def publisher_attribution(item, asm, catalog):
    key, pmid = asm["doi"], asm["pmid"]
    require(asm["native_item_source_sha256"] == NATIVE[1] and asm["native_pointer"] == item["item"]
            and type(asm["native_numbered_reference"]) is int and asm["native_numbered_reference"] == item["reference_number"]
            and type(asm["native_bacdive_id"]) is int and asm["native_bacdive_id"] == item["record_id"]
            and asm["work_identity_only"] is True and asm["observer"] == "M1"
            and item["bibliography_items_on_record"] == 0 and not item["bibliography_title_matches"]
            and asm["source"] == "https://journals.asm.org/doi/" + key
            and asm["pubmed_locator"] == "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/",
            "Publisher receipt and numbered item disagree")
    require(len(catalog) == 647, "Different local catalog")
    terms = {s.lower() for rec in catalog.values() for s in rec["identifiers"]}
    require(terms.isdisjoint({"doi:" + key, "pmid:" + pmid}), "New key needs a holdings measurement")
    return key, [item["item"], str(item["reference_number"]), pmid, "M1_publisher_metadata"]


def sibling_attribution(item, page):
    (match,) = item["bibliography_title_matches"]
    (pmid,), (key,) = match["pmids"], match["doi_keys"]
    raw_title = item["native_metadata"]["title"]
    require(match["item"].startswith("/" + str(item["record_index"]) + "/External links/literature/")
            and isinstance(match["raw_title_equal"], bool)
            and (match["title"] == raw_title) == match["raw_title_equal"]
            and folded(match["title"]) == folded(raw_title), "Different bibliography item or title")
    candidates = [entry for entry in page["resultList"]["result"]
                  if entry.get("source") == "MED" and entry.get("id") == entry.get("pmid") == pmid]
    require(len(candidates) == 1 and candidates[0]["doi"].lower() == key
            and folded(candidates[0]["title"]) == folded(raw_title), "Different retained MED work")
    if item["reference_number"] == 43427:
        native_url = urlsplit(item["native_metadata"]["doi/url"].strip())
        pmcid = candidates[0]["pmcid"]
        article_paths = {
            "www.ncbi.nlm.nih.gov": f"/pmc/articles/{pmcid}",
            "ncbi.nlm.nih.gov": f"/pmc/articles/{pmcid}",
            "pmc.ncbi.nlm.nih.gov": f"/articles/{pmcid}",
        }
        require(pmcid == "PMC167611" and native_url.scheme in {"http", "https"}
                and article_paths.get(native_url.netloc.lower()) == native_url.path.removesuffix("/"),
                "Native URL and MED PMCID differ")
    role = "same_record_exact_title+MED" if match["raw_title_equal"] else "same_record_formatted_title+MED"
    return key, [item["item"], str(item["reference_number"]), pmid, role]


def enriched(prior, evidence):
    if evidence:
        source = "numbered_title" if prior[1] == "neither_v2_route" else ROUTES[prior[1]] + "+numbered_title"
        return [*prior, source, "1", *evidence]
    return [*prior, ROUTES[prior[1]], "0", "", "", "", ""]


def run(root, out, phase):
    previous = gzip.decompress(checked(root, INDEX))
    table = csv.reader(io.StringIO(previous.decode()), delimiter="\t")
    require(tuple(next(table)) == TABLE_HEADER, "V2 header differs")
    rows = list(table)
    keys = [row[0] for row in rows]
    require(len(rows) == 85061 and sorted(set(keys)) == keys, "V2 keys differ")
    items = json.loads(checked(root, NATIVE))["details"]
    key, addition = publisher_attribution(items[NEW_PTR], json.loads(checked(root, ASM)),
                                          json.loads(checked(root, CATALOG)))
    require(key not in keys and len(items) == 3, "Publisher key already enrolled or candidates differ")
    new_row = [key, "neither_v2_route", "0", "0", "0", "0", "", "", "", "", "0", "0", "0",
               "NA", "NA", "NA", "", ""]
    pilot = as_tsv(HEADER, [enriched(new_row, addition)])
    if phase == "pilot":
        publish(out / "pilot.tsv.gz", gzip_bytes(pilot), allow_identical=True)
        return
    require(gzip.decompress((out / "pilot.tsv.gz").read_bytes()) == pilot, "Wrong saved pilot")
    evidence = {key: addition}
    for pointer, item in items.items():
        if pointer != NEW_PTR:
            pair, source = sibling_attribution(item, json.loads(checked(root, MED[str(item["reference_number"])])))
            require(pair in keys and pair not in evidence, "Unexpected same-record key")
            evidence[pair] = source
    output = [enriched(r, evidence.get(r[0])) for r in sorted(rows + [new_row], key=lambda r: r[0])]
    require(len(output) == 85062 and len(evidence) == 3, "Unexpected v3 identity total")
    require(as_tsv(TABLE_HEADER, [row[:len(TABLE_HEADER)] for row in output if row[0] != key]) == previous
            and as_tsv(HEADER, [r for r in output if r[0] == key]) == pilot, "Predecessor/control differs")
    require([sum(int(r[i]) for r in output) for i in (2, 3, 4, 5, 19)] == [173899, 57456, 1, 505, 3],
            "Citation-role totals differ")
    require(Counter(r[18] for r in output) == {"literal": 84664, "literal+pmid_only_item": 5,
            "pmid_only_item": 390, "literal+numbered_title": 2, "numbered_title": 1},
            "Source-route membership differs")
    publish(out / "doi-lookup-v3.tsv.gz", gzip_bytes(as_tsv(HEADER, output)), allow_identical=True)
    publish(out / "three-title-bindings.tsv", as_tsv(HEADER, [r for r in output if r[0] in evidence]),
            allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for name in ("root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.out, args.phase)
