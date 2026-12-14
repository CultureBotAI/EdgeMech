# /// script
# requires-python = ">=3.11"
# dependencies = ["ijson==3.6.0"]
# ///
"""Find unresolved Figshare strain rows with independent collection and accession evidence.

Read the September BacDive JSON, Figshare deposit, and a pinned original/row
worksheet. Emit inspectable strain-level candidate evidence for EdgeMech citation
coverage. Run a selected original before a full pass. December 14, 2026.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

# Only numeric deposit numbers with a whole, recognized collection prefix.
BANKS = "ATCC BCC CECT CGMCC CIP DSM DSMZ IAM IBRC JCM KACC KCTC LMG NBRC NCIMB NRRL VKM".split()
BANK = re.compile(r"(" + "|".join(BANKS) + r")\s*(\d+)(?:\(T\)|T)?", re.I)
BANK_NUMBER_SEPARATOR = re.compile(r"\b(" + "|".join(BANKS) + r")\s*=\s*(?=\d)", re.I)
ACCESSION = re.compile(r"[A-Z]{1,4}[0-9]{5,9}(?:\.[0-9]+)?")
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s|;]+", re.I)
EXPECTED_HASHES = {
    "worksheet": "1e1f5521ccfec2914b1ff87a6818ce1e454d553a79e607208edeb7471fb0ae8e",
    "dataset": "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    "bacdive": "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2",
}


def deposits(value):
    found = set()
    if not isinstance(value, str):
        return found
    value = BANK_NUMBER_SEPARATOR.sub(r"\1 ", value)
    for item in re.split(r"[,;|=]", value):
        match = BANK.fullmatch(item.strip())
        if match:
            prefix, number = match.groups()
            found.add(("DSM" if prefix.upper() == "DSMZ" else prefix.upper(), number))
    return found


def read_tsv(path, encoding="utf-8"):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding=encoding, newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def accession_items(record, index):
    block = record.get("Sequence information", {}).get("16S sequences", [])
    indexed = enumerate(block) if isinstance(block, list) else [(None, block)]
    for pos, value in indexed:
        if not isinstance(value, dict) or not isinstance(value.get("accession"), str):
            continue
        base = f"/{index}/Sequence information/16S sequences"
        yield value["accession"], (base if pos is None else f"{base}/{pos}") + "/accession"


def match(worksheet, dataset, bacdive, selected):
    import ijson

    unresolved = defaultdict(list)
    for original in read_tsv(worksheet):
        if original["dataset_row"] or (
            selected is not None and int(original["ordinal"]) != selected
        ):
            continue
        if original["bacdive_ids"].isdigit():
            unresolved[int(original["bacdive_ids"])].append(original)

    if selected is not None and sum(map(len, unresolved.values())) != 1:
        raise ValueError(
            f"Expected one unresolved original with a single BacDive record: {selected}"
        )

    deposit_rows = defaultdict(list)
    accession_rows = Counter()
    for num, row in enumerate(read_tsv(dataset, "latin-1"), 1):
        accession = row["16S rDNA accession number"].strip()
        accession_rows[accession] += 1
        banks = deposits(row["culture collection codes"])
        if (
            len({bank for bank, number in banks}) >= 2
            and ACCESSION.fullmatch(accession)
            and DOI.fullmatch(row["article doi"].strip())
        ):
            deposit_rows[accession].append((num, row, banks))

    owner_ids = defaultdict(set)
    proposed = []
    with bacdive.open("rb") as raw:
        for index, record in enumerate(ijson.items(raw, "item", use_float=True)):
            bid = int(record["General"]["BacDive-ID"])
            hits = defaultdict(list)
            for accession, pointer in accession_items(record, index):
                if accession in deposit_rows:
                    owner_ids[accession].add(index)
                    hits[accession].append(pointer)
            if not hits or bid not in unresolved:
                continue
            tax = record["Name and taxonomic classification"]
            native_banks = deposits(record.get("External links", {}).get("culture collection no."))
            for accession, pointers in hits.items():
                for num, row, banks in deposit_rows[accession]:
                    same = native_banks & banks
                    name = (row["Genus name"] + " " + row["species name"]).strip()
                    if (
                        len({bank for bank, number in same}) < 2
                        or name.casefold() != str(tax.get("species", "")).strip().casefold()
                    ):
                        continue
                    literal = row["article doi"].strip()
                    refs = record.get("Reference", [])
                    if isinstance(refs, dict):
                        refs = [refs]
                    numbered = [
                        {"id": ref.get("@id"), "pmid": ref.get("pubmed"), "index": j}
                        for j, ref in enumerate(refs)
                        if str(ref.get("doi/url", "")).lower() == literal.lower()
                    ]
                    proposed.append(
                        {
                            "bacdive_id": bid,
                            "index": index,
                            "species": name,
                            "data_row": num,
                            "native_designation": tax.get("strain designation"),
                            "dataset_designation": row["strain name"],
                            "native_type_flag": tax.get("type strain"),
                            "banks": [p + n for p, n in sorted(same)],
                            "accession": accession,
                            "native_pointers": pointers,
                            "literal_doi": literal,
                            "work": literal.lower(),
                            "native_numbered_references": numbered,
                            "year": row["IJSEM year"],
                            "first_page": row["article first page"],
                            "ordinals": [int(r["ordinal"]) for r in unresolved[bid]],
                        }
                    )
    candidates = []
    provisional = [
        p for p in proposed if len(owner_ids[p["accession"]]) == accession_rows[p["accession"]] == 1
    ]
    record_counts = Counter(p["index"] for p in provisional)
    for p in proposed:
        a = p["accession"]
        p["native_accession_owners"] = sorted(owner_ids[a])
        p["deposited_accession_rows"] = accession_rows[a]
        if len(owner_ids[a]) == accession_rows[a] == 1 and record_counts[p["index"]] == 1:
            candidates.append(p)
    return {
        "source_records_examined": len(unresolved),
        "unresolved_originals_examined": sum(map(len, unresolved.values())),
        "qualified_records": len({c["index"] for c in candidates}),
        "qualified_originals": len({n for c in candidates for n in c["ordinals"]}),
        "pair_candidates": candidates,
        "excluded_nonunique": [p for p in proposed if p not in candidates],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in EXPECTED_HASHES:
        parser.add_argument("--" + role, type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for role, expected in EXPECTED_HASHES.items():
        with getattr(args, role).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected source bytes for {role}")
    result = match(args.worksheet, args.dataset, args.bacdive, args.ordinal)
    result["source_sha256"] = EXPECTED_HASHES
    result["pilot_ordinal"] = args.ordinal
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
