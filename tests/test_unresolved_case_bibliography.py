"""Verify record-level case links and the positive control before the full case pass."""

import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import join_unresolved_case_bibliography_20261212 as join  # noqa: E402


def pin(root, name, raw):
    (root / name).write_bytes(raw)
    return [name, hashlib.sha256(raw).hexdigest()]


def data(root):
    record = "/31"
    item = record + "/External links/literature/0"
    pmid = "792"
    native = {"item_pointer": item, "record_pointer": record, "native_role": "bibliography", "pmid": pmid,
              "v8_confirmed_doi": "", "pubmed_response_sha256": "b" * 64}
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=native, delimiter="\t")
    writer.writeheader()
    writer.writerow(native)
    inputs = {"items": pin(root, "table.gz", gzip.compress(text.getvalue().encode()))}
    registry = {"item_doi_column": "v8_confirmed_doi", "by_pmid": {pmid: {
        "pubmed_response_sha256": "b" * 64, "native_items": [item], "registry_leads": []}}}
    inputs["registry"] = pin(root, "registry.json", json.dumps(registry).encode())
    inputs["plan"] = pin(root, "plan.json", b'{"rows":[]}')
    roster = {"inputs": {"raw": "d" * 64}, "rows": [{
        "item_pointer": item, "pmid": pmid, "raw_record_pointer": record,
        "source_role": "bibliography", "bacdive_id": 45}]}
    inputs["native"] = pin(root, "native.gz", gzip.compress(json.dumps(roster).encode()))
    cases = []
    physical = []
    for n, role in [(7, "historical_only"), (8, "authored")]:
        entry = {"ordinal": n, "occurrence_id": f"urn:test:{n}", "row_sha256": str(n) * 64, "census_role": role}
        report = {**entry, "raw_bacdive_sha256": "d" * 64, "strains": [
            {"bacdive_id": 45, "records": [{"record_pointer": record}, {"record_pointer": record}]}]}
        path, sha = pin(root, f"report-{n}.json", json.dumps(report).encode())
        cases.append({**entry, "report_path": path, "report_sha256": sha})
        physical.append(f"{n}\t{entry['occurrence_id']}\t{entry['row_sha256']}\t{role}\n")
    inputs["cases"] = pin(root, "cases.json", json.dumps({"originals": cases}).encode())
    inputs["physical"] = pin(root, "exact.tsv", "".join(physical).encode())
    return {"inputs": inputs, "compact_sources": {}, "case_count": 2, "doi_column": "v8_confirmed_doi",
            "expected_selection": {"works": 1, "items": 1, "title_works": 0, "recurrent_works": 0},
            "control": {"ordinal": 7, "pmid": pmid, "item_pointer": item}}


def test_control_gates_other_case_reports(tmp_path):
    config = data(tmp_path)
    join.run(tmp_path, config, "a" * 64, tmp_path, "pilot")
    pilot = tmp_path / "pilot.json"
    saved = pilot.read_bytes()
    pilot.write_bytes(b'{}')
    second = tmp_path / "report-8.json"
    second.rename(tmp_path / "unavailable")
    with pytest.raises(ValueError, match="Saved positive pilot"):
        join.run(tmp_path, config, "a" * 64, tmp_path, "full")
    (tmp_path / "unavailable").rename(second)
    pilot.write_bytes(saved)
    join.run(tmp_path, config, "a" * 64, tmp_path, "full")
    result = json.loads((tmp_path / "full.json").read_bytes())
    assert result["all_matches"] == {"ordinals": 2, "case_item_pairs": 2, "records": 1, "works": 1, "items": 1}
    assert result["by_census_role"]["authored"]["case_item_pairs"] == 1


def test_registry_item_cannot_move_to_a_sibling(tmp_path):
    config = data(tmp_path)
    prior = json.loads((tmp_path / "registry.json").read_bytes())
    prior["by_pmid"]["792"]["native_items"] = ["/31/External links/literature/1"]
    config["inputs"]["registry"] = pin(tmp_path, "registry.json", json.dumps(prior).encode())
    with pytest.raises(ValueError, match="Registry item membership"):
        join.run(tmp_path, config, "a" * 64, tmp_path, "pilot")


@pytest.mark.parametrize("snapshot", ["d", "f"])
def test_compact_case_uses_its_pinned_original(tmp_path, snapshot):
    config = data(tmp_path)
    report = json.loads((tmp_path / "report-7.json").read_bytes())
    report["raw_bacdive_sha256"] = snapshot * 64
    source = pin(tmp_path, "ordinary.json", json.dumps(report).encode())
    compact = {k: report[k] for k in join.IDENTITY}
    compact.update(raw_mentions=[{"pointer": "/31/x"}], field_bindings={}, receipt_sha256={"occurrence": source[1]})
    cases = json.loads((tmp_path / "cases.json").read_bytes())
    path, digest = pin(tmp_path, "compact.json", json.dumps(compact).encode())
    cases["originals"][0].update(report_path=path, report_sha256=digest)
    config["inputs"]["cases"] = pin(tmp_path, "cases.json", json.dumps(cases).encode())
    config["compact_sources"]["7"] = source
    if snapshot == "d":
        join.run(tmp_path, config, "a" * 64, tmp_path, "pilot")
        assert json.loads((tmp_path / "pilot.json").read_bytes())["witnesses"][0]["ordinal"] == 7
    else:
        with pytest.raises(ValueError, match="Different raw BacDive snapshot"):
            join.run(tmp_path, config, "a" * 64, tmp_path, "pilot")


@pytest.mark.parametrize("change", ["snapshot", "record_id"])
def test_identical_offsets_require_same_snapshot_and_record_id(tmp_path, change):
    config = data(tmp_path)
    roster = json.loads(gzip.decompress((tmp_path / "native.gz").read_bytes()))
    if change == "snapshot":
        roster["inputs"]["raw"] = "f" * 64
    else:
        roster["rows"][0]["bacdive_id"] = 46
    config["inputs"]["native"] = pin(tmp_path, "native.gz", gzip.compress(json.dumps(roster).encode()))
    with pytest.raises(ValueError, match="Different .*BacDive"):
        join.run(tmp_path, config, "a" * 64, tmp_path, "pilot")
