import gzip
import hashlib
import importlib
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    (2352, 2269, 6631325, "aa9c9047bc8b1e27f0fe34aebd0bab2dcf8b41cc23f441e68b0a97b796c0d086",
     "e1a35fdbee933c9a0cadf240bd015e48bef7b1f66d3e11eddda5ac0beccc89f0"),
    (2354, 2267, 6633012, "e9c823512333682d15c3ca1c2250b281933064b8fcc3f08b073ea6900339ae4e",
     "ba7b4acd9032ed3f3ef13ba9d15cd044f4d6210c976dab11004e54a18dfb1d59"),
]


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts/adhoc"))
    return importlib.import_module("export_census_record_citation_positions_20261212")


def inputs(reader, tmp_path, monkeypatch, changed=None):
    census, locators, mentions = [], [], []
    for bacdive_id, index, ordinal, suffix, row_hash in CASES:
        occurrence = "urn:kg-microbe:occurrence:v1:" + suffix
        root = f"/{index}/Reference/5"
        mention = dict(bacdive_id=bacdive_id, normalized_doi=reader.CONTROL, role="reference_doi",
                       reference_id="43361", reference_pointer=root, pointer=root + "/doi~1url")
        locator = dict(bacdive_id=bacdive_id, row_number=ordinal, occurrence_id=occurrence)
        role = "authored"
        if changed and bacdive_id == 2352:
            if changed == "pointer":
                mention["pointer"] = mention["reference_pointer"] + "/another-key"
            if changed == "reference_id":
                mention["reference_id"] = "43362"
            if changed == "authored_role":
                role = "authored_and_historical"
            if changed == "row_hash":
                row_hash = "0" * 64
        census.append(f"{ordinal}\t{occurrence}\t{row_hash}\t{role}\n")
        locators.append(locator)
        mentions.append(mention)
    if changed == "swapped_cases":
        locators[0]["bacdive_id"], locators[1]["bacdive_id"] = 2354, 2352
    files = {k: tmp_path / Path(path).name for k, (path, _) in reader.INPUTS.items()}
    files["census_file"].write_text("".join(census))
    pq.write_table(pa.Table.from_pylist(locators + [locators[-1]]), files["locator_file"])
    pq.write_table(pa.Table.from_pylist(mentions), files["mention_file"])
    monkeypatch.setattr(reader, "INPUTS", {
        k: (path, hashlib.sha256(path.read_bytes()).hexdigest()) for k, path in files.items()
    })
    return files


def test_complete_pilot_required_before_any_batch_inputs(reader, tmp_path, monkeypatch):
    inputs(reader, tmp_path, monkeypatch)
    pilot = tmp_path / "pilot.gz"
    reader.main(["--pilot", "--output", str(pilot)])
    raw = gzip.decompress(pilot.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == reader.PILOT_SHA256
    pilot.write_bytes(gzip.compress(raw.replace(b"literal_positions", b"altered_positions")))
    monkeypatch.setattr(reader, "stage_inputs", lambda *_: pytest.fail("opened batch inputs"))
    out = tmp_path / "full.gz"
    with pytest.raises(ValueError, match="Saved pilot checksum"):
        reader.main(["--verified-pilot", str(pilot), "--output", str(out)])
    assert not out.exists()


def test_query_uses_verified_private_copies(reader, tmp_path, monkeypatch):
    sources = inputs(reader, tmp_path, monkeypatch)
    stage = reader.stage_inputs

    def replace_after_staging(connection, private):
        stage(connection, private)
        for original in sources.values():
            original.write_bytes(b"replaced")

    monkeypatch.setattr(reader, "stage_inputs", replace_after_staging)
    out = tmp_path / "pilot.gz"
    reader.main(["--pilot", "--output", str(out)])
    assert hashlib.sha256(gzip.decompress(out.read_bytes())).hexdigest() == reader.PILOT_SHA256


def test_input_tampering_rejected_before_query(reader, tmp_path, monkeypatch):
    files = inputs(reader, tmp_path, monkeypatch)
    files["mention_file"].write_bytes(b"changed")
    out = tmp_path / "pilot.gz"
    with pytest.raises(ValueError, match="input checksum mismatch"):
        reader.main(["--pilot", "--output", str(out)])
    assert not out.exists()


@pytest.mark.parametrize("changed", ["pointer", "reference_id", "authored_role", "row_hash", "swapped_cases"])
def test_physical_control_rejects_wrong_identities(reader, tmp_path, monkeypatch, changed):
    inputs(reader, tmp_path, monkeypatch, changed)
    out = tmp_path / "pilot.gz"
    with pytest.raises(duckdb.Error, match="Physical citation control mismatch"):
        reader.main(["--pilot", "--output", str(out)])
    assert not out.exists()
