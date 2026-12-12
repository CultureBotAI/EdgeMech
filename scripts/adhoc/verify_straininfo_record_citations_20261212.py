"""Trace BacDive's dataset citations to the native identifier and DataCite landing ID.

EdgeMech, 2026-12-12. Read frozen BacDive JSON, archived DataCite metadata,
the explicit-record work index and dated citation coverage. Write private JSON
for one positive control and the full dataset cohort. No registry access.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals, pointer, ref_key, references
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

REGISTRY = "datacite-straininfo-registrations-20261210/full-final.json.gz"
RICH = "datacite-straininfo-registrations-20261210/single-response.json"
BRIDGE = "bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz"
COVERAGE = "doi-census-coverage-777-journal-v10-20261212/verified/doi-case-coverage.tsv.gz"
PINS = {
    REGISTRY: "82a9e027466b6ca26210771a933ba78c39d8907622cb401ffaf2f7c7cb2fe447",
    RICH: "edc74383e42a884780e23397cf10a7c3e47dc80638da589fd7e5f467cb7c4d33",
    BRIDGE: "7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba",
    COVERAGE: "e699b807492b5b06050375f9d88efcf9181dd23d842720b984e93c18fff45ad3",
}
KEY = re.compile(r"10\.60712/si-id([1-9][0-9]*)\.([0-9]+)")
CONTROL = "10.60712/si-id1000.1"


def dict_items(value, path):
    if isinstance(value, list):
        for n, item in enumerate(value):
            require(isinstance(item, dict), f"Unexpected array entry under {path}")
            yield (*path, n), item
    elif value is not None:
        require(isinstance(value, dict), f"Unexpected scalar under {path}")
        yield path, value


def numbered_datasets(index, record):
    entries = defaultdict(list)
    datasets = []
    for path, ref in references(record).items():
        key = ref_key(ref.get("@id"))
        location = pointer(index, path)
        if key is not None:
            entries[key].append(location)
        value = ref.get("doi/url")
        if not isinstance(value, str):
            continue
        for literal, start, end, doi in doi_literals(value):
            if KEY.fullmatch(doi):
                datasets.append(
                    dict(
                        item=location,
                        ref_id=key,
                        title=ref.get("title"),
                        doi=doi,
                        literal=literal,
                        span=[start, end],
                    )
                )
    return entries, datasets


def source_links(index, record, entries):
    for path, link in dict_items(record.get("External links"), ("External links",)):
        for owner, field in dict_items(link.get("straininfo link"), (*path, "straininfo link")):
            raw_refs = field.get("@ref")
            ids = raw_refs if isinstance(raw_refs, list) else [raw_refs]
            bindings = [{"raw": value, "items": entries.get(ref_key(value), [])} for value in ids]
            yield dict(
                owner=pointer(index, owner),
                numeric_field=pointer(index, (*owner, "straininfo")),
                straininfo=field.get("straininfo"),
                bindings=bindings,
            )


def compare_native(index, record):
    entries, citations = numbered_datasets(index, record)
    links = list(source_links(index, record, entries))
    if not (citations or links):
        return None
    for citation in citations:
        suffix = KEY.fullmatch(citation["doi"])[1]
        matches = []
        for link in links:
            for binding in link["bindings"]:
                if citation["item"] in binding["items"]:
                    matches.append(
                        {
                            "owner": link["owner"],
                            "field": link["numeric_field"],
                            "raw_id": link["straininfo"],
                            "equal_numeric_id": ref_key(link["straininfo"]) == suffix,
                            "unique_numbered_item": len(binding["items"]) == 1,
                        }
                    )
        citation["owners"] = matches
    return {
        "index": index,
        "bacdive_id": record["General"]["BacDive-ID"],
        "links": links,
        "citations": citations,
    }


def tsv(root, path):
    data = gzip.decompress(checked_file(root / path, PINS[path]))
    return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")


def load_context(root, wanted):
    by_key = defaultdict(list)
    for row in tsv(root, BRIDGE):
        if row["doi"] in wanted:
            by_key[row["doi"]].append(row)
    coverage = {}
    for row in tsv(root, COVERAGE):
        key = row.pop("doi")
        if key in wanted:
            require(key not in coverage, "Duplicate coverage work")
            coverage[key] = {column: int(value) for column, value in row.items()}
    require(by_key.keys() == wanted == coverage.keys(), "Work index or citation coverage differs")
    return by_key, coverage


def rich_control(record, citation, document):
    data = document["data"]
    attrs = data["attributes"]
    expected = {
        ("BacDive ID", str(record["bacdive_id"])),
        ("StrainInfo ID", "SI-ID " + KEY.fullmatch(citation["doi"])[1]),
    }
    identifiers = {(v["identifierType"], v["identifier"]) for v in attrs["identifiers"]}
    alternate = {
        (v["alternateIdentifierType"], v["alternateIdentifier"])
        for v in attrs["alternateIdentifiers"]
    }
    require(
        data["id"] == attrs["doi"] == citation["doi"]
        and attrs["types"]["resourceTypeGeneral"] == "Dataset"
        and attrs["url"] == "https://straininfo.dsmz.de/strain/" + KEY.fullmatch(citation["doi"])[1]
        and expected <= identifiers
        and expected <= alternate,
        "Full DataCite identifier fields differ",
    )
    return {
        "title": attrs["titles"],
        "identifiers": attrs["identifiers"],
        "alternate_identifiers": attrs["alternateIdentifiers"],
        "url": attrs["url"],
    }


def assemble(root, raw, full):
    registry = json.loads(gzip.decompress(checked_file(root / REGISTRY, PINS[REGISTRY])))[
        "registrations"
    ]
    rich = json.loads(checked_file(root / RICH, PINS[RICH]))
    wanted = set(registry) if full else {CONTROL}
    context, coverage = load_context(root, wanted)
    seen = Counter()
    result = []
    for index, record in iter_records(raw):
        if not full and record["General"]["BacDive-ID"] != 144235:
            continue
        row = compare_native(index, record)
        if row is None:
            continue
        for citation in row["citations"]:
            key = citation["doi"]
            require(
                key in wanted, "Native StrainInfo citation outside the expected registry cohort"
            )
            seen[key] += 1
            registered = registry[key]
            landing = "https://straininfo.dsmz.de/strain/" + KEY.fullmatch(key)[1]
            require(
                registered["registered_url"] == landing
                and registered["resource_type_general"] == "Dataset",
                "Registered type or landing URL differs",
            )
            named_record = [
                v
                for v in context[key]
                if (int(v["raw_record_index"]), int(v["bacdive_id"])) == (index, row["bacdive_id"])
            ]
            require(
                len(context[key]) == len(named_record) == 1
                and named_record[0]["source_roles"] == "reference_doi",
                "Explicit record bridge disagrees with the numbered item",
            )
            citation.update(
                registry_url=landing,
                eligible_record_context=int(named_record[0]["eligible_originals"]),
                first_eligible=int(named_record[0]["first_ordinal"]),
                coverage=coverage[key],
            )
            if key == CONTROL:
                citation["full_registry_control"] = rich_control(row, citation, rich)
        result.append(row)
    require(
        set(seen) == wanted and all(n == 1 for n in seen.values()),
        "Expected one native item per dataset",
    )
    return result


def summary(rows):
    citations = [c for row in rows for c in row["citations"]]
    links = [link["owner"] for row in rows for link in row["links"]]
    require(len(set(links)) == len(links), "Duplicate native owner path")
    matched = Counter()
    qualified = 0
    for citation in citations:
        owners = citation["owners"]
        if len(owners) == 1 and owners[0]["equal_numeric_id"] and owners[0]["unique_numbered_item"]:
            qualified += 1
            matched[owners[0]["owner"]] += 1
    case_columns = (
        "authored_any_saved_link",
        "historical_only_any_saved_link",
        "reported_only_any_saved_link",
    )
    return {
        "records": len(rows),
        "dataset_items": len(citations),
        "distinct_dataset_keys": len({c["doi"] for c in citations}),
        "distinct_numbered_titles": len({c["title"] for c in citations}),
        "native_links": len(links),
        "items_with_unique_matching_native_identifier": qualified,
        "links_by_count_of_uniquely_matching_items": dict(Counter(matched[link] for link in links)),
        "records_by_dataset_count": dict(Counter(len(row["citations"]) for row in rows)),
        "eligible_dataset_original_pairs": sum(c["eligible_record_context"] for c in citations),
        "case_associated_datasets": sum(
            any(c["coverage"][col] for col in case_columns) for c in citations
        ),
        "case_dataset_pairs_by_role": {
            col: sum(c["coverage"][col] for c in citations) for col in case_columns
        },
        "authored_direct_literal_bindings": sum(
            c["coverage"]["direct_field_literal"] for c in citations
        ),
    }


def run(root, raw, output, previous_sha):
    full = previous_sha is not None
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    pins = dict(PINS, raw=RAW_SHA)
    if full:
        saved = protected(output / "pilot.json")
        require(digest(saved) == previous_sha, "Control digest differs")
        control_data = json.loads(saved)
        (record,) = control_data["rows"]
        require(
            control_data["inputs"] == pins
            and record["bacdive_id"] == 144235
            and [c["doi"] for c in record["citations"]] == [CONTROL],
            "Saved control has different source inputs or identifiers",
        )
    rows = assemble(root, raw, full)
    positives = [r for r in rows if any(c["doi"] == CONTROL for c in r["citations"])]
    require(len(positives) == 1, "Expected one control record")
    (control,) = [c for c in positives[0]["citations"] if c["doi"] == CONTROL]
    owners = control["owners"]
    require(
        len(owners) == 1
        and owners[0]["equal_numeric_id"]
        and owners[0]["unique_numbered_item"]
        and control["eligible_record_context"] > 0,
        "Control field or physical context differs",
    )
    pilot = encode({"inputs": pins, "rows": positives})
    if not full:
        publish(output / "pilot.json", pilot, allow_identical=True)
        return
    require(saved == pilot, "Full lookup changed the pinned pilot")
    data = packed(encode({"inputs": pins, "rows": rows}), 6)
    publish(output / "full.json.gz", data, allow_identical=True)
    publish(
        output / "summary.json",
        encode(dict(summary(rows), full_sha256=digest(data))),
        allow_identical=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "raw", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--verified-pilot-sha256")
    args = parser.parse_args()
    run(args.root, args.raw, args.output, args.verified_pilot_sha256)
