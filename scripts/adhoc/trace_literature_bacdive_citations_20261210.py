"""Join the frozen September literature cohort to BacDive citation context (2026-12-10).

Read the pinned source audit, native CSV, raw BacDive, citation catalog and prior
strain decisions. Write one private physical canary or its complete cohort.
"""

import argparse
import base64
import csv
import gzip
import io
import json
import os
import re
import stat
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from authored_microbedecoder_record_citations_20261210 import (
    ASSEMBLIES,
    CSV_SHA,
    NATIVE,
    POLICY,
    prior_evidence,
    select_owner,
)
from bacdive_occurrence_doi_identities_20261210 import (
    TYPED_ROLES,
    citation_identity,
    load_identities,
)
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import (
    CATALOG,
    RAW,
    checked,
    digest,
    open_lookup,
    record_citations,
)
from replay_authored_bacdive_citations_20261210 import encoded, prepare_output_directory
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

PHYSICAL = "d31f562aca4f2ab0b2fd6b86e0a205b4dabb388b8c8c1e9d89c5469cbd142086"
LOCATORS = "b510f484e79f6930c91eea9d8b9629690625911ea82462512d58f058ca36c06e"
PILOT = 8102605
SOURCE = "infores:microbedecoder-literature"


def verify_saved_pilot(path, expected):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != 0o600
            or stream.read() != expected
        ):
            raise ValueError("Pilot must be a private copy of the replayed source")
        after = path.lstat()
        if not os.path.samestat(info, after) or after.st_mode != info.st_mode:
            raise ValueError("Pilot changed during readback")


def selected_csv(path, wanted):
    with zipfile.ZipFile(path) as archive:
        if archive.namelist().count("database.csv") != 1:
            raise ValueError("Native CSV member is ambiguous")
        data = archive.read("database.csv")
    if digest(data) != CSV_SHA:
        raise ValueError("Native CSV identity differs")
    with io.TextIOWrapper(
        io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline=""
    ) as stream:
        reader = csv.DictReader(stream)
        records = {n: row for n, row in enumerate(reader, 1) if n in wanted}
    if records.keys() != wanted:
        raise ValueError("Native record number outside CSV")
    return records


def tokens(value, separator):
    return {p.strip() for p in (value or "").split(separator) if p.strip() not in {"", "NA"}}


def field_matches(row, record, index):
    raw_fields = [(p, v, "deposit") for p, v, _ in raw_accessions(record, index)]
    raw_fields += [
        (p + "/strain designation", o["strain designation"], "designation")
        for p, o in nested_entries(record, "Name and taxonomic classification", f"/{index}")
        if isinstance(o.get("strain designation"), str)
    ]
    out = {}
    for col in ("Strain", "Literature_Strain"):
        common = []
        identifiers = tokens(row[col], ";")
        for pointer, value, role in raw_fields:
            shared = sorted(identifiers & tokens(value, ","))
            if shared:
                common.append(dict(pointer=pointer, role=role, exact_tokens=shared))
        out[col] = common
    return out


def collection(token):
    match = re.fullmatch(r"([A-Z][A-Z0-9-]*) +(?=[A-Za-z0-9.-]*\d)[A-Za-z0-9.-]+", token)
    return match[1] if match else None


def scan_deposits(stream, native, selected_indices):
    """Compare literal native Strain tokens with every frozen raw collection field."""
    wanted = set().union(
        *(
            tokens(row[col], ";")
            for row in native.values()
            for col in ("Strain", "Literature_Strain")
        )
    )
    matches = defaultdict(list)
    selected = {}
    for i, record in stream:
        if i in selected_indices:
            selected[i] = record
        registered = set()
        for pointer, value, _ in raw_accessions(record, i):
            for token in wanted & tokens(value, ","):
                matches[token].append(
                    dict(raw_index=i, bacdive_id=record["General"]["BacDive-ID"], pointer=pointer)
                )
                if collection(token):
                    registered.add(collection(token))
        if len(registered) >= 2:
            selected[i] = record
    if not selected_indices.issubset(selected):
        raise ValueError("Selected raw record is absent")
    return selected, matches


def deposit_candidates(source, dictionary, column="Strain"):
    found = {
        token: dictionary[token]
        for token in sorted(tokens(source[column], ";"))
        if token in dictionary
    }
    by_token = [{w["raw_index"] for w in hits} for hits in found.values()]
    common = sorted(set.intersection(*by_token)) if found else []
    return dict(exact_token_matches=found, raw_indices_matching_all_found_tokens=common)


def corroborate_missing_id(source, lookup, raw, policy_rows, number):
    """An absent ID needs two separately unique banks and exact central species identity."""
    found = {
        token: matches
        for token, matches in lookup["exact_token_matches"].items()
        if collection(token)
    }
    banks = {collection(token) for token in found}
    candidates = {hit["raw_index"] for hits in found.values() for hit in hits}
    if len(banks) < 2 or len(candidates) != 1 or number in policy_rows:
        return None
    (i,) = candidates
    central = f"{source['Genus']} {source['Species']}"
    literature = f"{source['Literature_Genus']} {source['Literature_Species']}"
    pointers = [
        p + "/species"
        for p, r in nested_entries(raw[i], "Name and taxonomic classification", f"/{i}")
        if r.get("species") == central
    ]
    names = {
        r["species"]
        for _, r in nested_entries(raw[i], "Name and taxonomic classification", f"/{i}")
        if isinstance(r.get("species"), str) and r["species"]
    }
    if names != {central} or not pointers:
        return None
    return dict(
        owner_disposition="two_exact_collections_and_native_species",
        owner_raw_index=i,
        owner_bacdive_id=raw[i]["General"]["BacDive-ID"],
        exact_species_pointers=pointers,
        native_literature_species_matches_central=literature == central,
    )


def raw_value(record, index, pointer):
    prefix = f"/{index}/"
    if not pointer.startswith(prefix):
        raise ValueError("Citation pointer belongs to another raw record")
    value = record
    for key in pointer[len(prefix) :].split("/"):
        key = key.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def citations(reader, raw, index, identities):
    bid = raw["General"]["BacDive-ID"]
    result = record_citations(reader.db, index, reader.malformed.get((index, bid), []))
    for mention in result["doi_occurrences"]:
        value = raw_value(raw, index, mention["pointer"])
        start, end = mention["character_span"]
        literal = value[start:end]
        if not 0 <= start < end <= len(value):
            raise ValueError("DOI span outside raw field")
        if "raw_doi" in mention:
            if literal != mention["raw_doi"]:
                raise ValueError("Raw DOI span changed")
        elif digest(literal.encode()) != mention["unverified_token_sha256"]:
            raise ValueError("Untyped candidate span changed")
        if mention["role"] in TYPED_ROLES:
            mention["identity"] = citation_identity(bid, mention, *identities)
        if mention["role"] == "record_doi":
            mention["citation_scope"] = "bacdive_record_version"
    for lead in result["malformed_source_doi_leads"]:
        if raw_value(raw, index, lead["pointer"]) != lead["raw_value"]:
            raise ValueError("Malformed field differs from catalog witness")
    return {"bacdive_id": bid, "raw_index": index, **result}


def paper_roles(root):
    locator = json.loads(checked(root / "literature-463-pmc-locators-20261210/full.json", LOCATORS))
    roles = {}
    for entry in locator["rows"]:
        for role, ordinals in entry["occurrences_by_role"].items():
            for n in ordinals:
                roles.setdefault(n, {}).setdefault(role, []).append(entry["doi"])
    return roles


def validate_original(reader, prior, row):
    number = prior["ordinal"]
    found = reader.lookup(number, prior["occurrence_id"])
    if found["row_sha256"] != prior["row_sha256"] or found["scope_disposition"] != "eligible":
        raise ValueError("Eligible September occurrence identity differs")
    i = bisect_left(reader.ends, number)
    source = reader.shard(i)[0]["source_row"][
        number - reader.census["partitions"][i]["first_row"]
    ].as_py()
    fields = dict(
        zip(
            reader.census["source"]["header"],
            source.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )
    match = NATIVE.fullmatch(fields["source_record"])
    col = prior["source_column"]
    text = row["Literature_Citation"].encode("utf-8", "surrogateescape")
    if (
        not match
        or int(match[1]) != prior["native_record"]
        or fields["primary_knowledge_source"] != SOURCE
        or fields["source_column"] != col
        or base64.b64decode(fields["source_citation_base64"], validate=True) != text
        or digest(text) != prior["native_citation_sha256"]
        or digest(row[col].encode("utf-8", "surrogateescape")) != prior["native_value_sha256"]
    ):
        raise ValueError("Released literature field differs from the authenticated native source")
    return found["record_resolution"]


def owners(reader, selected, reviewed, held, assembly):
    results = {}
    for number, row in selected.items():
        cell = row["BacDive_ID"]
        bid = int(cell) if re.fullmatch(r"[1-9][0-9]*", cell) else None
        indices = (
            []
            if bid is None
            else [
                i
                for (i,) in reader.db.execute(
                    "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index",
                    (bid,),
                )
            ]
        )
        witness = reviewed.get(number)
        if bid is None:
            state, selected_indices, evidence = "absent_or_unparsed_native_id", [], None
        else:
            state, selected_indices, evidence = select_owner(number, bid, indices, reviewed, held)
        table = assembly.get(number)
        if table and (table["bacdive_id"], table["raw_record_indices"]) != (bid, indices):
            raise ValueError("Previously enrolled assembly source and native cell disagree")
        if len(selected_indices) > 1:
            raise ValueError("Unexpected multiple selected owners")
        index = selected_indices[0] if selected_indices else None
        expected = (
            witness["strain_link_review"]["corrected_bacdive_id"]
            if state == "reviewed_strain_correction"
            else bid
        )
        results[number] = dict(
            reported_cell=cell,
            reported_raw_indices=indices,
            owner_disposition=state,
            owner_raw_index=index,
            owner_bacdive_id=expected if index is not None else None,
            prior_identity_ordinal=evidence,
            assembly_overlay_ordinal=table["ordinal"] if table else None,
        )
    return results


def summarize(rows, owners_by_number, records):
    spans = Counter()
    distinct = {}
    acquisition = set()
    dataset = set()
    for record in records.values():
        for mention in record["doi_occurrences"]:
            role = mention["role"]
            spans[role] += 1
            if role in TYPED_ROLES | {"record_doi"}:
                distinct.setdefault(role, set()).add(mention["normalized_doi"])
            meta = mention.get("identity", {})
            if "acquisition_doi" in meta:
                acquisition.add(meta["acquisition_doi"])
            if "dataset_doi" in meta:
                dataset.add(meta["dataset_doi"])
    return dict(
        originals=len(rows),
        native_records=len(owners_by_number),
        citation_records=len(records),
        originals_by_owner_route=dict(
            Counter(owners_by_number[r["native_record"]]["owner_disposition"] for r in rows)
        ),
        owners_by_disposition=dict(
            Counter(o["owner_disposition"] for o in owners_by_number.values())
        ),
        native_rows_with_exact_deposit=sum(
            any(x["role"] == "deposit" for x in o.get("identity_matches", {}).get("Strain", []))
            for o in owners_by_number.values()
        ),
        originals_with_owner=sum(
            owners_by_number[r["native_record"]]["owner_raw_index"] is not None for r in rows
        ),
        original_primary_key_same_record_matches=sum(
            bool(r["paper_doi_on_strain_record"]) for r in rows
        ),
        original_paper_matches_by_source_role=dict(
            Counter(
                role
                for row in rows
                for role in {m["paper_role"] for m in row["paper_doi_on_strain_record"]}
            )
        ),
        native_rows_without_reported_id_with_raw_deposit_candidates=sum(
            o["reported_cell"] in {"", "NA"} and bool(o["deposit_lookup"]["exact_token_matches"])
            for o in owners_by_number.values()
        ),
        distinct_literal_citation_keys=len(
            set().union(*(distinct.get(k, set()) for k in TYPED_ROLES))
        ),
        distinct_acquisition_keys=len(acquisition),
        distinct_straininfo_dataset_keys=len(dataset),
        originals_in_prior_assembly_population=sum(r["in_prior_assembly_population"] for r in rows),
        originals_in_191=sum(r["authored_191"] for r in rows),
        originals_in_488=sum(r["historical_488"] for r in rows),
        raw_spans_by_role=dict(spans),
        distinct_raw_keys_by_role={k: len(v) for k, v in distinct.items()},
        malformed_source_fields=sum(len(v["malformed_source_doi_leads"]) for v in records.values()),
    )


def execute(args):
    root = args.root
    original = json.loads(
        checked(root / "literature-463-citation-audit-20261210/full-qualified.json", PHYSICAL)
    )
    cohort = {r["ordinal"]: r for r in original["rows"]}
    roles = paper_roles(root)
    if len(cohort) != 463 or len(original["rows"]) != 463 or roles.keys() != cohort.keys():
        raise ValueError("Citation roles or physical original enrollment changed")
    policy = json.loads(checked(args.policy, POLICY))
    if policy["source_sha256"] != CSV_SHA:
        raise ValueError("Policy binds another CSV")
    held = {
        (d["ordinal"], int(d["bacdive_id"]))
        for d in policy["decisions"]
        if d["disposition"] == "quarantine_contradicted_record_join"
    }
    corrected = prior_evidence(root)
    assembly_report = json.loads(
        gzip.decompress(checked(root / "rosenbergiella-16880055/full-v4.json.gz", ASSEMBLIES))
    )
    assembly = {r["native_row"]: r for r in assembly_report["release_occurrences"]}
    previous_ordinals = {r["ordinal"] for r in assembly_report["release_occurrences"]}
    previous_ids = {r["occurrence_id"] for r in assembly_report["release_occurrences"]}
    identities = load_identities(
        root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
        root / "bacdive-nlm-deleted-pmids-20261210/full-700.json",
    )
    if bool(args.verified_pilot) != bool(args.verified_deposit_pilot):
        raise ValueError("The complete run requires both saved canaries")
    ordinals = sorted(cohort) if args.verified_pilot else [args.ordinal or PILOT]
    if args.ordinal is not None and (args.verified_pilot or args.ordinal not in cohort):
        raise ValueError("One-original selector must name a cohort original for a single run")
    native = selected_csv(args.native_zip, {cohort[n]["native_record"] for n in ordinals})
    if args.verified_pilot and len(native) != 85:
        raise ValueError("Unexpected native row population")
    with open_lookup(
        args.census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        owners_by_number = owners(reader, native, corrected, held, assembly)
        indices = {
            o["owner_raw_index"]
            for o in owners_by_number.values()
            if o["owner_raw_index"] is not None
        }
        raw, deposit_index = scan_deposits(iter_records(args.raw_bacdive), native, indices)
        records = {}
        policy_rows = {n for n, _ in held} | set(corrected)
        for number, owner in owners_by_number.items():
            owner["deposit_lookup"] = deposit_candidates(native[number], deposit_index)
            owner["literature_strain_deposit_lookup"] = deposit_candidates(
                native[number], deposit_index, "Literature_Strain"
            )
            if owner["reported_cell"] in {"", "NA"} and owner["owner_raw_index"] is None:
                derived = corroborate_missing_id(
                    native[number], owner["deposit_lookup"], raw, policy_rows, number
                )
                if derived:
                    owner.update(derived)
            i = owner["owner_raw_index"]
            if i is None:
                continue
            if i not in records:
                records[i] = citations(reader, raw[i], i, identities)
            if records[i]["bacdive_id"] != owner["owner_bacdive_id"]:
                raise ValueError("Resolved native identity differs from raw record")
            matches = field_matches(native[number], raw[i], i)
            prior = assembly.get(number)
            if prior and prior["raw_record_indices"] == [i]:
                observed = sorted(
                    {
                        t
                        for m in matches["Strain"]
                        if m["role"] == "deposit"
                        for t in m["exact_tokens"]
                    }
                )
                if observed != prior["strain_context"]["shared_deposit_tokens"]:
                    raise ValueError("Exact deposit overlap differs from earlier source")
            owner["identity_matches"] = matches
        rows = []
        for n in ordinals:
            p = cohort[n]
            number = p["native_record"]
            if (n in previous_ordinals) != (p["occurrence_id"] in previous_ids):
                raise ValueError("Assembly overlap differs by ordinal and occurrence ID")
            state = validate_original(reader, p, native[number])
            idx = owners_by_number[number]["owner_raw_index"]
            mentions = records.get(idx, {}).get("doi_occurrences", [])
            hits = [
                dict(
                    doi=m["normalized_doi"],
                    pointer=m["pointer"],
                    role=m["role"],
                    paper_role=paper_role,
                )
                for m in mentions
                if m["role"] in TYPED_ROLES
                for paper_role, keys in roles[n].items()
                if paper_role != "historical_correction_notice" and m["normalized_doi"] in keys
            ]
            rows.append(
                dict(
                    ordinal=n,
                    occurrence_id=p["occurrence_id"],
                    row_sha256=p["row_sha256"],
                    historical_488=p["historical_488"],
                    authored_191=p["authored_191"],
                    in_prior_assembly_population=n in previous_ordinals,
                    native_record=number,
                    source_column=p["source_column"],
                    native_value_sha256=p["native_value_sha256"],
                    native_citation_sha256=p["native_citation_sha256"],
                    producer_rows=p["producer_rows"],
                    release_direct_locator=state,
                    paper_keys_by_role=roles[n],
                    paper_doi_on_strain_record=hits,
                )
            )

    def report(selected):
        own = {r["native_record"]: owners_by_number[r["native_record"]] for r in selected}
        rec = {
            o["owner_raw_index"]: records[o["owner_raw_index"]]
            for o in own.values()
            if o["owner_raw_index"] is not None
        }
        return dict(
            rows=selected,
            native_rows=own,
            bacdive_records=rec,
            summary=summarize(selected, own, rec),
            provenance=dict(
                physical=PHYSICAL,
                citation_roles=LOCATORS,
                csv=CSV_SHA,
                raw_bacdive=RAW,
                catalog=CATALOG,
                assembly_overlay=ASSEMBLIES,
                policy=POLICY,
            ),
            evidence_scope="BacDive strain-record citations; correspondence to a MicrobeDecoder literature observation is unassessed.",
            scientific_credit=0,
            production_credit=0,
        )

    result = report(rows)
    if args.verified_pilot:
        first = report([next(r for r in rows if r["ordinal"] == PILOT)])
        verify_saved_pilot(args.verified_pilot, encoded(first))
        result["pilot_sha256"] = digest(encoded(first))
        positive = next(
            r
            for r in rows
            if owners_by_number[r["native_record"]]["owner_disposition"]
            == "two_exact_collections_and_native_species"
        )
        alternate = encoded(report([positive]))
        verify_saved_pilot(args.verified_deposit_pilot, alternate)
        result["deposit_pilot_sha256"] = digest(alternate)
    prepare_output_directory(args.out.parent)
    publish(args.out, encoded(result), allow_identical=True)
    print(digest(encoded(result)), len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "native-zip", "raw-bacdive", "census", "policy", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--verified-deposit-pilot", type=Path)
    parser.add_argument("--ordinal", type=int)
    execute(parser.parse_args())
