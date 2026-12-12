"""Compare archived collection identifiers with MED abstracts and NCBI names, 2026-12-12.

EdgeMech citation coverage. Inputs are the sealed deposit/taxon DOI index,
retained Europe PMC MED responses and the frozen NCBI taxonomy. Private JSON
records the source location and exact identifier spans without copying abstracts.
"""

import argparse
import hashlib
import io
import json
import re
import sqlite3
import tarfile
from collections import defaultdict
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZipFile

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from index_bacdive_lpsn_reviewer_sources_20261212 import file_hash
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INDEX = "2145f9c5014cca864afa9074061725eacce4d41ad2ee74c2f6da0051f9caa35f"
ARCHIVES = {
    "bacdive-field-med-abstracts-20261210/field-med-CORE.zip": "96f44958a3cb07306ccf33495a6c83a4b2379a0df856d4b2d6860f3e28cf9ff2",
    "bacdive-exception-article-access-20261210/core-raw.zip": "a329f98781da1542b12a9cb3988a9cb123db127112d50534752ac871c6bd76a6",
}
TAXDUMP = "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1"
NAMES = "7e3fefbf178e59a3e05e3bf8cac4d199aeab4b44f857bf29a23870d96f6d027a"


class AbstractText(HTMLParser):
    """Preserve inline content and separate paragraphs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "div", "h4"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, ())


def normalized_abstract(source):
    parser = AbstractText()
    parser.feed(re.sub(r"<sup>\s*T\s*</sup>", "", source, flags=re.IGNORECASE))
    parser.close()
    return " ".join("".join(parser.parts).split())


def token_spans(text, token):
    """Return case-sensitive spans. A longer hyphenated or dotted ID is distinct."""
    require(bool(token.strip()), "Empty collection token")
    expression = r"(?<!\w)(?<!\w[-./])" + re.escape(token) + r"(?!\w|[-./]\w)"
    return [list(m.span()) for m in re.finditer(expression, text)]


def articles(root, keys):
    works = {}
    for path, sha in ARCHIVES.items():
        with ZipFile(io.BytesIO(checked_file(root / path, sha))) as archive:
            for member in sorted(archive.namelist()):
                if not member.endswith(".json"):
                    continue
                data = archive.read(member)
                results = json.loads(data).get("resultList", {}).get("result", [])
                for position, record in enumerate(results):
                    doi = (record.get("doi") or "").lower()
                    if doi not in keys or record.get("source") != "MED":
                        continue
                    pmid = record.get("pmid")
                    require(pmid and pmid == record["id"], "MED identifier mismatch")
                    raw = record["abstractText"]
                    require(raw.strip(), "Retained abstract is empty")
                    source = {
                        "doi": doi,
                        "pmid": pmid,
                        "title": record["title"],
                        "raw_abstract_sha256": digest(raw.encode()),
                        "normalized": normalized_abstract(raw),
                    }
                    locator = {
                        "archive": path,
                        "member": member,
                        "member_sha256": digest(data),
                        "result_index": position,
                    }
                    if doi in works:
                        prior, locations = works[doi]
                        require(prior == source, "Conflicting MED records for the same DOI")
                        locations.append(locator)
                    else:
                        works[doi] = (source, [locator])
    require(keys == works.keys(), "Missing a matched work in the retained MED archives")
    return works


def named_taxa(archive_path, taxids):
    names = defaultdict(list)
    wanted = {taxid.encode() for taxid in taxids}
    hasher = hashlib.sha256()
    require(file_hash(archive_path) == TAXDUMP, "Unexpected taxdump archive")
    with tarfile.open(archive_path, "r:gz") as archive:
        with archive.extractfile("names.dmp") as stream:
            for line, raw in enumerate(stream, 1):
                hasher.update(raw)
                if raw.partition(b"\t")[0] in wanted:
                    taxid, name, unique, name_class = (
                        raw.rstrip(b"\r\n").removesuffix(b"\t|").decode().split("\t|\t")
                    )
                    names[taxid].append(
                        {
                            "line": line,
                            "name": name,
                            "unique_name": unique,
                            "class": name_class,
                            "line_sha256": digest(raw),
                        }
                    )
    require(hasher.hexdigest() == NAMES and names.keys() == taxids, "Native names or taxa differ")
    return names


def read_matches(db, ordinal=None):
    query = """SELECT DISTINCT m.ordinal,o.occurrence_id,o.row_sha256,o.taxid,m.doi,m.qualified,
                      d.witnesses FROM literal_matches m JOIN originals o USING(ordinal)
                      JOIN deposit_fields d USING(ordinal,doi)"""
    if ordinal is not None:
        query += " WHERE m.ordinal=?"
    return db.execute(
        query + " ORDER BY m.ordinal,m.doi", () if ordinal is None else (ordinal,)
    ).fetchall()


def compare(rows, works, taxa):
    output = []
    for ordinal, occurrence, row_sha, taxid, doi, qualified, witnesses in rows:
        source, locators = works[doi]
        abstract = source["normalized"]
        names = taxa[taxid]
        words = sorted({w["token"] for w in json.loads(witnesses)})
        tokens = [
            {
                "token": t,
                "abstract_spans": token_spans(abstract, t),
                "exact_taxon_names": [n for n in names if n["name"] == t],
            }
            for t in words
        ]
        output.append(
            {
                "ordinal": ordinal,
                "occurrence_id": occurrence,
                "row_sha256": row_sha,
                "taxid": taxid,
                "qualified": bool(qualified),
                "doi": doi,
                "pmid": source["pmid"],
                "title": source["title"],
                "abstract_sha256": source["raw_abstract_sha256"],
                "normalized_characters": len(abstract),
                "normalized_sha256": digest(abstract.encode()),
                "locations": locators,
                "tokens": tokens,
                "scientific_names": [n for n in names if n["class"] == "scientific name"],
            }
        )
    return output


def run(root, index, taxdump, out, ordinal, pilot_sha):
    require(file_hash(index) == INDEX, "Unexpected collection/taxon comparison")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(
        sqlite3.connect(index.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        rows = read_matches(db, None if pilot_sha else ordinal)
    works = articles(root, {row[4] for row in rows})
    taxa = named_taxa(taxdump, {row[3] for row in rows})
    result = compare(rows, works, taxa)
    inputs = {"index": INDEX, "names.dmp": NAMES, "taxdump": TAXDUMP, "archives": ARCHIVES}
    pilot = [r for r in result if r["ordinal"] == ordinal]
    require(
        len(pilot) == 1
        and any(t["abstract_spans"] and t["exact_taxon_names"] for t in pilot[0]["tokens"]),
        "Expected one positive identifier control",
    )
    pilot_bytes = encode({"inputs": inputs, "rows": pilot})
    if pilot_sha is None:
        publish(out / "pilot.json", pilot_bytes, allow_identical=True)
    else:
        saved = protected(out / "pilot.json")
        require(
            digest(saved) == pilot_sha and saved == pilot_bytes,
            "Full source comparison changed the pilot",
        )
        require(len(result) == 32 and len(works) == 10, "Unexpected matched population")
        publish(out / "full.json", encode({"inputs": inputs, "rows": result}), allow_identical=True)
    print(len(result), len(works), digest(pilot_bytes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for parameter in ("root", "index", "taxdump", "out"):
        parser.add_argument(parameter, type=Path)
    parser.add_argument("--pilot-ordinal", type=int, required=True)
    parser.add_argument("--verified-pilot-sha256")
    args = parser.parse_args()
    run(
        args.root,
        args.index,
        args.taxdump,
        args.out,
        args.pilot_ordinal,
        args.verified_pilot_sha256,
    )
