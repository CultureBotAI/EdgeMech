"""Join frozen native DOI positions to retained MED, Crossref and DataCite metadata, 2026-12-13.

Inputs: a pinned JSON manifest and its local source files. Outputs: private, deterministic
position/work ledgers and a disjoint coverage summary. No network, credit or DOI reassignment.

The manifest may include printed_publisher_projections keyed by the exact native literal.
Each declaration pins path and sha256 of a publication-bibliographic-identity/1 projection,
the publisher name, its DOI-bearing first-party publisher_pdf_url, and first_page_header
with path and sha256 of the observed first-page masthead and adjacent complete title. The
header uses contiguous L1@P0, L2@P0, ... page/line locators. This upgrades an already indexed
same-work redirect only after checking the primary title, PMID, printed DOI and redirect target.
"""

import argparse
import csv
import gzip
import hashlib
import html
import io
import json
import re
import tempfile
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.dataset as ds
from bacdive_citation_json_20261208 import load_artifact_json
from bacdive_literal_identity_supplement_20261213 import COLUMNS as SUPPLEMENT_COLUMNS
from bacdive_literal_identity_supplement_20261213 import Supplement
from bacdive_publisher_printed_identity_20261213 import printed_identities

from edgemech.storage.parquet import file_hash

MED = "record_index bacdive_id pointer role reference_id literal_doi native_title_sha256 native_pmid med_pmid med_position title_status pmid_status other_title_doi reciprocal".split()
COMMON = "record_index bacdive_id pointer role reference_id literal_doi native_title_sha256 native_pmid".split()
CROSS = "exact_responses type_count named_types title_count provider_title_sha256 title_outcome type_scope alias_scope".split()
META = "identity_class med_sources_json crossref_sources_json datacite_type datacite_specific_type datacite_url datacite_locator duplicate_evidence".split()
POSITION = MED + ["raw_doi", "start_char", "end_char"] + CROSS + META + SUPPLEMENT_COLUMNS
KEY = (
    [
        "literal_doi",
        "positions",
        "numbered",
        "bibliography",
        "raw_spellings_json",
        "med_title_outcomes_json",
        "crossref_title_outcomes_json",
    ]
    + META
    + SUPPLEMENT_COLUMNS
)
CLASSES = ("unique_med", "one_work_two_med_pmids", "crossref", "datacite_dataset", "unresolved")
DUP = "multiple_med_identities"
RESIDUAL = "no_retained_med_title"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def title_hash(value):
    if not value:
        return ""
    text = re.sub(
        r"</?(?:i|b|sup|sub|em|strong|italic|bold)>", "", html.unescape(value), flags=re.I
    )
    text = " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))
    return hashlib.sha256(text.encode()).hexdigest() if text else ""


def text_open(path):
    return (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8", newline="")


def table(path, columns):
    with text_open(path) as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        require(
            reader.fieldnames
            and len(set(reader.fieldnames)) == len(reader.fieldnames)
            and set(columns) <= set(reader.fieldnames),
            f"Missing or repeated headers in {path}",
        )
        for row in reader:
            require(None not in row and None not in row.values(), f"Broken TSV record: {path}")
            yield row


def checked(path, digest):
    require(file_hash(path) == digest, f"Digest mismatch: {path}")
    return path


def data_inputs(manifest, expected, root):
    specs = load_artifact_json(checked(manifest, expected).read_bytes())
    paths = {k: checked(root / v["path"], v["sha256"]) for k, v in specs["files"].items()}
    archives = {s["sha256"]: checked(root / s["path"], s["sha256"]) for s in specs["med_sources"]}
    med_info = load_artifact_json(paths["med_summary"].read_bytes())
    first = med_info["med_zip_sha256"]
    require(set(archives) == {first, *med_info["additional_med_sha256"]}, "MED archive pins differ")
    require(med_info["position_sha256"] == specs["files"]["native"]["sha256"], "Wrong native input")
    printed = printed_identities(root, specs.get("printed_publisher_projections", {}), title_hash)
    return paths, archives, first, med_info, printed


def med_records(archives, dois):
    by_doi = defaultdict(dict)
    for digest, path in archives.items():

        def add_page(data, name):
            for i, item in enumerate(json.loads(data)["resultList"]["result"]):
                doi = (item.get("doi") or "").strip().lower()
                if item.get("source") != "MED" or doi not in dois or not item.get("id"):
                    continue
                title = item.get("title")
                token = title_hash(title)
                if token:
                    pmid = str(item["id"])
                    loc = f"sha256:{digest}{name}#{i}"
                    by_doi[doi].setdefault(
                        (pmid, token), {"pmid": pmid, "title": title, "source": loc}
                    )

        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                members = sorted(m for m in archive.namelist() if m.lower().endswith(".json"))
                require(
                    members and len(set(members)) == len(members), f"Invalid MED archive: {path}"
                )
                for member in members:
                    add_page(archive.read(member), "/" + member)
        else:
            add_page(path.read_bytes(), "")
    return by_doi


def retained_crossref(response):
    if "body" in response:
        require(response.get("status") == 200, "Failed Crossref wrapper")
        response = response["body"]
    require(
        isinstance(response, dict) and response.get("status") == "ok",
        "Invalid retained Crossref response",
    )
    mode = response.get("message-type")
    message = response.get("message")
    require(
        mode in ("work", "work-list") and isinstance(message, dict),
        "Invalid retained Crossref message",
    )
    items = [message] if mode == "work" else message.get("items")
    require(isinstance(items, list), "Missing retained Crossref items")
    return mode, items


def check_crossref_item(source, locator, projection):
    mode, items = source
    require(mode == locator["mode"], "Retained Crossref message mode differs")
    for k in ("item", "title_index"):
        require(re.fullmatch(r"0|[1-9][0-9]*", locator[k]), "Invalid retained Crossref index")
    index, title_index = int(locator["item"]), int(locator["title_index"])
    require(
        index < len(items) and isinstance(items[index], dict),
        "Retained Crossref item index is absent",
    )
    item = items[index]
    doi = item.get("DOI")
    titles = item.get("title", [])
    require(isinstance(titles, list), "Invalid retained Crossref primary title array")
    require(title_index < max(len(titles), 1), "Retained primary title index is absent")
    title = titles[title_index] if titles else None
    require(
        isinstance(doi, str)
        and doi.strip().lower() == locator["doi"]
        and doi == projection["raw_doi"]
        and (item.get("type") or "") == locator["category"]
        and title == projection["raw_title"]
        and (title is None or isinstance(title, str)),
        "Retained Crossref own DOI, type or primary title disagrees",
    )


def crossref_sources(paths, selected, root):
    raw = {}
    with text_open(paths["crossref_items"]) as file:
        for line in file:
            r = json.loads(line)
            if r["doi"] in selected:
                identity = (r["path"], r["mode"], str(r["item"]), str(r["title_index"]), r["doi"])
                require(identity not in raw, "Duplicate Crossref item/title locator")
                raw[identity] = r
    groups = defaultdict(list)
    seen = set()
    response_pins = {}
    responses = {}
    cols = "path digest doi mode item title_index category title_hash proof_path request_evidence".split()
    for r in table(paths["crossref_locators"], cols):
        if r["doi"] not in selected:
            continue
        key = tuple(r[k] for k in ("path", "mode", "item", "title_index", "doi"))
        proof = (key, r["proof_path"], r["request_evidence"])
        require(key in raw and proof not in seen, "Missing or repeated exact Crossref evidence")
        seen.add(proof)
        if r["path"] not in response_pins:
            path = checked(root / r["path"], r["digest"])
            response_pins[r["path"]] = r["digest"]
            if r["digest"] not in responses:
                responses[r["digest"]] = retained_crossref(load_artifact_json(path.read_bytes()))
        require(
            response_pins[r["path"]] == r["digest"], "Conflicting digest for retained Crossref file"
        )
        item = raw[key]
        check_crossref_item(responses[r["digest"]], r, item)
        require(
            (item["category"] or "") == r["category"]
            and title_hash(item["raw_title"]) == r["title_hash"],
            "Crossref source title or type disagreement",
        )
        require(
            r["proof_path"]
            and r["request_evidence"]
            and re.fullmatch(r"[0-9a-f]{64}", r["digest"]),
            "Incomplete Crossref source evidence",
        )
        groups[r["doi"]].append(
            {
                "path": r["path"],
                "sha256": r["digest"],
                "item": r["item"],
                "title_index": r["title_index"],
                "type": r["category"],
                "title": item["raw_title"],
                "request": r["request_evidence"],
                "proof": r["proof_path"],
            }
        )
    return groups


def datasets(path, selected):
    with text_open(path) as handle:
        replay = load_artifact_json(handle.read())
    regs = replay["registrations"]
    requests = replay["requested_dois_by_page"]
    population = [key for keys in requests.values() for key in keys]
    require(
        len(population) == len(regs) == replay["frozen_cohort"] == replay["selected"]
        and set(population) == set(regs),
        "DataCite cohort mismatch",
    )
    require(
        set(requests) == set(replay["page_sha256"])
        and len(requests) == replay["expected_full_pages"],
        "DataCite page census disagrees",
    )
    result = {}
    for name, requested in requests.items():
        if selected is not None and not selected.intersection(requested):
            continue
        require(re.fullmatch(r"page-\d+", name), "Invalid DataCite page name")
        page = checked(path.parent / (name + ".json"), replay["page_sha256"][name])
        returned = set()
        for i, item in enumerate(json.loads(page.read_bytes())["data"]):
            doi = item["id"]
            attr = item["attributes"]
            require(
                doi in requested and doi not in returned and attr["doi"] == doi,
                "Mismatched DataCite item",
            )
            returned.add(doi)
            reg = regs[doi]
            m = re.fullmatch(r"10\.60712/si-id(\d+)\.\d+", doi)
            require(
                m
                and reg["landing_id_matches"] is True
                and reg["resource_type_general"]
                == attr["types"]["resourceTypeGeneral"]
                == "Dataset"
                and reg["registered_url"]
                == attr["url"]
                == "https://straininfo.dsmz.de/strain/" + m[1],
                "Inconsistent DataCite type or strain landing",
            )
            if selected is None or doi in selected:
                result[doi] = (
                    "Dataset",
                    attr["types"]["resourceType"],
                    attr["url"],
                    f"{name}.json#/data/{i}@sha256:{replay['page_sha256'][name]}",
                )
        require(returned == set(requested), "Missing DataCite response item")
    return result


def native_positions(path, selected):
    fields = "record_index bacdive_id pointer role reference_id raw_token normalized_doi start_char end_char".split()
    eligible = ds.field("role").isin(["reference_doi", "bibliography_doi"])
    if selected is not None:
        eligible = eligible & ds.field("normalized_doi").isin(sorted(selected))
    rows = {}
    for batch in ds.dataset(path).to_batches(columns=fields, filter=eligible):
        for index, record, ptr, role, ref, raw, doi, start, end in zip(
            *[c.to_pylist() for c in batch.columns], strict=True
        ):
            key = (str(index), ptr)
            require(
                key not in rows and ptr.startswith(f"/{index}/"),
                "Repeated or invalid native pointer",
            )
            require(
                raw.strip().lower() == doi and start == 0 and end == len(raw),
                "Raw DOI token or span disagrees",
            )
            rows[key] = (str(record), role, str(ref or ""), doi, raw, start, end)
    return rows


def check_cross(row, items):
    hashes = {title_hash(x["title"]) for x in items} - {""}
    types = {x["type"] for x in items} - {""}
    require(
        len(hashes) <= 1 and len(types) <= 1,
        "Conflicting Crossref title or type requires an explicit disposition",
    )
    ht = next(iter(hashes), "")
    typ = next(iter(types), "")
    require(
        (
            row["exact_responses"],
            row["type_count"],
            row["named_types"],
            row["title_count"],
            row["provider_title_sha256"],
        )
        == (str(len({i["sha256"] for i in items})), str(len(types)), typ, str(len(hashes)), ht),
        "Crossref response population mismatch",
    )
    outcome = "title_matches" if ht == row["native_title_sha256"] else "title_differs"
    if not items:
        outcome = "no_eligible_exact_response"
    elif not ht:
        outcome = "exact_response_no_primary_title"
    elif not row["native_title_sha256"]:
        outcome = "native_title_missing"
    scope = {"journal-article": "journal_article", "": "no_response"}.get(typ, typ)
    require(
        row["title_outcome"] == outcome and row["type_scope"] == scope, "Crossref status mismatch"
    )


def med_class(row, records, first, duplicate, duplicate_locator):
    status = row["title_status"]
    if status == RESIDUAL:
        require(
            not records and not row["med_pmid"] and not row["med_position"],
            "Unacknowledged MED evidence",
        )
        return None, ""
    if status == DUP:
        idx = duplicate["raw_record_index"]
        pmids = {
            f"/{idx}/External links/literature/{r['index']}/DOI": r["pmid"]
            for r in duplicate["source_items"]
        }
        require(
            duplicate["result"] == "one_publication_two_indexed_pmids"
            and duplicate["doi"] == row["literal_doi"]
            and row["bacdive_id"] == str(duplicate["bacdive_id"])
            and len(records) == len(pmids) == 2
            and {p for p, _ in records} == set(pmids.values())
            and {h for _, h in records} == {row["native_title_sha256"]}
            and pmids.get(row["pointer"]) == row["native_pmid"]
            and not row["med_pmid"]
            and not row["med_position"],
            "Two-PMID evidence differs from the native item or MED",
        )
        return "one_work_two_med_pmids", duplicate_locator
    require(len(records) == 1, "Unique MED status disagrees with source identities")
    (pmid, h), item = next(iter(records.items()))
    loc = row["med_position"]
    if not loc.startswith("sha256:"):
        loc = f"sha256:{first}/{loc}"
    expected = (
        "title_missing"
        if not row["native_title_sha256"]
        else ("title_matches" if h == row["native_title_sha256"] else "title_differs")
    )
    require(
        (pmid, item["source"], expected) == (row["med_pmid"], loc, status),
        "Wrong MED locator, PMID or title",
    )
    return "unique_med", ""


def emit(root, manifest, digest, stage, selected):
    paths, archives, first, info, printed = data_inputs(manifest, digest, root)
    supplement = Supplement(paths, selected, title_hash, printed)
    native = native_positions(paths["native"], selected)
    require(native, "Empty native selection")
    keys = {v[3] for v in native.values()}
    require(selected is None or keys == selected, "Unknown pilot DOI")
    meds = med_records(archives, keys)
    cr = crossref_sources(paths, keys, root)
    dc = datasets(paths["datacite"], selected)
    duplicate = load_artifact_json(paths["duplicate"].read_bytes())
    duplicate_locator = "sha256:" + file_hash(paths["duplicate"])
    for evidence in duplicate["source_evidence"]:
        fname = Path(evidence["file"])
        require(fname.name == evidence["file"], "Invalid duplicate-work evidence path")
        checked(paths["duplicate"].parent / fname, evidence["sha256"])
    residual = {}
    for r in table(paths["crossref_positions"], COMMON + CROSS):
        if selected is None or r["literal_doi"] in selected:
            at = (r["record_index"], r["pointer"])
            require(at not in residual, "Repeated residual position")
            residual[at] = tuple(r[k] for k in COMMON + CROSS)
    evidence = {}
    aggregates = {}
    pos_count = Counter()
    key_supplements = {}
    final_positions = Counter()
    roles = Counter()
    binary = (stage / "positions.tsv.gz").open("wb")
    with (
        binary,
        gzip.GzipFile(fileobj=binary, mode="wb", mtime=0, filename="") as gz,
        io.TextIOWrapper(gz, encoding="utf-8", newline="") as handle,
    ):
        writer = csv.DictWriter(handle, fieldnames=POSITION, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for r in table(paths["med_positions"], MED):
            doi = r["literal_doi"]
            if selected is not None and doi not in selected:
                continue
            at = (r["record_index"], r["pointer"])
            raw = native.pop(at, None)
            require(
                raw
                and raw[:4]
                == tuple(r[k] for k in ("bacdive_id", "role", "reference_id", "literal_doi")),
                "MED position absent from or inconsistent with native inventory",
            )
            r["raw_doi"], r["start_char"], r["end_char"] = raw[4:]
            kind, dup_loc = med_class(r, meds[doi], first, duplicate, duplicate_locator)
            cr_values = residual.pop(at, None)
            require((kind is None) == (cr_values is not None), "Missing or extra residual position")
            response_items = []
            deposit = ("", "", "", "")
            if cr_values is not None:
                require(
                    cr_values[: len(COMMON)] == tuple(r[k] for k in COMMON),
                    "Residual native identity differs",
                )
                r.update(zip(CROSS, cr_values[len(COMMON) :], strict=True))
                response_items = cr.get(doi, [])
                check_cross(r, response_items)
                if doi in dc:
                    require(not response_items, "DataCite/Crossref overlap")
                    deposit = dc[doi]
                    kind = "datacite_dataset"
                else:
                    kind = "crossref" if response_items else "unresolved"
            else:
                require(doi not in dc, "DataCite/MED overlap")
            if doi not in evidence:
                evidence[doi] = [
                    kind,
                    packed(list(meds[doi].values())),
                    packed(response_items),
                    *deposit,
                    dup_loc,
                ]
            require(evidence[doi][0] == kind, "Multiple exclusive identity classes for one DOI")
            r.update(zip(META, evidence[doi], strict=True))
            extra = supplement.take(at, r, kind)
            r.update(zip(SUPPLEMENT_COLUMNS, extra, strict=True))
            final_positions[extra[0]] += 1
            key_extra = extra.copy()
            if extra[1]:
                key_extra[-1] = supplement.key_locator(doi)
            require(
                key_supplements.setdefault(doi, key_extra) == key_extra,
                "Inconsistent supplemental work status",
            )
            writer.writerow(r)
            total, spelling, mt, ct = aggregates.setdefault(
                doi, (Counter(), set(), Counter(), Counter())
            )
            total[r["role"]] += 1
            spelling.add(r["raw_doi"])
            mt[r["title_status"]] += 1
            ct[r.get("title_outcome", "outside_residual")] += 1
            pos_count[kind] += 1
            roles[r["role"]] += 1
    require(
        not native and not residual and set(dc) <= keys,
        "Native, DataCite, or Crossref coverage discrepancy",
    )
    supplement.verify()
    key_count = Counter()
    with (
        (stage / "keys.tsv.gz").open("wb") as binary,
        gzip.GzipFile(fileobj=binary, mode="wb", mtime=0, filename="") as gz,
        io.TextIOWrapper(gz, encoding="utf-8", newline="") as handle,
    ):
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(KEY)
        for doi in sorted(keys):
            totals, raw, mt, ct = aggregates[doi]
            writer.writerow(
                [
                    doi,
                    sum(totals.values()),
                    totals["reference_doi"],
                    totals["bibliography_doi"],
                    packed(sorted(raw)),
                    packed(mt),
                    packed(ct),
                    *evidence[doi],
                    *key_supplements[doi],
                ]
            )
            key_count[evidence[doi][0]] += 1
    if selected is None:
        require(
            len(keys) == info["literal_doi_keys"]
            and sum(pos_count.values()) == info["literal_positions"]
            and roles == info["roles"],
            "Full native coverage differs from the pinned census",
        )
    summary = {
        "inputs_sha256": digest,
        "selected_dois": sorted(selected) if selected else None,
        "positions": sum(pos_count.values()),
        "literal_dois": len(keys),
        "native_roles": roles,
        "final_positions": final_positions,
        "final_keys": Counter(v[0] for v in key_supplements.values()),
        "identity_classes": {k: {"keys": key_count[k], "positions": pos_count[k]} for k in CLASSES},
    }
    (stage / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--inputs-sha256", required=True)
    p.add_argument("--doi", action="append")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    require(not a.output.exists(), "Output already exists")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        emit(a.root, a.inputs, a.inputs_sha256, stage, set(a.doi) if a.doi else None)
        stage.rename(a.output)


if __name__ == "__main__":
    main()
