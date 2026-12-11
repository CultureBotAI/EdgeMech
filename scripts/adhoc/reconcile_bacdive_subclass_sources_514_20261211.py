"""Join retained citation roles for the 514 September subclass residuals, 2026-12-11.

Inputs are the pinned catalogue and taxonomic source maps and two physical
reader outputs. Emit a private, occurrence-keyed source map after one saved pilot.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import ijson
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from verify_bacdive_med_completeness_20261210 import require

CONTROL = 2906448
PREDICATE = "biolink:subclass_of"
RESIDUAL = "bacdive-source-residuals-through-898-20261211/RESIDUAL.tsv"
PRIOR = {
    "bacdive-lpsn-strain-sources-20261211/full.json.gz": 62096,
    "bacdive-direct-taxid-citations-20261211/verified/full.json.gz": 99381,
    "bacdive-collection-taxid-citations-20261211/verified-872/full.json.gz": 151558,
}
CAT = "bacdive-catalogue-category-sources-20261211/final"
FIVE = "bacdive-inferred-genus-sources-20261211/operator"
SIX = "bacdive-residual-taxonomy-514-20261211/six"
PINS = {
    RESIDUAL: "a3621dd5743c2d0cd589c324e339f7668712fb327e06c9e1a363ef52745b16dc",
    "bacdive-lpsn-strain-sources-20261211/full.json.gz": "222aa11ba2c4330f31c390e169cd8df73a18c9fe7aa015aeacd517f564616bb4",
    "bacdive-direct-taxid-citations-20261211/verified/full.json.gz": "57fa5efece3b6f090c56e28cca92ed21d0be88fe99dc0be255b28100f2932418",
    "bacdive-collection-taxid-citations-20261211/verified-872/full.json.gz": "70140d82dd4ab1d552ae4470d420fce113f9feba040c5578cb6b63e3593a4edb",
    "catalogue-pilot.json.gz": "5d47391807ec0dad729208fd59e3a04637a49e7ff5f2de5dd26beac6bd55a975",
    "physical-pilot.json": "85cda8c5ce88abf442e502fac0f9bdfab672fb0915b135d653fa6ab46ca1a80c",
    "physical-514.json": "14ba549056045ffbe71c6632dcf5ee6e2dbabd5d18e034b70d5732964e5c7130",
    f"{CAT}/full.json.gz": "6aba382a073073335612ddb5abafbbf642d376a4be36ec2c20a14320995db19b",
    f"{FIVE}/native-five.jsonl": "754e498e79f0c26b5332f05e3f9de4b1364b014ce451a72af2ea07328aa1ebd2",
    f"{FIVE}/physical-five.jsonl": "d2eda6325c15c26ff923cc8e0a8b03a31ec29cc972fa37134d8eaa5b81e98db9",
    f"{FIVE}/producer-five.txt": "93abecbd812bf2dd19d5a502497b09d368c7bc698af4eb0512494e36d856c703",
    f"{SIX}/occurrences.jsonl": "94eff5b997b5aa633d7fdbe85150f6dece748edf8fc4a533b28fd1587f46cdb1",
    f"{SIX}/raw-projections.jsonl": "cf26e575d98b46bbb5e606ea71155db56ce6ff7b70a48f1367cfcba8d94d127c",
    f"{SIX}/native-taxonomy.jsonl": "34657369644b2c177823b639ffaccbb472bdb1805ac4f8f8b2d13b12b7c218ac",
}


def read(root, key):
    return checked(root / key, PINS[key])


def json_lines(root, key):
    return [json.loads(line) for line in read(root, key).splitlines()]


def identity(row):
    return {k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256")}


def catalogue_rows(content):
    for entry in json.loads(gzip.decompress(content))["rows"]:
        (owner,) = entry["catalogue_owners"]
        (producer,) = entry["producer_witnesses"]
        require(
            not entry["release_publications"]
            and not owner["item_citations"]
            and not owner["enclosing_kit_citations"],
            "Catalogue citation scope differs",
        )
        yield dict(
            identity(entry),
            family="catalogue_class_declaration",
            producer_physical_line_and_sha256=producer,
            source_pointers=[
                owner[k] for k in ("kit_name_pointer", "item_name_pointer", "eligible_type_pointer")
            ],
            release_publication_role="empty",
            citation_scope="item_and_enclosing_kit",
            field_publication_identifiers=[],
            catalogue_reference=None,
            record_version_doi=None,
        )


def taxonomy_source(index, ref_id, entry, version):
    require(str(entry["@id"]) == str(ref_id), "Different classification reference")
    url = entry["doi/url"]
    require(
        urlsplit(url).hostname in {"www.dsmz.de", "jcm.brc.riken.jp"}
        and version.lower().startswith("10.13145/bacdive"),
        "Unexpected reference or version role",
    )
    return dict(
        source_pointers=[
            f"/{index}/Name and taxonomic classification/full scientific name",
            f"/{index}/Name and taxonomic classification/@ref",
        ],
        catalogue_reference=dict(
            pointer=f"/{index}/Reference/0", local_reference_id=entry["@id"], url=url
        ),
        record_version_doi=version,
        release_publication_role="bacdive_record_url",
        citation_scope="immediate_classification_field_reference",
        field_publication_identifiers=[],
    )


def genus_rows(root):
    native = {r["bacdive_id"]: r for r in json_lines(root, f"{FIVE}/native-five.jsonl")}
    producer = {}
    for line in read(root, f"{FIVE}/producer-five.txt").splitlines(keepends=True):
        number, _, raw = line.partition(b":")
        subject = raw.split(b"\t", 1)[0].decode()
        require(subject not in producer, "Repeated producer subject")
        producer[subject] = [int(number), digest(raw)]
    for row in json_lines(root, f"{FIVE}/physical-five.jsonl"):
        raw = row["source_row"]
        require(
            digest(raw.encode()) == row["row_sha256"] == row["fresh_sha256"],
            "Released genus row differs",
        )
        subject, predicate, _, relation, source = raw.split("\t", 5)[:5]
        require(
            (predicate, relation, source)
            == (PREDICATE, "kgmicrobe:inferred_subClassOf", "infores:bacdive"),
            "Genus original outside predicate scope",
        )
        record = native[int(subject.removeprefix("kgmicrobe.strain:bacdive_"))]
        reference = record["references"][0]
        require(
            sum(ref["@id"] == record["classification_ref"] for ref in record["references"]) == 1
            and not any("pmid" in k.lower() for k in reference),
            "Genus reference scope differs",
        )
        yield dict(
            identity(row),
            family="inferred_genus",
            producer_physical_line_and_sha256=producer[subject],
            **taxonomy_source(
                record["zero_based_record_index"],
                record["classification_ref"],
                reference,
                record["record_doi"],
            ),
        )


def higher_taxon_rows(root):
    native = {
        tuple(path): value for path, value in json_lines(root, f"{SIX}/native-taxonomy.jsonl")
    }
    records = {r["record_index"]: r for r in json_lines(root, f"{SIX}/raw-projections.jsonl")}
    for row in json_lines(root, f"{SIX}/occurrences.jsonl"):
        require(
            (row["predicate"], row["relation"], row["source"])
            == (PREDICATE, "kgmicrobe:inferred_subClassOf", "infores:bacdive"),
            "Taxonomy original outside predicate scope",
        )
        (index,) = row["raw_record_indices"]
        record = records[index]
        (group,) = record["classification"]
        (link,) = group["links"]
        (ref,) = link["entries"]
        (version,) = record["record_doi_inventory"]
        (producer,) = row["producer"]
        require(
            link["resolution"] == "unique"
            and not ref["pmids"]
            and not ref["doi_indices"]
            and ref["pointer"] == f"/{index}/Reference/0"
            and version["role"] == "record_doi"
            and row["bacdive_id"] == record["bacdive_id"]
            and (index, "Name and taxonomic classification", "full scientific name") in native,
            "Higher-taxon reference scope differs",
        )
        entry = {k: native[index, "Reference", 0, k] for k in ("@id", "doi/url")}
        record_source = taxonomy_source(index, link["reference_id"], entry, version["doi"])
        require(native[index, "General", "doi"] == version["doi"], "Record version differs")
        yield dict(
            ordinal=row["ordinal"],
            occurrence_id=row["occurrence_id"],
            row_sha256=row["release_row_sha256"],
            family="inferred_higher_taxon",
            producer_physical_line_and_sha256=[producer["ordinal"] + 1, producer["sha256"]],
            **record_source,
        )


def report(rows, physical):
    expected = {r["ordinal"]: r for r in physical["rows"]}
    rows = sorted(rows, key=lambda r: r["ordinal"])
    require(len(rows) == len(physical["rows"]) == len(expected), "Population size differs")
    for k in ("ordinal", "occurrence_id", "row_sha256"):
        require(len({r[k] for r in rows}) == len(rows), f"Duplicate {k}")
    for row in rows:
        physical_row = expected[row["ordinal"]]
        require(
            physical_row["eligible"] is True and identity(row) == identity(physical_row),
            "Source map and eligible physical original differ",
        )
    return dict(
        unit="eligible_primary_bacdive_release_occurrence",
        rows=rows,
        by_family=dict(Counter(r["family"] for r in rows)),
        scientific_reviews_added=0,
    )


def predecessor_coverage(root, rows):
    counts = csv.DictReader(io.StringIO(read(root, RESIDUAL).decode()), delimiter="\t")
    (baseline,) = [r for r in counts if r["predicate"] == PREDICATE]
    enrolled = {row["ordinal"] for row in rows}
    prior = set()
    for path, count in PRIOR.items():
        with gzip.GzipFile(fileobj=io.BytesIO(read(root, path))) as stream:
            group = set(ijson.items(stream, "originals.item.ordinal", multiple_values=True))
        require(
            len(group) == count and group.isdisjoint(prior) and group.isdisjoint(enrolled),
            "Earlier subclass ordinals overlap or differ in size",
        )
        prior.update(group)
    require(
        len(prior) == int(baseline["mapped_through_898"])
        and len(prior) + len(enrolled) == int(baseline["eligible_primary_bacdive"]),
        "Subclass denominator differs",
    )
    return dict(
        previous_mapped=len(prior),
        eligible=int(baseline["eligible_primary_bacdive"]),
        newly_reconciled=len(enrolled),
        prior_ordinal_overlap=0,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "physical-dir", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--verified-pilot", type=Path)
    a = cli.parse_args()
    pilot = report(
        catalogue_rows(read(a.physical_dir, "catalogue-pilot.json.gz")),
        json.loads(read(a.physical_dir, "physical-pilot.json")),
    )
    require([r["ordinal"] for r in pilot["rows"]] == [CONTROL], "Unexpected control")
    if a.pilot:
        publish(a.out, encode(pilot))
        return
    require(protected(a.verified_pilot) == encode(pilot), "Saved control differs")
    rows = [
        *catalogue_rows(read(a.root, f"{CAT}/full.json.gz")),
        *genus_rows(a.root),
        *higher_taxon_rows(a.root),
    ]
    full = report(rows, json.loads(read(a.physical_dir, "physical-514.json")))
    require(
        full["by_family"]
        == {"catalogue_class_declaration": 503, "inferred_genus": 5, "inferred_higher_taxon": 6}
        and [r for r in full["rows"] if r["ordinal"] == CONTROL] == pilot["rows"],
        "Full census differs from its control or scope",
    )
    full["subclass_coverage"] = predecessor_coverage(a.root, rows)
    publish(a.out, encode(full))


if __name__ == "__main__":
    main()
