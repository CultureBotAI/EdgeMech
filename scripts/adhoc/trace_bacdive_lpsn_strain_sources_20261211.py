"""Bind eligible September BacDive strain→LPSN rows to frozen name fields and publication roles, 2026-12-11.

Inputs are the hashed physical members, scope, BacDive JSON, GSS, archived cache guards and LPSN publication index.
Output is private JSON.gz with original rows and shared, identifier-keyed nomenclatural source records.
"""

import argparse
import gzip
import hashlib
import io
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_lpsn_bibliography_20261211 import (
    DATABASE_DOI,
    authority_record,
    gss_index,
    source_record,
)
from bacdive_private_report_20261210 import publish
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import SCOPE, checked, digest
from summarize_bacdive_locator_join_20261209 import MEMBER, RAW, RELEASE
from verify_bacdive_citation_sidecars_20261208 import iter_records

PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
GSS = "31cb2ac2d4eaf965a92a02ad28a39cfece141f703b17815b4223ac091ea603f3"
BEFORE = "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a"
AFTER = "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6"
PUBLICATIONS = "80a956d92bdae8aece57ee6af3374b2684cff0013cc8d2a23e558525af0f59ee"
PILOT = "32daf1ba41d97e119dd9b8392df71616d1d7a3f933928de15d9e178505470a29"
MATCHED = {"direct_correct", "redirected_correct", "retained_noncurrent"}


def physical(path, pin, *, selected=None, strains=None):
    rows = {}
    h = hashlib.sha256()
    with path.open("rb") as stream:
        header = next(stream)
        h.update(header)
        columns = header.rstrip(b"\r\n").decode().split("\t")
        for ordinal, line in enumerate(stream, 1):
            h.update(line)
            if selected is not None and ordinal != selected:
                continue
            if not line.startswith(b"kgmicrobe.strain:bacdive_") or b"\tbiolink:subclass_of\tlpsn:" not in line:
                continue
            fields = dict(zip(columns, line.rstrip(b"\r\n").decode().split("\t"), strict=True))
            if fields["primary_knowledge_source"] != "infores:bacdive" or fields["predicate"] != "biolink:subclass_of":
                continue
            strain = fields["subject"].removeprefix("kgmicrobe.strain:bacdive_")
            if strains is not None and strain not in strains:
                continue
            target = fields["object"].removeprefix("lpsn:")
            if not strain.isdecimal() or not target.isdecimal() or fields["relation"] != "rdfs:subClassOf":
                raise ValueError("Different strain-to-LPSN family projection")
            if strain in rows:
                raise ValueError("Duplicate physical BacDive strain in the frozen family")
            rows[strain] = (ordinal, digest(line), {k: v for k, v in fields.items() if v})
    if h.hexdigest() != pin:
        raise ValueError("Physical edge member differs")
    return rows


def eligible(scope, orig):
    manifest = json.loads(checked(scope / "selected-scope-manifest.json", SCOPE))
    if (manifest["edge_member_sha256"], manifest["release_manifest_sha256"]) != (MEMBER, RELEASE):
        raise ValueError("Scope source differs")
    offset = 0
    ordered = sorted(orig)
    for part in manifest["partitions"]:
        if offset == len(ordered):
            break
        if ordered[offset] > part["last"]:
            continue
        bits = zlib.decompress(checked(scope / part["file"], part["sha256"]))
        if digest(bits) != part["bitmap_sha256"]:
            raise ValueError("Uncompressed scope bitmap differs")
        while offset < len(ordered) and ordered[offset] <= part["last"]:
            bit = ordered[offset] - part["first"]
            if bit < 0 or not (bits[bit // 8] & (1 << (bit % 8))):
                raise ValueError("Ineligible or unbound release ordinal")
            offset += 1
    if offset != len(ordered):
        raise ValueError("Incomplete scope coverage")


def caches(rawdir, archive, ids):
    before = json.loads(checked(archive / "raw-before.json", BEFORE))
    after = json.loads(checked(archive / "raw-after.json", AFTER))
    for k, h in (("lpsn_gss.csv", GSS), ("bacdive_strains.json", RAW)):
        if not all(s["scientific"][k]["sha256"] == h for s in (before, after)):
            raise ValueError("Historical scientific input guard differs")
    result = {}
    for rid in ids:
        key = f"lpsn/api_cache/{rid}.json"
        a, b = (s["caches_or_derived"].get(key) for s in (before, after))
        if a != b:
            raise ValueError("Historical LPSN cache guards disagree")
        if not a:
            result[rid] = dict(status="no_guarded_cache")
            continue
        data = checked(rawdir / key, a["sha256"])
        if len(data) != a["bytes"]:
            raise ValueError("Archived cache size differs")
        result[rid] = dict(status="verified", sha256=a["sha256"], path=key,
                           **authority_record(json.loads(data), rid))
    return result


def compressed(doc):
    dest = io.BytesIO()
    with gzip.GzipFile(fileobj=dest, mode="wb", compresslevel=5, mtime=0) as stream:
        with io.TextIOWrapper(stream, encoding="utf-8") as writer:
            json.dump(doc, writer, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            writer.write("\n")
    return dest.getvalue()


def run(a, selected):
    kg = a.kg / "data"
    release = physical(kg / "merged/20260929/merged-kg_edges.tsv", MEMBER, selected=selected)
    if not release or (selected is None and len(release) != 62096):
        raise ValueError("Wrong eligible physical population")
    producer = physical(kg / "transformed/bacdive/edges.tsv", PRODUCER, strains=release if selected else None)
    if producer.keys() != release.keys():
        raise ValueError("Producer/release membership differs")
    eligible(a.scope, (v[0] for v in release.values()))
    names, gss = gss_index(checked(kg / "raw/lpsn_gss.csv", GSS))
    source = defaultdict(list)
    for i, rec in iter_records(kg / "raw/bacdive_strains.json"):
        bid = str(rec["General"]["BacDive-ID"])
        if bid in release:
            target = release[bid][2]["object"].split(":")[1]
            source[bid].append(source_record(i, rec, target, names, gss))
    rows, used = [], set()
    counts = Counter()
    field_dois, pub_dois, list_dois = set(), set(), set()
    roles = Counter()
    for bid, (ordinal, row_sha, fields) in release.items():
        pnum, psha, populated = producer[bid]
        if fields != populated:
            raise ValueError("Populated producer columns differ from physical original")
        target = fields["object"].split(":")[1]
        used.add(target)
        raw = source[bid]
        for rec in raw:
            used.update(k for hit in rec["gss_matches"] for k in hit["chain"])
            roles.update(x["role"] for x in rec["record_doi_occurrences"])
        state = raw[0]["disposition"] if len(raw) == 1 else ("absent_raw" if not raw else "ambiguous_raw_owner")
        own = set()
        if state in MATCHED:
            for item in raw[0]["field_references"]:
                if len(item["candidates"]) == 1:
                    own.update(item["candidates"][0]["doi_keys"])
        field_dois.update(own)
        counts[state] += 1
        oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                            row_number=ordinal, row_sha256=row_sha)
        rows.append(dict(ordinal=ordinal, occurrence_id=oid, row_sha256=row_sha, bacdive_id=int(bid),
                         producer_ordinal=pnum, producer_row_sha256=psha, release_publications=fields.get("publications"),
                         target=target, source_disposition=state, unique_field_owner_doi_keys=sorted(own), raw_records=raw))
    authorities = caches(kg / "raw", a.archive, used)
    pub = json.loads(gzip.decompress(checked(a.publications, PUBLICATIONS)))["originals"]
    graph = defaultdict(list)
    for r in pub:
        rid = r["taxon"].split(":")[1]
        if rid in used:
            graph[rid].append({k: r[k] for k in ("ordinal", "occurrence_id", "row_sha256", "publication", "route")})
    for rid, authority in authorities.items():
        authority["gss_row"] = gss.get(rid)
        authority["released_publication_occurrences"] = graph[rid]
    status = Counter()
    for row in rows:
        auth = authorities[row["target"]]
        status["verified_endpoint_cache"] += auth["status"] == "verified"
        for field, out in (("publication_doi", pub_dois), ("ijsem_list_doi", list_dois)):
            if auth.get(field):
                status[field] += 1
                out.add(str(auth[field]).lower())
        status["publication_text"] += bool(auth.get("publication_text"))
        status["publication_pmid"] += bool(auth.get("publication_pmid"))
        status["unique_field_doi"] += bool(row["unique_field_owner_doi_keys"])
        status["field_database_doi"] += DATABASE_DOI in row["unique_field_owner_doi_keys"]
    summary = dict(originals=len(rows), distinct_targets=len({r["target"] for r in rows}),
                   dispositions=dict(counts), source_occurrences=dict(status), record_doi_mentions=dict(roles),
                   distinct_field_doi_keys=len(field_dois), distinct_endpoint_publication_dois=len(pub_dois),
                   distinct_endpoint_list_dois=len(list_dois), scientific_review_credit=0)
    return dict(inputs=dict(release=MEMBER, release_manifest=RELEASE, producer=PRODUCER, raw=RAW, gss=GSS,
                            scope=SCOPE, raw_before=BEFORE, raw_after=AFTER, lpsn_publications=PUBLICATIONS),
                summary=summary, originals=rows, lpsn_sources=authorities)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for opt in ("kg", "scope", "archive", "publications", "out"):
        cli.add_argument("--" + opt, type=Path, required=True)
    cli.add_argument("--ordinal", type=int, required=True, help="Pilot ordinal from the private enrollment")
    cli.add_argument("--verified-pilot", type=Path)
    a = cli.parse_args()
    if a.verified_pilot:
        saved = checked(a.verified_pilot, PILOT)
        confirm_saved_pilot(a.verified_pilot, saved)
        prior = json.loads(gzip.decompress(saved))
        if [r["ordinal"] for r in prior["originals"]] != [a.ordinal]:
            raise ValueError("Different single-original enrollment")
        result = run(a, None)
        if ([r for r in result["originals"] if r["ordinal"] == a.ordinal] != prior["originals"]
                or any(result["lpsn_sources"][k] != v for k, v in prior["lpsn_sources"].items())
                or prior["inputs"] != result["inputs"]):
            raise ValueError("Full failed to reproduce verified pilot")
    else:
        result = run(a, a.ordinal)
    publish(a.out, compressed(result))
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
