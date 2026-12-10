"""Replay one registered API ZYM well and its BacDive result for assay-metadata #22.

Inputs: pinned historical KG checkout, authentic kit JSON and BacDive record in original KG data.
Outputs: private native TSVs and a receipt with identity-preserving tallies. 2026-12-10.
"""

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_pal_assay_metadata_20261209 as previous  # noqa: E402

CANDIDATE = "f6d1847ffbbeca8f7e8079595fbc6f59b5307724122cd28000c0cc7019d9f4c9"
RAW = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
METPO = "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63"
FIXTURE = "825c3f673b50bf2ed98e7046626cd1cd3013be44e5f9dacd1777be7f62a2778a"
CURRENT = "eea874265c1a08d02aa84ed55f61350b30eb4407"
REPAIR = "61576d270cc100997dd9c8950f3aea3fdfd38f39"
CURRENT_FIXTURE = "45dd80ed83d899daca98e4f7f1f5b082707d97bf12f79c847f9ed46a904beba6"
KIT, WELL = "API zym", "Valine arylamidase"
ASSAY = "kgmicrobe.assay:API_zym_Valine_arylamidase"
SUBJECT = "kgmicrobe.strain:bacdive_14702"
EC, GO = "EC:3.4.11.6", "GO:0070006"
TARGETS = {EC, GO}
SIGN = "METPO:2000303"
FILE = "assay_kits_simple.json"


def original_record(source, start, size):
    """Authenticate the complete original and extract the indexed record from the same bytes."""
    hasher = hashlib.sha256()
    selected = bytearray()
    offset = 0
    with source.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            hasher.update(block)
            end = offset + len(block)
            if start < end and offset < start + size:
                selected.extend(block[max(start - offset, 0) : min(start + size, end) - offset])
            offset = end
    previous.require(hasher.hexdigest() == RAW and len(selected) == size, "Wrong raw record span")
    return json.loads(selected), previous.digest(selected)


def read_record(source):
    record, sha = original_record(source, 204417156, 71623)
    general = record["General"]
    well = record["Physiology and metabolism"][KIT]
    (reference,) = [row for row in record["Reference"] if row["@id"] == well["@ref"]]
    previous.require(
        general["BacDive-ID"] == 14702 and well[WELL] == "-" and reference["@id"] == 120528,
        "Wrong strain or well",
    )
    return {
        "General": {"BacDive-ID": general["BacDive-ID"]},
        "Physiology and metabolism": {KIT: {"@ref": well["@ref"], WELL: well[WELL]}},
        "Reference": [reference],
    }, sha


def setup_sources(code, kg_data, revision):
    previous.require(
        revision in {previous.KG_REV, CURRENT, REPAIR}
        and previous.git(code, "rev-parse", "HEAD").decode().strip() == revision,
        "Wrong requested KG revision",
    )
    snapshot = json.loads(
        previous.checked(kg_data / previous.ATTEMPT / "code-before.json", previous.CODE)
    )
    if revision == previous.KG_REV:
        for name, entry in snapshot.items():
            if name.startswith("kg_microbe/") and name.endswith(".py"):
                previous.checked(code / name, entry["sha256"])
    else:
        previous.require(
            not previous.git(code, "status", "--porcelain", "--", "kg_microbe", "tests")
            and previous.git(code, "merge-base", CURRENT, revision).decode().strip() == CURRENT
            and set(
                previous.git(code, "diff", "--name-only", CURRENT, revision, "--", "kg_microbe")
                .decode()
                .splitlines()
            )
            <= {"kg_microbe/transform_utils/bacdive/bacdive.py"},
            "Expected clean maintained producer or only the reviewed BacDive change",
        )
    for name, sha in previous.RAW_GUARDS.items():
        guard = json.loads(previous.checked(kg_data / previous.ATTEMPT / name, sha))
        previous.require(
            guard["scientific"][FILE]["sha256"] == previous.BASE_SHA
            and guard["scientific"]["bacdive_strains.json"]["sha256"] == RAW
            and guard["scientific"]["metpo-properties.tsv"]["sha256"] == METPO
            and guard["caches_or_derived"]["go.db"]["sha256"] == previous.GO_DB,
            "Historical raw guard mismatch",
        )
    fixture = code / "tests/test_bacdive_run_references.py"
    return authenticated_fixture(fixture, FIXTURE if revision == previous.KG_REV else CURRENT_FIXTURE)


def authenticated_fixture(path, expected):
    """Compile the bytes authenticated by this read. Retain the real resource base."""
    return compile(previous.checked(path, expected), str(path), "exec")


def fixture_runner(driver):
    namespace = {"__name__": "bacdive_replay_fixture", "__file__": driver.co_filename}
    exec(driver, namespace)
    return namespace["_run_fixture"]


def select_kit(doc, phase):
    kit = doc["api_kits"][0]
    well = kit["wells"][6]
    previous.require((kit["kit_name"], well["name"]) == (KIT, WELL), "Wrong well")
    return doc if phase == "all-kits" else {"api_kits": [{**kit, "wells": [well]}]}


def run_native(args, selection, record):
    return run_native_records(args, selection, [record])


def run_native_records(args, selection, records):
    """Pass the selected records together through the ordinary BacDive producer."""
    import pytest

    code, raw = args.kg_code, args.kg_data / "data/raw"
    fixture = setup_sources(code, args.kg_data, args.kg_revision)
    sys.path.insert(0, str(code))
    os.environ["KG_SEMSQL_BUILD"] = "off"
    # The selected assay data and METPO source reopen from new, private regular files.
    metpo = previous.checked(raw / "metpo-properties.tsv", METPO)
    (args.out / "metpo-properties.tsv").write_bytes(metpo)
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(args.out)
    from kg_microbe.transform_utils.bacdive.bacdive import BacDiveTransform
    from kg_microbe.utils.mapping_file_utils import (
        load_assay_kit_mappings,
        load_metpo_enzyme_mappings,
    )

    original_run = BacDiveTransform.run
    previous.require(
        Path(original_run.__code__.co_filename).resolve().is_relative_to(code),
        "Wrong producer import",
    )

    def run_with_registered_well(producer, **kwargs):
        chosen = Path(producer.input_base_dir) / FILE
        chosen.write_text(json.dumps(selection))
        # Give the KG reader an immutable private snapshot of the verified GO authority.
        go_path = chosen.parent / "go.db"
        with (raw / "go.db").open("rb") as source, go_path.open("xb") as dest:
            shutil.copyfileobj(source, dest, length=4 * 1024 * 1024)
        producer.assay_raw_data = None
        producer.go_authority = None
        producer.assay_kit_mappings = load_assay_kit_mappings(chosen)
        producer.metpo_enzyme_mappings = load_metpo_enzyme_mappings()
        previous.require(producer.metpo_enzyme_mappings["-"]["curie"] == SIGN, "Wrong sign mapping")
        try:
            result = original_run(producer, **kwargs)
            previous.require(
                producer.go_authority.authority_sha256 == previous.GO_DB, "Wrong GO authority"
            )
            return result
        finally:
            go_path.unlink()  # This invocation's private scratch copy.

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(BacDiveTransform, "run", run_with_registered_well)
        fixture_runner(fixture)(args.out, mp, records)


def native(args):
    expected = previous.BASE_SHA if args.arm == "baseline" else CANDIDATE
    doc = json.loads(previous.checked(args.kit, expected))
    selection = select_kit(doc, args.phase)
    record, span_sha = read_record(args.kg_data / "data/raw/bacdive_strains.json")
    run_native(args, selection, record)
    base = args.out / "transformed/bacdive"
    graph = {}
    selected = {}
    for name in ("edges", "nodes"):
        content = (base / f"{name}.tsv").read_bytes()
        lines = content.splitlines(keepends=True)
        # Keep every row and the native file hash for later multiset comparison.
        header = lines[0].decode().rstrip("\r\n").split("\t")
        table = [
            dict(zip(header, v.decode().rstrip("\r\n").split("\t"), strict=True)) for v in lines[1:]
        ]
        graph[name] = {"sha256": previous.digest(content), "rows": len(table)}
        if name == "edges":
            rows = [
                r
                for r in table
                if r["subject"] == ASSAY
                or (r["subject"] == SUBJECT and r["object"] in TARGETS | {ASSAY})
            ]
        else:
            rows = [r for r in table if r["id"] == ASSAY]
        selected[name] = rows
    return {
        "kg_revision": args.kg_revision,
        "historical_guard": previous.CODE if args.kg_revision == previous.KG_REV else None,
        "kit_sha256": expected,
        "bacdive_sha256": RAW,
        "record_sha256": span_sha,
        "record_index": 14645,
        "field_pointer": "/14645/Physiology and metabolism/API zym/Valine arylamidase",
        "field_value": "-",
        "field_ref": 120528,
        "phase": args.phase,
        "arm": args.arm,
        "graph": graph,
        "selected": selected,
        "scientific_credit": 0,
    }


def read_private(path, expected):
    """Check the same descriptor's bytes, privacy and continued association with the path."""
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        previous.require(
            stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600,
            "Private receipt must be a mode-0600 regular file",
        )
        previous.require(stream.read() == expected, "Receipt bytes differ")
        current = path.lstat()
        previous.require(
            os.path.samestat(info, current) and current.st_mode == info.st_mode,
            "Receipt path changed during readback",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg-code", "kg-data", "kit", "out"):
        parser.add_argument(f"--{name}", type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--arm", choices=("baseline", "candidate"), required=True)
    parser.add_argument("--kg-revision", default=previous.KG_REV)
    parser.add_argument("--phase", choices=("one-well", "all-kits"), required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(mode=0o700)
    encoded = (json.dumps(native(args), sort_keys=True, indent=2) + "\n").encode()
    path = args.out / "receipt.json"
    from prepare_bacdive_citation_20261208 import save_once

    save_once(path, encoded)
    read_private(path, encoded)
    print(previous.digest(encoded))


if __name__ == "__main__":
    main()
