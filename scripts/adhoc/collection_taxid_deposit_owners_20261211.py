"""Attach #788 deposit-field evidence to individual #794 claimants for the #865 successor, 2026-12-11."""

from collections import defaultdict, deque

from bacdive_same_item_pmids_20261209 import pmid_fields
from trace_bacdive_deposit_producer_encoding_20261210 import historical_target
from verify_bacdive_doi_catalog_20261209 import reference_id, require


def add_encoding_witnesses(records, rows):
    """Register exact #788 replays alongside the original token projections."""
    for row in rows:
        matches = row["matches"]
        if not matches:
            continue
        index = matches[0]["record_index"]
        field = f"/{index}/External links/culture collection no."
        record = records.get(str(index))
        require(
            record is not None and record["bacdive_id"] == row["bacdive_id"],
            "Encoding claimant mismatch",
        )
        positions = set()
        for source in matches:
            position = source["comma_token_index"]
            require(
                source["record_index"] == index
                and source["field"] == field
                and type(position) is int
                and position >= 0
                and position not in positions
                and historical_target(source["original_token"]) == row["target"],
                "Encoding token, position, field or target mismatch",
            )
            positions.add(position)
        group = row["field_references"]
        require(
            group is not None and group["locator"] in (None, field.rsplit("/", 1)[0] + "/@ref"),
            "Encoding reference belongs to another field",
        )
        require(
            field not in record["fields"] or record["fields"][field] == group,
            "Literal and encoded field reference projections disagree",
        )
        witnesses = record.setdefault("encoding_witnesses", {})
        require(
            row["target"] not in witnesses or witnesses[row["target"]] == row,
            "Duplicate encoding witness",
        )
        witnesses[row["target"]] = row


def deposit_field(record, index, subject, field, token, witness, position):
    """Resolve only the exact collection field and accession token in this source record."""
    require(field.startswith(f"/{index}/"), "Deposit field belongs to another raw record")
    match = {"field": field, "token": token, "items": [], "ref_pointer": None}
    if record is None:
        return dict(match, status="unmeasured_record"), set(), set()
    if position is not None:
        match["encoding_witness"] = {
            **{k: witness[k] for k in ("ordinal", "occurrence_id", "row_sha256", "producer_lines")},
            "source_tokens": [position],
        }
        group = witness["field_references"]
    elif [field, token] in record["tokens"].get(subject, []):
        group = record["fields"][field]
    else:
        return dict(match, status="unmeasured_token"), set(), set()
    ref_pointer = group["locator"]
    require(
        ref_pointer in (None, field.rsplit("/", 1)[0] + "/@ref"),
        "Different deposit reference owner",
    )
    identifiers = [reference_id(raw) for raw in group["ids"]]
    if group["status"] != "invalid_reference_id":
        require(
            identifiers == [item["id"] for item in group["items"]],
            "Different deposit reference IDs",
        )
    if group["status"] == "unique_reference_items":
        require(
            bool(identifiers)
            and ref_pointer is not None
            and len(identifiers) == len(set(identifiers))
            and all(len(item["candidates"]) == 1 for item in group["items"]),
            "Inconsistent unique reference",
        )

    dois, pmids = set(), set()
    for binding in group["items"]:
        for candidate in binding["candidates"]:
            entry = candidate["item"]
            prefix = f"/{index}/Reference"
            require(
                entry == prefix
                or (entry.startswith(prefix + "/") and entry[len(prefix) + 1 :].isdigit()),
                "Different deposit reference item",
            )
            for pointer, doi in candidate["typed_doi"]:
                require(
                    pointer.startswith(entry + "/"), "DOI does not belong to this reference item"
                )
                dois.add(doi)
            valid, _ = pmid_fields(candidate["supplied_pmid"], entry)
            pmids.update(valid)
    return (
        dict(
            match,
            status=group["status"],
            ref_pointer=ref_pointer,
            raw_ids=group["ids"],
            items=group["items"],
        ),
        dois,
        pmids,
    )


def deposit_owners(row, records):
    """Return scoped evidence per claimant, preserving possible items and unmeasured fields."""
    results = []
    for owner in row["owners"]:
        index = owner["index"]
        record = records.get(str(index))
        require(
            record is None or record["bacdive_id"] == owner["bacdive_id"],
            "BacDive claimant ID mismatch",
        )
        matches, dois, pmids = [], set(), set()
        witness = (record or {}).get("encoding_witnesses", {}).get(row["subject"])
        positions = defaultdict(deque)
        if witness:
            for source in sorted(witness["matches"], key=lambda s: s["comma_token_index"]):
                positions[source["field"], source["original_token"].strip()].append(source)
        for field, token in owner["matches"]:
            remaining = positions.get((field, token))
            position = remaining.popleft() if remaining else None
            match, field_dois, field_pmids = deposit_field(
                record, index, row["subject"], field, token, witness, position
            )
            matches.append(match)
            dois.update(field_dois)
            pmids.update(field_pmids)
        one = bool(row["qualified_single_owner"] and len(row["owners"]) == 1 and len(matches) == 1)
        if witness:
            require(not any(positions.values()), "Unmatched encoded field/token position")
            one = one and len(witness["matches"]) == 1
        statuses = {m["status"] for m in matches}
        if not statuses or statuses <= {"unmeasured_record", "unmeasured_token"}:
            resolution = "unmeasured"
        elif one and statuses <= {"unique_reference_items", "no_reference_id"}:
            resolution = "complete"
        else:
            resolution = "partial"
        qualified = one and statuses == {"unique_reference_items"}
        results.append(
            dict(
                index=index,
                bacdive_id=owner["bacdive_id"],
                matches=matches,
                resolution=resolution,
                strict_doi=sorted(dois) if qualified else [],
                strict_pmid=sorted(pmids) if qualified else [],
                possible_doi=sorted(dois),
                possible_pmid=sorted(pmids),
            )
        )
    return results
