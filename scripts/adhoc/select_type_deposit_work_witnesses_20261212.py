"""Select collection-token matches for a dated field-work census (2026-12-12).

Read a frozen BacDive release, physical field indexes, work rosters and local MED
response archives. Write each qualified original and its outcome to a private
TSV. The selection is for later individual review, with no scientific credit.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from verify_bacdive_citation_sidecars_20261208 import accession_tokens, iter_records

FIELDS = (
    "doi ordinal occurrence_id row_sha256 bacdive_id field_pointer owner_ref item_pointer "
    "deposit role qualification native_doi_path type_strain native_pmid abstract_pmid archive member "
    "member_sha256 result_index abstract_sha256 outcome match_class raw_spelling "
    "type_marker raw_start raw_end represented_at_later_cutoff"
).split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_roster(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        return {
            row["doi"]: (int(row["sole_or_all_pairs"]), int(row["already_enrolled_pairs"]))
            for row in csv.DictReader(stream, delimiter="\t") if row["scope"] == "all_keys"
        }


def pattern(token):
    # Permit whitespace/hyphen differences at an existing separator or at a
    # letter–digit transition. Never join two digit groups across new spaces.
    parts = re.findall(r"[\s-]+|[A-Za-z]+|[0-9]+|.", token)
    out = []
    prior = ""
    for index, part in enumerate(parts):
        if re.fullmatch(r"[\s-]+", part):
            separate_numbers = prior.isdigit() and index + 1 < len(parts) and parts[index + 1].isdigit()
            out.append(r"[\s-]+" if separate_numbers else r"[\s-]*")
        else:
            if prior and ((prior.isalpha() and part.isdigit())
                          or (prior.isdigit() and part.isalpha())):
                out.append(r"[\s-]*")
            out.append(re.escape(part))
        prior = part
    # The original text is retained intact, including three common typed forms.
    marker = r"(?P<marker>\s*<sup>\s*T\s*</sup>|\(T\)|T|ᵀ)?"
    return re.compile(r"(?<!\w)(?<!\w[-./])(?P<base>" + "".join(out) + ")"
                      + marker + r"(?!\w|[-./]\w)")


def matched_text(token, raw):
    expression = pattern(token)
    # Never match attributes inside retained markup. Only the explicit type
    # superscript is admissible within a contiguous raw match.
    visible = re.sub(r"<(?!/?sup>)[^>]+>", lambda m: "\0" * len(m.group()), raw)
    choices = []
    for match in expression.finditer(visible):
        base = match["base"]
        choices.append((base != token, not bool(match["marker"]), match.start(), {
            "match_class": "exact_base" if base == token else "spacing_or_hyphen",
            "raw_spelling": raw[match.start():match.end()],
            "type_marker": (match["marker"] or "").lstrip(), "raw_start": match.start(),
            "raw_end": match.end(),
        }))
    return min(choices, default=(0, 0, 0, {}), key=lambda choice: choice[:3])[3]


def med_records(archives, keys):
    found = defaultdict(dict)
    for archive_path in archives:
        with ZipFile(archive_path) as archive:
            for member in sorted(archive.namelist()):
                if not member.endswith(".json"):
                    continue
                data = archive.read(member)
                page_hash = digest(data)
                records = json.loads(data).get("resultList", {}).get("result", [])
                for index, item in enumerate(records):
                    key = (item.get("doi") or "").casefold()
                    pmid = item.get("pmid")
                    raw = item.get("abstractText") or ""
                    if (key not in keys or item.get("source") != "MED" or not pmid
                            or pmid != item.get("id") or not raw.strip()):
                        continue
                    identity = (pmid, digest(raw.encode()))
                    found[key].setdefault(identity, (raw, {
                        "archive": archive_path.name, "member": member,
                        "member_sha256": page_hash, "result_index": index,
                        "abstract_pmid": pmid, "abstract_sha256": identity[1],
                    }))
    return found


def connect(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def candidates(deposits, pair_index, keys, ordinal):
    by_record = defaultdict(list)
    with connect(deposits) as db, connect(pair_index) as pairs:
        rows = db.execute(
            "SELECT ordinal,occurrence_id,row_sha256,doi,witnesses FROM deposit_fields "
            "JOIN originals USING(ordinal) WHERE qualified = 1 "
            "AND (? IS NULL OR ordinal = ?) ORDER BY ordinal,doi", (ordinal, ordinal))
        for number, occurrence, row_hash, doi, saved in rows:
            if doi not in keys:
                continue
            quality = pairs.execute("SELECT qualification FROM pairs JOIN qualities "
                                    "USING(quality_id) WHERE ordinal=? AND doi=? "
                                    "AND sole_or_all=1", (number, doi)).fetchone()
            if not quality:
                continue
            witness, = json.loads(saved)
            (literal, begin, end), = witness["literal_spans"]
            field = witness["field"]
            idx = int(field.split("/")[1])
            by_record[idx].append({
                "doi": doi, "ordinal": number, "occurrence_id": occurrence,
                "row_sha256": row_hash, "bacdive_id": witness["bacdive_id"],
                "field_pointer": field, "owner_ref": witness["ref_id"],
                "item_pointer": witness["item"], "deposit": witness["token"],
                "role": "numbered_reference_owning_collection_field", "qualification": quality[0],
                "native_doi_path": witness["doi_pointer"], "_span": (literal, begin, end),
            })
    return by_record


def dereference(record, pointer):
    value = record
    for key in pointer.split("/")[2:]:
        key = key.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def classify(record, row, works):
    parent = dereference(record, row["field_pointer"].rsplit("/", 1)[0])
    deposits = accession_tokens(dereference(record, row["field_pointer"]))
    ref = dereference(record, row["item_pointer"])
    expected = str(row["owner_ref"])
    literal, begin, end = row.pop("_span")
    native_doi = dereference(record, row["native_doi_path"])
    owner = parent["@ref"]
    owner_ids = set(map(str, owner if isinstance(owner, list) else [owner]))
    if (record["General"]["BacDive-ID"] != row["bacdive_id"] or row["deposit"] not in deposits
            or expected != str(ref["@id"]) or expected not in owner_ids
            or native_doi[begin:end] != literal or literal.casefold() != row["doi"]):
        raise ValueError(f"Native field differs for original {row['ordinal']}")
    value = record["Name and taxonomic classification"].get("type strain", "")
    row.update(type_strain=value, native_pmid=str(ref.get("pubmed") or ""))
    if value != "yes":
        return "native_type_status_other"
    records = [(raw, source) for (pmid, _), (raw, source) in works.items()
               if not row["native_pmid"] or row["native_pmid"] == pmid]
    if not records:
        return "no_matching_retained_med_abstract"
    if len(records) != 1:
        return "ambiguous_retained_med_abstract"
    raw, source = records[0]
    row.update(source)
    hit = matched_text(row["deposit"], raw)
    if not hit:
        return "no_bounded_identifier_match"
    row.update(hit)
    return "matched"


def run(args):
    roster = read_roster(args.baseline)
    later = read_roster(args.later)
    if roster.keys() != later.keys():
        raise ValueError("Expected two censuses on the same work roster")
    eligible = {key for key, (strict, enrolled) in roster.items() if strict and not enrolled}
    selected = candidates(args.deposits, args.pairs, eligible, args.ordinal)
    keys = {r["doi"] for rows in selected.values() for r in rows}
    works = med_records(args.archives, keys)
    collected = []
    for idx, record in iter_records(args.raw):
        for row in selected.pop(idx, []):
            row["outcome"] = classify(record, row, works.get(row["doi"], {}))
            row["represented_at_later_cutoff"] = int(later[row["doi"]][1] > 0)
            collected.append(row)
    if selected or not collected:
        raise ValueError("No selected records or missing physical BacDive record")
    with args.out.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(collected, key=lambda r: (r["doi"], r["ordinal"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "later", "deposits", "pairs", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--archives", nargs="+", type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    run(parser.parse_args())
