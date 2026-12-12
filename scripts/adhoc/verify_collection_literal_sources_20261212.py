"""Check September physical and native citation positions for EdgeMech #321, 2026-12-12.

Inputs are a pinned comparison SQLite, release/producer TSVs, BacDive JSON and
archived taxdump. Write private JSON receipts for one positive pilot and its cohort.
"""

import argparse
import hashlib
import io
import json
import sqlite3
import tarfile
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_location_field_citations_20261211 import PRODUCER
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals, pointer, ref_key, references
from index_release_field_citation_evidence_20261212 import identity
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    accession_slug,
    accession_tokens,
    iter_records,
    raw_accessions,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = 2946952
ARCHIVE = "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1"
CITATIONS = "483ec9a0fd096a684f4d05ea45e619898f4fd47655d5ad4e1b35563455be373b"
QUERY = """
SELECT m.ordinal,o.occurrence_id,o.row_sha256,o.subject,o.taxid,o.producer,d.witnesses,
       m.qualified,m.doi,m.cid,m.position,m.source_column,m.start,c.line,
       c.row_sha256 AS citation_sha256,c.pubmed,c.medline,t.stop,t.literal
  FROM literal_matches m JOIN originals o USING(ordinal) JOIN deposit_fields d USING(ordinal,doi)
  JOIN citations c USING(cid) JOIN citation_dois t USING(cid,doi,source_column,start)
"""


def selected_lines(stream, numbers, pin, header=b""):
    hasher = hashlib.sha256(header)
    rows = {}
    for number, line in enumerate(stream, 1):
        hasher.update(line)
        if number in numbers:
            rows[number] = line
    require(rows.keys() == numbers and hasher.hexdigest() == pin, "Frozen member or positions differ")
    return rows


def physical_rows(path, numbers, pin):
    with path.open("rb") as source:
        header = next(source)
        lines = selected_lines(source, numbers, pin, header)
    cols = header.decode().rstrip("\r\n").split("\t")
    return {n: (digest(line), dict(zip(cols, line.decode().rstrip("\r\n").split("\t"), strict=True)))
            for n, line in lines.items()}


def witness(record, idx, entry, row):
    # Reconstruct the field/parent and numbered item from the actual source record.
    require(record["General"]["BacDive-ID"] == entry["bacdive_id"], "BacDive identity differs")
    fields = [(p, links) for p, value, links in raw_accessions(record, idx)
              if entry["token"] in accession_tokens(value)]
    require(len(fields) == 1 and fields[0][0] == entry["field"], "Collection field is ambiguous")
    field, links = fields[0]
    require(row["subject"] == "kgmicrobe.strain:" + accession_slug(entry["token"]), "Deposit differs")
    ids = links["@ref"] if isinstance(links["@ref"], list) else [links["@ref"]]
    key = ref_key(entry["ref_id"])
    require(key is not None and [ref_key(v) for v in ids].count(key) == 1
            and field.rsplit("/", 1)[0] + "/@ref" == entry["ref_pointer"], "Numbered owner differs")
    items = [(pointer(idx, p), item) for p, item in references(record).items()
             if ref_key(item.get("@id")) == key]
    require(len(items) == 1 and items[0][0] == entry["item"]
            and items[0][0] + "/doi~1url" == entry["doi_pointer"], "Reference item differs")
    spans = [[token, start, stop] for token, start, stop, doi in doi_literals(items[0][1]["doi/url"])
             if doi == row["doi"]]
    require(spans and (spans == entry["literal_spans"] if "literal_spans" in entry
                       else [v[0] for v in spans] == [entry["literal"]]), "Raw DOI occurrence differs")
    return {**{k: entry[k] for k in ("bacdive_id", "field", "ref_pointer", "ref_id", "item",
                                       "doi_pointer", "token")}, "literal_spans": spans}


def verify_saved_pilot(previous, pins, pilot):
    require(previous == encode(dict(inputs=pins, rows=[pilot])), "Full replay inputs or pilot row differ")


def check(index, index_sha, data, output, pilot_sha):
    previous = protected(output / "pilot.json") if pilot_sha is not None else None
    if previous is not None:
        require(digest(previous) == pilot_sha, "Independent pilot differs")
    image = checked_file(index, index_sha)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        db.row_factory = sqlite3.Row
        sql = QUERY if previous is not None else QUERY + " WHERE m.ordinal=?"
        rows = [dict(r) for r in db.execute(sql + " ORDER BY m.ordinal,m.cid,m.position,m.start",
                                             () if previous is not None else (PILOT,))]
    require(len(rows) == len({r["ordinal"] for r in rows}) == (32 if previous is not None else 1),
            "Matched occurrence count differs")
    for row in rows:
        producers = json.loads(row.pop("producer"))
        require(len(producers) == 1, "Ambiguous producer")
        row["producer_ordinal"], row["producer_sha256"] = producers[0]["ordinal"], producers[0]["sha256"]
    checked_file(data / "merged/20260929/manifest.json", RELEASE)
    release = physical_rows(data / "merged/20260929/merged-kg_edges.tsv", {r["ordinal"] for r in rows}, MEMBER)
    producers = physical_rows(data / "transformed/bacdive/edges.tsv", {r["producer_ordinal"] for r in rows}, PRODUCER)
    archive = checked_file(data / "raw/taxdump.tar.gz", ARCHIVE)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        with tar.extractfile("citations.dmp") as source:
            citations = selected_lines(source, {r["line"] for r in rows}, CITATIONS)
    wanted = defaultdict(list)
    for row in rows:
        n = row["ordinal"]
        sha, r = release[n]
        psha, p = producers[row["producer_ordinal"]]
        expected = (row["subject"], "biolink:subclass_of", "NCBITaxon:" + row["taxid"],
                    "rdfs:subClassOf", "infores:bacdive")
        cols = ("subject", "predicate", "object", "relation", "primary_knowledge_source")
        require(sha == row["row_sha256"] and psha == row["producer_sha256"]
                and identity(n, row) == row["occurrence_id"] and
                tuple(r[k] for k in cols) == tuple(p[k] for k in cols) == expected, "Physical original differs")
        require({k: v for k, v in r.items() if v} == {k: v for k, v in p.items() if v},
                "Populated release and producer columns differ")
        line = citations[row["line"]]
        require(line.endswith(b"\t|\n") and digest(line) == row["citation_sha256"], "Native line differs")
        cid, key, pm, med, url, text, taxids = line[:-3].decode().split("\t|\t")
        listed = taxids.split()
        col = {"url": url, "text": text}[row["source_column"]]
        require((cid, pm, med) == (row["cid"], row["pubmed"], row["medline"])
                and 0 <= row["position"] < len(listed) and listed[row["position"]] == row["taxid"]
                and (row["literal"], row["start"], row["stop"], row["doi"]) in doi_literals(col),
                "Native TaxID membership or DOI span differs")
        row.update(citation_key=key, native_taxid_count=len(listed), release_columns=dict(zip(cols, expected)))
        entries = json.loads(row.pop("witnesses"))
        require(row["qualified"] == 1 and len(entries) == 1 and entries[0]["qualified"], "Ambiguous field witness")
        idx = int(entries[0]["field"].split("/")[1])
        wanted[idx].append((row, entries[0]))
    for idx, rec in iter_records(data / "raw/bacdive_strains.json"):
        for row, entry in wanted.pop(idx, ()):
            row["bacdive"] = witness(rec, idx, entry, row)
    require(not wanted, "Missing raw record")
    pilot, = [r for r in rows if r["ordinal"] == PILOT]
    require((pilot["cid"], pilot["line"], pilot["position"], pilot["doi"]) ==
            ("54859", 46139, 0, "10.1099/ijsem.0.002812"), "Positive pilot differs")
    pins = dict(release=MEMBER, release_manifest=RELEASE, producer=PRODUCER, bacdive=RAW_SHA,
                taxdump=ARCHIVE, citations=CITATIONS, index=index_sha)
    if previous is not None:
        verify_saved_pilot(previous, pins, pilot)
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = output / ("full.json" if previous is not None else "pilot.json")
    publish(dest, encode(dict(inputs=pins, rows=rows)), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("index_sha")
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot-sha")
    args = parser.parse_args()
    check(args.index, args.index_sha, args.data, args.output, args.pilot_sha)
