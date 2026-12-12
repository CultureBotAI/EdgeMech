"""Compare every matching collection field with its own numbered references (2026-12-12).

Read a dated deposit-DOI additions TSV, physical release and producer, archived
BacDive records and producer claim disputes. Emit a private JSON source report.
An optional ordinal runs the same comparison for one positive control.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import (
    accession_slug,
    iter_records,
    nested_entries,
    raw_accessions,
)

DOI_VALUE = re.compile(r"\s*(?:https?://(?:dx\.)?doi\.org/)?(10\.[0-9]{4,9}/[^\s|]+)\s*", re.I)
RELATIONS = {"biolink:subclass_of": "rdfs:subClassOf", "biolink:close_match": "skos:closeMatch"}
SOURCE = "infores:bacdive"


def checked_rows(path, expected):
    """Verify the selected physical line identities, newline-inclusive digest and publication cell."""
    found = {}
    with path.open("rb") as stream:
        header = next(stream).decode().rstrip("\r\n").split("\t")
        for ordinal, line in enumerate(stream, 1):
            if ordinal not in expected:
                continue
            actual = hashlib.sha256(line).hexdigest()
            row, pin = expected[ordinal]
            if actual != pin:
                raise ValueError(f"Physical row {ordinal} digest disagrees")
            fields = dict(zip(header, line.decode().rstrip("\r\n").split("\t"), strict=True))
            if (
                fields["subject"],
                fields["object"],
                fields["primary_knowledge_source"],
                fields["predicate"],
                fields["relation"],
            ) != (
                row["subject"],
                "NCBITaxon:" + row["taxid"],
                SOURCE,
                "biolink:subclass_of",
                RELATIONS["biolink:subclass_of"],
            ):
                raise ValueError(f"Physical row {ordinal} identity disagrees")
            found[ordinal] = {
                "ordinal": ordinal,
                "sha256": actual,
                "predicate": fields["predicate"],
                "relation": fields["relation"],
                "publications": fields["publications"],
            }
            if len(found) == len(expected):
                break
    if found.keys() != expected.keys():
        raise ValueError("Missing physical rows")
    return found


def historical_subject(token):
    # The September producer strips punctuation before constructing its accession ID.
    text = token.translate(str.maketrans("", "", '()"')).strip().replace(" ", "-").replace(":", "-")
    return "kgmicrobe.strain:" + text if len(text) > 3 else None


def ref_id(value):
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]+", text):
        raise ValueError(f"Unrecognized native reference ID {value!r}")
    return str(int(text))


def claim_field(raw, index, path, parent, tokens):
    own_ids = parent.get("@ref", [])
    own_ids = own_ids if isinstance(own_ids, list) else [own_ids]
    ids = [ref_id(v) for v in own_ids]
    references = []
    for pointer, item in nested_entries(raw, "Reference", f"/{index}"):
        if "@id" not in item or ref_id(item["@id"]) not in ids:
            continue
        value = item.get("doi/url")
        doi = None
        if isinstance(value, str):
            match = DOI_VALUE.fullmatch(value)
            if match:
                doi = match.group(1).lower()
        references.append(
            {
                "id": ref_id(item["@id"]),
                "pointer": pointer,
                "doi_or_url": value,
                "doi": doi,
                "pmid": item.get("pubmed"),
            }
        )
    return {
        "record_index": index,
        "bacdive_id": raw["General"]["BacDive-ID"],
        "field": path,
        "ref_pointer": path.rsplit("/", 1)[0] + "/@ref" if "@ref" in parent else None,
        "ref_ids": ids,
        "items": references,
        "tokens": tokens,
    }


def collect_claims(raw_path, subjects):
    by_subject = defaultdict(list)
    for index, raw in iter_records(raw_path):
        for path, text, parent in raw_accessions(raw, index):
            matches = defaultdict(list)
            for pos, raw_token in enumerate(text.split(",")):
                subject = historical_subject(raw_token)
                if subject in subjects:
                    token = raw_token.strip()
                    matches[subject].append(
                        {
                            "index": pos,
                            "source": raw_token,
                            "literal": "kgmicrobe.strain:" + accession_slug(token) == subject,
                        }
                    )
            for subject, tokens in matches.items():
                by_subject[subject].append(claim_field(raw, index, path, parent, tokens))
    return by_subject


def producer_claims(path, claims):
    """Keep just record-to-deposit and record-to-taxon edges for the raw claimants."""
    claims_by_record = defaultdict(set)
    for subject, fields in claims.items():
        for field in fields:
            claims_by_record[str(field["bacdive_id"])].add(subject)
    record_edges = re.compile(
        rb"^kgmicrobe\.strain:bacdive_("
        + b"|".join(key.encode() for key in claims_by_record)
        + rb")\tbiolink:(close_match|subclass_of)\t([^\t]*)\t"
    )
    found = defaultdict(list)
    with path.open("rb") as stream:
        header = next(stream).decode().rstrip("\r\n").split("\t")
        if header[:3] != ["subject", "predicate", "object"]:
            raise ValueError("Unexpected producer column order for claimant scan")
        for line_number, line in enumerate(stream, 2):
            match = record_edges.match(line)
            if match is None:
                continue
            key, predicate, obj = (x.decode() for x in match.groups())
            deposit = predicate == "close_match" and obj in claims_by_record[key]
            taxon = predicate == "subclass_of" and obj.startswith("NCBITaxon:")
            if not (deposit or taxon):
                continue
            row = dict(zip(header, line.decode().rstrip("\r\n").split("\t"), strict=True))
            if (
                row["relation"] != RELATIONS[row["predicate"]]
                or row["primary_knowledge_source"] != SOURCE
            ):
                raise ValueError(
                    f"Wrong claimant edge relation or source at producer line {line_number}"
                )
            if deposit:
                found[key, obj].append(line_number)
            else:
                found[key, "taxon"].append({"line": line_number, "target": obj})
    for subject, fields in claims.items():
        for field in fields:
            key = str(field["bacdive_id"])
            field["producer_deposit_lines"] = found[key, subject]
            field["producer_record_taxa"] = found[key, "taxon"]
            if not field["producer_deposit_lines"] or not field["producer_record_taxa"]:
                raise ValueError(
                    f"Missing producer claimant correspondence for {subject} and {key}"
                )


def parent_comparison(row, fields, dispute):
    observed = sorted(
        {taxon["target"] for field in fields for taxon in field["producer_record_taxa"]}
    )
    asserted = "NCBITaxon:" + row["taxid"]
    if dispute is None:
        if observed != [asserted]:
            raise ValueError(f"Record taxon targets differ without a dispute for {row['ordinal']}")
        return (
            "one_record_target"
            if len({f["record_index"] for f in fields}) == 1
            else "same_target_on_every_claimant"
        )
    ids = {str(field["bacdive_id"]) for field in fields}
    if (
        len(observed) < 2
        or len(observed) != int(dispute["parent_count"])
        or observed != sorted(dispute["parents"].split("|"))
        or sorted(dispute["bacdive_ids"].split("|")) != sorted(ids)
        or dispute["resolution"] != "collapsed"
        or dispute["asserted_parent"] != asserted
    ):
        raise ValueError(f"Claimant and producer conflict evidence disagree for {row['ordinal']}")
    return "shared_ancestor_in_producer_dispute"


def selected_disputes(path, subjects):
    selected = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            subject = row["strain_id"]
            if subject in subjects:
                if subject in selected:
                    raise ValueError(f"Duplicate producer dispute for {subject}")
                selected[subject] = row
    return selected


def matches_item(item, witness, doi):
    if (
        item["id"] != witness["ref_id"]
        or item["pointer"] != witness["item"]
        or item["pointer"] + "/doi~1url" != witness["doi_pointer"]
        or item["doi"] != doi
    ):
        return False
    match = DOI_VALUE.fullmatch(item["doi_or_url"])
    return match is not None and witness["literal_spans"] == [[match.group(1), *match.span(1)]]


def bindings(row, fields):
    """Compare possible witnesses to raw fields and distinguish owner from work agreement."""
    if not fields:
        raise ValueError("No physical claimant fields")
    witnesses = json.loads(row["witnesses"])
    if not isinstance(witnesses, list) or not witnesses:
        raise ValueError("A possible DOI row must supply a dated source witness")
    for witness in witnesses:
        if not any(
            f["field"] == witness["field"]
            and f["bacdive_id"] == witness["bacdive_id"]
            and f["ref_pointer"] == witness["ref_pointer"]
            and witness["ref_id"] in f["ref_ids"]
            and any(t["source"].strip() == witness["token"] for t in f["tokens"])
            and any(matches_item(i, witness, row["doi"]) for i in f["items"])
            for f in fields
        ):
            raise ValueError(f"Missing dated source witness for {row['ordinal']}")
    by_record = {f["record_index"] for f in fields}
    field_type = (
        "multiple_owner"
        if len(by_record) > 1
        else "multiple_fields_one_owner"
        if len(fields) > 1
        else "unique_field"
    )
    all_complete = all(
        f["ref_ids"] and all(sum(i["id"] == ref for i in f["items"]) == 1 for ref in f["ref_ids"])
        for f in fields
    )
    all_same_work = all_complete and all(
        f["items"] and all(i["doi"] == row["doi"] for i in f["items"]) for f in fields
    )
    return {
        "class": field_type,
        "distinct_records": len(by_record),
        "distinct_fields": len(fields),
        "native_ref_id_values": sorted({n for f in fields for n in f["ref_ids"]}),
        "record_local_items": sorted({i["pointer"] for f in fields for i in f["items"]}),
        "work_dois": sorted({i["doi"] for f in fields for i in f["items"] if i["doi"]}),
        "all_field_ids_resolved_once": all_complete,
        "same_cited_work_for_all_claimants": all_same_work,
        "field_and_item_proven": all_same_work
        and len(fields) == 1
        and len(fields[0]["items"]) == 1,
        "total_tokens": sum(len(f["tokens"]) for f in fields),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["additions", "raw", "release", "producer", "disputes"]:
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    with args.additions.open(newline="") as stream:
        rows = [
            r
            for r in csv.DictReader(stream, delimiter="\t")
            if r["qualified_doi"] == "0"
            and (args.ordinal is None or int(r["ordinal"]) == args.ordinal)
        ]
    if not rows or len({r["ordinal"] for r in rows}) != len(rows):
        raise ValueError("Expected one possible DOI per selected original")
    release = {}
    producers = {}
    for row in rows:
        release[int(row["ordinal"])] = (row, row["row_sha256"])
        (source,) = json.loads(row["producer"])
        producers[source["ordinal"]] = (row, source["sha256"])
    physical = checked_rows(args.release, release)
    producer = checked_rows(args.producer, producers)
    if len(producer) != len(rows):
        raise ValueError("Expected distinct physical producer rows")
    subjects = {r["subject"] for r in rows}
    claims = collect_claims(args.raw, subjects)
    producer_claims(args.producer, claims)
    disputes = selected_disputes(args.disputes, subjects)
    report = []
    for row in rows:
        n = int(row["ordinal"])
        (p,) = json.loads(row["producer"])
        fields = claims[row["subject"]]
        dispute = disputes.get(row["subject"])
        report.append(
            {
                "ordinal": n,
                "occurrence_id": row["occurrence_id"],
                "subject": row["subject"],
                "target_taxid": row["taxid"],
                "dated_possible_doi": row["doi"],
                "release": physical[n],
                "producer": producer[p["ordinal"]],
                "fields": fields,
                "recorded_dispute": dispute,
                "parent_comparison": parent_comparison(row, fields, dispute),
                **bindings(row, fields),
            }
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
