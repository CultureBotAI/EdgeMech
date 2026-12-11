"""Offline source-reference candidates for September METPO:2000303, 2026-12-11.

Join eligible release rows, finalized producer rows and raw source-entry parents.
Private JSONL contains only ordinal identities, source positions and citation metadata.
"""
import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zlib
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, load_catalogue, protected
from bacdive_location_field_citations_20261211 import (
    BEFORE,
    CHAIN,
    CODE,
    PRODUCER,
    committed,
    physical,
)
from bacdive_private_report_20261210 import publish
from bacdive_same_item_pmids_20261209 import PMID_FIELDS, items
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CATALOG, MEMBER, RELEASE, SCOPE
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_doi_catalog_20261209 import reference_id
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FAMILY = "METPO:2000303"
PILOT = 4842406
PILOT_ROW = "2ac80fdb99e4daab6633eb3456468bec718aae496523a72f05d7fceca9684ba2"
PILOT_PRODUCER = "5a11c8149b09c91999a914bb1a538da1efcd8bfaa8fd9ee42ac4a70d47b4bb46"
PILOT_PIN = "db4ac697557e96fea40db8e61b1854523622a476591a6e38ed2ffc58da39de50"
KIT = "bcbbae81696b41691da740f78ec292204f6551675ba01e8d95217a62699e7205"
METPO = "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63"
LOADER = "c96298af2f9edf7f74be5f50a142039e5b9ac98cf54946d1280930feefe2f122"
SECTION = "Physiology and metabolism"
PINS = dict(release_manifest=RELEASE, release_member=MEMBER, selected_scope=SCOPE,
            historical_source=CHAIN, producer=PRODUCER, raw=RAW_SHA, catalogue=CATALOG,
            transform=CODE, loader=LOADER, panel_source=KIT, property_source=METPO)


def historical_selectors(root, kg):
    chain = json.loads(checked_file(root / "historical-bacdive-build-input/whole-file.json", CHAIN))
    archived = kg / "data/issue1224-quarantine-20260929.xjuS9H/production-rebuild/attempt-5cenu5jq"
    require(chain["raw_file"]["sha256"] == RAW_SHA
            and chain["admitted_bacdive_members"]["edges.tsv"]["sha256"] == PRODUCER,
            "Historical build differs")
    snapshot = json.loads(checked_file(archived / "code-before.json", BEFORE))
    for path, pin in (("kg_microbe/transform_utils/bacdive/bacdive.py", CODE),
                      ("kg_microbe/utils/mapping_file_utils.py", LOADER)):
        require(snapshot[path]["sha256"] == pin, "Historical source differs")
        committed(kg, path, pin)
    for edition in ("raw-before.json", "raw-after.json"):
        sha = chain["archived_inputs"]["attempt-5cenu5jq/" + edition]["sha256"]
        protected_inputs = json.loads(checked_file(archived / edition, sha))["scientific"]
        for name, pin in (("assay_kits_simple.json", KIT), ("metpo-properties.tsv", METPO)):
            require(protected_inputs[name]["sha256"] == pin, "Historical selector differs")
    panels = {}
    source = json.loads(checked_file(kg / "data/raw/assay_kits_simple.json", KIT))
    for kit in source["api_kits"]:
        wells = {}
        for entry in kit.get("wells", []):
            types = entry.get("type", [])
            if entry.get("name") and types and types[0] in ("enzyme", "chemical"):
                wells[entry["name"]] = entry
        if kit.get("kit_name") and wells:
            panels[kit["kit_name"]] = wells
    lines = checked_file(kg / "data/raw/metpo-properties.tsv", METPO).decode().splitlines()
    signs = {}
    for r in csv.DictReader(lines[2:], fieldnames=lines[0].split("\t"), delimiter="\t"):
        term = (r.get(" ID", "").strip() or r.get("ID", "").strip())
        outcome = r["assay outcome"].strip()
        if (term and outcome and r["label"].strip() and
                "'Physiology and metabolism.enzymes.[].activity'" in r["synonym property and value TUPLES"]):
            signs[outcome] = term
    return panels, {v for v, term in signs.items() if term == FAMILY}


def scan(root, kg, db, single, *, family=FAMILY, relation="RO:0002215", pilot=PILOT,
         pilot_pin=PILOT_ROW, population=841227):
    relations = {relation} if isinstance(relation, str) else relation
    scan_families(root, kg, db, {family: relations}, only_ordinal=pilot if single else None)
    require(db.execute("SELECT pin FROM released WHERE n=?", (pilot,)).fetchone() == (pilot_pin,),
            "Incorrect canary identity")
    require(db.execute("SELECT COUNT(*) FROM released").fetchone()[0] == (1 if single else population),
            "Physical enrollment differs")


def scan_families(root, kg, db, expected_relations, *, only_ordinal=None):
    """Bind physical release and producer rows for all selected routes in one pass."""
    db.executescript("""
        CREATE TABLE released(n INTEGER PRIMARY KEY, bid INTEGER, target TEXT, hash TEXT, pin TEXT,
                              changed INTEGER, relation TEXT, predicate TEXT);
        CREATE TABLE produced(hash TEXT, n INTEGER, pin TEXT);
    """)
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(checked_file(scope_dir / "selected-scope-manifest.json", SCOPE))
    require((scope["edge_member_sha256"], scope["release_manifest_sha256"]) == (MEMBER, RELEASE), "Bad scope")

    @lru_cache(maxsize=1)
    def bitmap(i):
        part = scope["partitions"][i]
        data = zlib.decompress(checked_file(scope_dir / part["file"], part["sha256"]))
        require(digest(data) == part["bitmap_sha256"] and part["first"] == i * 20000 + 1, "Bad partition")
        return data

    pilot_key = None
    predicates = {p.encode() for p in expected_relations}
    sources = [("release", kg / "data/merged/20260929/merged-kg_edges.tsv", MEMBER),
               ("producer", kg / "data/transformed/bacdive/edges.tsv", PRODUCER)]
    for name, path, expected in sources:
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            header = stream.readline()
            hasher.update(header)
            cols = header.decode().rstrip().split("\t")
            ix = cols.index("predicate")
            for n, line in enumerate(stream, 1):
                hasher.update(line)
                if name == "release" and only_ordinal is not None and n != only_ordinal:
                    continue
                if line.split(b"\t", ix + 1)[ix] not in predicates:
                    continue
                r = physical(cols, line)
                if r["primary_knowledge_source"] != "infores:bacdive":
                    continue
                # Compare every populated physical cell, independent of header ordering.
                key = digest(encode(r))
                pin = digest(line)
                if name == "producer":
                    if only_ordinal is None or key == pilot_key:
                        db.execute("INSERT INTO produced VALUES (?,?,?)", (key, n, pin))
                    continue
                i, off = divmod(n - 1, 20000)
                if not bitmap(i)[off // 8] & (1 << (off % 8)):
                    continue
                bid = re.fullmatch(r"kgmicrobe\.strain:bacdive_([1-9][0-9]*)", r["subject"])
                require(bid is not None and r["relation"] in expected_relations[r["predicate"]],
                        "Unsupported released route")
                changed = bool(r.keys() & {"original_subject", "original_object", "go_reference_context"})
                db.execute("INSERT INTO released VALUES (?,?,?,?,?,?,?,?)",
                           (n, int(bid[1]), r["object"], key, pin, changed, r["relation"], r["predicate"]))
                if n == only_ordinal:
                    pilot_key = key
        require(hasher.hexdigest() == expected, "Physical file differs")
    db.executescript("CREATE INDEX bid_idx ON released(bid); CREATE INDEX out_idx ON produced(hash);")


def record_citations(record, index, cat):
    item_dict = {}
    by_id = defaultdict(list)
    for role, ptr, item, _ in items(record, index):
        key = reference_id(item.get("@id"))
        if role == "reference_doi" and key is not None:
            by_id[key].append(ptr)
        pmids = {}
        for name in sorted(PMID_FIELDS & item.keys()):
            raw = item[name]
            text = str(raw).strip()
            require(type(raw) in (str, int) and text.isascii() and text.isdigit() and int(text) > 0,
                    "Unsupported PMID")
            pmids[ptr + "/" + name] = [raw, str(int(text))]
        if pmids:
            item_dict[ptr] = dict(role=role, pmids=pmids, dois=[])
    query = ("SELECT pointer,role,raw_token,normalized_doi,reference_pointer FROM doi_occurrences "
             "WHERE record_index=? AND role IN ('reference_doi','bibliography_doi','record_doi') ORDER BY rowid")
    for ptr, role, raw, normalized, owner in cat.execute(query, (index,)):
        owner = owner if role == "reference_doi" else ptr.rsplit("/", 1)[0]
        item_dict.setdefault(owner, dict(role=role, pmids={}, dois=[]))["dois"].append([ptr, raw, normalized])
    return item_dict, by_id


def field_sources(record, panels, signs):
    """Use positions in the authenticated raw object to withhold assay and field names."""
    section = record.get(SECTION, {})
    found = defaultdict(list)
    for pos, (name, data) in enumerate(section.items()):
        if name == "enzymes":
            for j, obj in enumerate(data if isinstance(data, list) else [data]):
                if not isinstance(obj, dict) or not obj.get("ec") or obj.get("activity") not in signs:
                    continue
                found["EC:" + str(obj["ec"])].append(("entry", [pos, j if isinstance(data, list) else None,
                                                         list(obj).index("activity")], obj))
        if not name.startswith("API ") or name not in panels or not isinstance(data, dict):
            continue
        for j, (key, value) in enumerate(data.items()):
            item = panels[name].get(key)
            if key.startswith("@") or not item or item["type"][0] != "enzyme" or value not in signs:
                continue
            targets = set(item.get("go_terms") or [])
            targets.update("EC:" + ec for ec in item.get("ec_number") or [])
            if targets:
                targets.add(("kgmicrobe.assay:" + name + "_" + key).replace(" ", "_"))
            for target in targets:
                found[target].append(("panel", [pos, None, j], data))
    return found


def candidate(entry, by_id, items_by_ptr):
    typ, position, parent = entry
    raw = parent.get("@ref", [])
    refs = []
    for token in raw if isinstance(raw, list) else [raw]:
        rid = reference_id(token)
        refs.append(dict(reference_id=rid, candidate_items=sorted(by_id.get(rid, []))))
    direct_doi = set()
    direct_pmid = set()
    for ref in refs:
        if len(ref["candidate_items"]) == 1:
            item = items_by_ptr.get(ref["candidate_items"][0], {})
            direct_doi.update(d[2] for d in item.get("dois", []))
            direct_pmid.update(p[1] for p in item.get("pmids", {}).values())
    return dict(source=typ, position=position, reference_bindings=refs,
                doi=sorted(direct_doi), pmid=sorted(direct_pmid))


def source_class(candidates, changed, multiplicity):
    if multiplicity != 1:
        return "unresolved_producer"
    if changed:
        return "unresolved_finalization"
    if not candidates:
        return "unresolved_raw_field"
    if len(candidates) == 1:
        return "unique_" + candidates[0]["source"]
    if len({c["source"] for c in candidates}) == 2:
        return "convergent_entry_and_panel"
    return "multiple_" + candidates[0]["source"]


def emit_record(db, cat, record, index, bid, panels, signs, counts, *, field_reader=field_sources, relations=None,
                ordered_rows=None, citation_index=None):
    owners = cat.execute("SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index", (bid,)).fetchall()
    # This release uses one raw record per selected organism. Refuse ambiguous raw ownership.
    require(owners == [(index,)], "Nonunique raw record for release subject")
    citations, by_id = record_citations(record, index, cat) if citation_index is None else citation_index
    fields = field_reader(record, panels, signs)
    originals = []
    query = "SELECT n,target,hash,pin,changed,relation FROM released WHERE bid=? ORDER BY n"
    if ordered_rows is None:
        ordered_rows = db.execute(query, (bid,))
    for n, target, fingerprint, pin, changed, relation in ordered_rows:
        producers = db.execute("SELECT n,pin FROM produced WHERE hash=? ORDER BY n", (fingerprint,)).fetchall()
        source_key = (relation, target) if relations else target
        entries = [candidate(x, by_id, citations) for x in fields.get(source_key, [])] if not changed else []
        cls = source_class(entries, changed, len(producers))
        counts[cls] += 1
        counts["originals"] += 1
        counts["any_candidate_doi"] += any(e["doi"] for e in entries)
        counts["any_candidate_pmid"] += any(e["pmid"] for e in entries)
        counts["single_candidate_doi"] += cls.startswith("unique_") and bool(entries[0]["doi"])
        counts["single_candidate_pmid"] += cls.startswith("unique_") and bool(entries[0]["pmid"])
        uid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                            row_number=n, row_sha256=pin)
        originals.append(dict(ordinal=n, occurrence_id=uid, row_sha256=pin, producer=producers,
                              source_class=cls, candidates=entries))
        if relations:
            originals[-1]["producer_relation"] = relation
            if not changed:
                counts["also_has_other_relation_position"] += any(
                    fields.get((other, target)) for other in relations if other != relation)
    for role in ("reference_doi", "bibliography_doi", "record_doi"):
        counts["originals_with_record_" + role] += len(originals) * any(
            v["role"] == role and v["dois"] for v in citations.values())
    return dict(record_index=index, originals=originals, citation_items=citations)


def compute(root, kg, folder, single, *, selectors=historical_selectors, field_reader=field_sources,
            family=FAMILY, relation="RO:0002215", pilot=PILOT, pilot_pin=PILOT_ROW, population=841227):
    panels, signs = selectors(root, kg)
    counts = Counter()
    dest = folder / "work.jsonl.gz"
    sample = None
    with sqlite3.connect(folder / "index.sqlite") as db, sqlite3.connect(":memory:") as cat:
        scan(root, kg, db, single, family=family, relation=relation, pilot=pilot,
             pilot_pin=pilot_pin, population=population)
        load_catalogue(root, cat)
        wanted = {r[0] for r in db.execute("SELECT DISTINCT bid FROM released")}
        with dest.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0, compresslevel=6) as compressed:
            for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
                bid = record["General"]["BacDive-ID"]
                if bid not in wanted:
                    continue
                wanted.remove(bid)
                result = emit_record(db, cat, record, index, bid, panels, signs, counts, field_reader=field_reader,
                                     relations=None if isinstance(relation, str) else relation)
                counts["records"] += 1
                if any(r["ordinal"] == pilot for r in result["originals"]):
                    sample = dict(result, originals=[r for r in result["originals"] if r["ordinal"] == pilot])
                compressed.write(encode(result))
        require(not wanted and sample and counts["originals"] == (1 if single else population), "Incomplete original set")
    return dest, sample, dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "kg", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--full", action="store_true")
    a = p.parse_args()
    a.out.mkdir(exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=a.out) as stage:
        folder = Path(stage)
        if a.full:
            saved = protected(a.out / "pilot.json.gz")
            require(digest(saved) == PILOT_PIN, "Wrong private pilot before population access")
            replay = folder / "control"
            replay.mkdir(mode=0o700)
            check, _, _ = compute(a.root, a.kg, replay, True)
            require(check.read_bytes() == saved, "Reconstructed control differs before population access")
        out, sample, counts = compute(a.root, a.kg, folder, not a.full)
        if not a.full:
            require(sample["originals"][0]["producer"] == [(2147888, PILOT_PRODUCER)], "Wrong pilot producer")
            publish(a.out / "pilot.json.gz", out.read_bytes(), allow_identical=True)
            return
        require(gzip.decompress(saved) == encode(sample), "Pilot case or record changed on expansion")
        contents = out.read_bytes()
        publish(a.out / "originals.jsonl.gz", contents, allow_identical=True)
        publish(a.out / "summary.json", encode(dict(counts=counts, inputs=PINS, pilot_sha256=PILOT_PIN,
                                                    lookup_sha256=digest(contents), scientific_reviews_added=0)),
                allow_identical=True)


if __name__ == "__main__":
    os.umask(0o077)
    main()
