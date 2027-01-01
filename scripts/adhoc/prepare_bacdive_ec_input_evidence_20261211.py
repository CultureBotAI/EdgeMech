"""Prepare case-local source evidence for September EC–ChEBI review, 2026-12-11.

Inputs are the sealed 16-row source inventory, release and producer tables,
compiled mapping, Rhea v141, archived ChEBI database and saved BacDive MED
identifier index. Output is one neutral evidence JSON for one original.
Run in the KG-Microbe environment with its local native Rhea reader available.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from prepare_bacdive_citation_20261208 import encoded, save_once

INVENTORY = "27f7d19da17c67ac816b230f97465d20680d9e5423dce701393c1651926a464c"
NODES = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
MAPPING = "f39e9753fe2879877b2cba51c9896f44515f3a5785e790deb0d0bd5ca02c9379"
EC = "2b449ac148ab155880fd0c751ba5a76b0448f05e42a5079e1877392304a7055a"
RDF = "c5ece10984a2f7c4c95c241cde134b108f0dc865335b232bdd77e67e5f074078"
RDF_READER = "05b0ca0ef3aa24e64f1112af22036bf1f283d6bd7feafb815a81b128a9f5cac9"
CHEBI = "081d065c12487e567fac48ab8c5ee87cc533b2ac89e22f47c119be4ee37ff0b7"
MED = "f48c8b47ac726de80092bfd74de7a764c70edc7341d4c8943c649f2c18587ff2"
RELEASE_HEADER = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"
PRODUCER_HEADER = "bb35967cfd06ffa89b76b5128490e3d0c9643cc1ead094971db7383c3a4ad2d5"


def checked(data, pin):
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Source bytes differ from the September evidence pin")
    return data


def selected_row(path, ordinal, expected, header_pin):
    with path.open("rb") as stream:
        header = checked(next(stream), header_pin)
        row = next(islice(stream, ordinal - 1, ordinal))
    checked(row, expected)
    fields = dict(
        zip(
            header.decode().rstrip("\r\n").split("\t"),
            row.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )
    return {
        "ordinal": ordinal,
        "physical_line": ordinal + 1,
        "row_sha256": expected,
        "header": header.decode(),
        "row": row.decode(),
        "fields": fields,
    }


def endpoint_rows(path, identifiers):
    rows = {}
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        targets = {s.encode() for s in identifiers}
        for physical_line, line in enumerate(stream, 2):
            digest.update(line)
            key = line.split(b"\t", 1)[0]
            if key in targets:
                if key.decode() in rows:
                    raise ValueError("Duplicate released endpoint")
                rows[key.decode()] = {
                    "line": physical_line,
                    "row": line.decode(),
                    "row_sha256": hashlib.sha256(line).hexdigest(),
                }
    if digest.hexdigest() != NODES or rows.keys() != identifiers:
        raise ValueError("Incomplete endpoint projection or changed node table")
    return {"header": header.decode(), "rows": rows, "member_sha256": NODES}


def rhea_context(ec, table, rdf):
    from kg_microbe.transform_utils.rhea_mappings import native_rdf

    checked(Path(native_rdf.__file__).read_bytes(), RDF_READER)
    mapping = csv.DictReader(io.StringIO(checked(table.read_bytes(), EC).decode()), delimiter="\t")
    masters = [row for row in mapping if row["DIRECTION"] == "UN" and row["ID"] == ec[3:]]
    if not masters:
        raise ValueError("No Rhea master cross-reference")
    graph = native_rdf.load_native_rdf(io.BytesIO(checked(rdf.read_bytes(), RDF)), compressed=True)
    result = []
    for link in masters:
        name = "RHEA:" + link["MASTER_ID"]
        record = graph.reactions[name]
        if "http://purl.uniprot.org/enzyme/" + ec[3:] not in record[native_rdf.RH + "ec"]:
            raise ValueError("RDF and EC cross-reference disagree")
        sides = {
            side: [asdict(witness) for witness in graph.chemical_participants(side)]
            for side in record[native_rdf.RH + "side"]
        }
        result.append({"master": name, "xref": link, "sides": sides, "record": record})
    return result


@contextmanager
def verified_database(path):
    with TemporaryDirectory() as directory:
        snapshot = Path(directory) / "chebi.db"
        if sys.platform == "darwin":
            # Request a copy-on-write clone for the multi-gigabyte archive.
            subprocess.run(["/bin/cp", "-c", str(path.resolve()), str(snapshot)], check=True)
        else:
            shutil.copyfile(path, snapshot)
        digest = hashlib.sha256()
        with snapshot.open("rb") as stream:
            for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != CHEBI:
            raise ValueError("ChEBI source pin differs")
        uri = snapshot.resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            yield db


def chebi_context(path, target, compounds):
    identifiers = sorted({target} | compounds)
    placeholders = ",".join("?" for _ in identifiers)
    with verified_database(path) as db:
        labels = db.execute(
            f"SELECT DISTINCT subject,predicate,value FROM statements WHERE subject IN ({placeholders})"
            " AND predicate IN ('rdfs:label','chemrof:charge') ORDER BY 1,2,3",
            identifiers,
        ).fetchall()
        restrictions = db.execute(
            "SELECT DISTINCT subject,predicate,object,stanza FROM owl_subclass_of_some_values_from"
            f" WHERE subject IN ({placeholders}) AND object IN ({placeholders})"
            " AND (subject=? OR object=?) ORDER BY 1,2,3,4",
            [*identifiers, *identifiers, target, target],
        ).fetchall()
    if {s for s, p, _ in labels if p == "rdfs:label"} != set(identifiers):
        raise ValueError("Missing ChEBI label")
    return {
        "label_and_charge_statements": labels,
        "owl_some_values_from_restrictions": [
            {"subclass": subject, "property": predicate, "filler": obj, "stanza": stanza}
            for subject, predicate, obj, stanza in restrictions
        ],
    }


def make_case(ordinal, sources, kg, rdf):
    inventory = json.loads(
        checked((sources / "bacdive-ec-input-catalogue-20261211/full.json").read_bytes(), INVENTORY)
    )
    (item,) = [row for row in inventory["rows"] if row["ordinal"] == ordinal]
    if not item["eligible"] or item["record_resolution"] != "no_explicit_locator":
        raise ValueError("Unexpected source membership")
    data = kg / "data"
    release = selected_row(
        data / "merged/20260929/merged-kg_edges.tsv", ordinal, item["row_sha256"], RELEASE_HEADER
    )
    (original,) = item["producer"]
    producer = selected_row(
        data / "transformed/bacdive/edges.tsv",
        original["ordinal"],
        original["sha256"],
        PRODUCER_HEADER,
    )
    fields = release["fields"]
    if (
        fields != item["graph"]
        or any(fields[k] != v for k, v in producer["fields"].items())
        or fields["publications"]
        or fields["source_record"]
    ):
        raise ValueError("Release, historical inventory or producer fields differ")

    mapping = checked(
        (sources / "residual-48-own-source-20261210/source/mappings.tsv").read_bytes(), MAPPING
    )
    lines = mapping.splitlines(keepends=True)
    positions = []
    for entry in item["mappings"]:
        line = checked(lines[entry["line"] - 1], entry["sha256"])
        (source,) = csv.DictReader(io.StringIO((lines[0] + line).decode()), delimiter="\t")
        if (
            source != entry["source"]
            or source["EC_ID"] != fields["subject"]
            or source["CHEBI_ID"] != fields["object"]
            or entry["correction"] is not None
        ):
            raise ValueError("Consumed source mapping differs")
        positions.append({"line": entry["line"], "sha256": entry["sha256"], "source": source})
    if not positions:
        raise ValueError("No consumed mapping position")

    rhea = rhea_context(fields["subject"], data / "raw/rhea2ec.tsv", rdf)
    compounds = {w["chebi_id"] for record in rhea for ws in record["sides"].values() for w in ws}
    pubmed = {
        uri.rsplit("/", 1)[1]
        for record in rhea
        for uri in record["record"].get("http://rdf.rhea-db.org/citation", ())
    }
    med = json.loads(
        gzip.decompress(
            checked(
                (
                    sources / "bacdive-residual-med-abstracts-20261210/all-med-abstracts.json.gz"
                ).read_bytes(),
                MED,
            )
        )
    )
    matches = {
        pmid: sorted(
            doi
            for doi, obj in med["by_doi"].items()
            if any(p["pmid"] == pmid for p in obj["pairs"])
        )
        for pmid in sorted(pubmed)
    }
    return {
        "ordinal": ordinal,
        "occurrence_id": item["occurrence_id"],
        "release": release,
        "producer": producer,
        "immediate_compiled_mapping": positions,
        "endpoint_table": endpoint_rows(
            data / "merged/20260929/merged-kg_nodes.tsv", {fields["subject"], fields["object"]}
        ),
        "rhea_v141_context": rhea,
        "chebi": chebi_context(data / "raw/chebi.db", fields["object"], compounds),
        "reaction_pmid_to_previously_paired_bacdive_doi": matches,
        "source_pins": {
            "inventory": INVENTORY,
            "mapping": MAPPING,
            "rhea_rdf": RDF,
            "rhea_to_ec": EC,
            "rhea_reader": RDF_READER,
            "chebi": CHEBI,
            "bacdive_med_index": MED,
        },
        "citation_scope": "The compiled mapping supplies the BacDive row. The Rhea master owns the PMID links. DOI matches use the saved BacDive MED index. Article contents and a historical generating invocation are outside this projection.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ordinal", type=int, required=True, choices=(7611, 7614, 7625))
    for name in ("sources", "kg", "rdf", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    save_once(args.out, encoded(make_case(args.ordinal, args.sources, args.kg, args.rdf)))


if __name__ == "__main__":
    main()
