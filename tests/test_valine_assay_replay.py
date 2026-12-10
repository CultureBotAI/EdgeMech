"""Check native output scope and duplicate counting for KG-Microbe issue 2157."""

import importlib.util
from collections import Counter
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_valine_assay_replays_20261210.py"
)
spec = importlib.util.spec_from_file_location("valine_replays", SCRIPT)
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)
HEADER = b"subject\tpredicate\tobject\tpublications\n"
WELL = b"strain\tnegative\twell\tsource\n"
CONTROL = b"other\tpositive\tcontrol\tother source\n"
EXPECTED = [("strain", "negative", "well")]


def result(before, after):
    return compare.checked_changes(
        (HEADER, Counter(before)), (HEADER, Counter(after)), [], EXPECTED
    )


def test_only_one_supported_observation_added_and_reordering_harmless():
    assert result([CONTROL, CONTROL], [CONTROL, WELL, CONTROL]) == {
        "unchanged": 2,
        "removed": 0,
        "added": 1,
    }


@pytest.mark.parametrize(
    "after",
    [
        [CONTROL],
        [CONTROL, WELL, WELL],
        [WELL],
        [WELL, CONTROL.replace(b"other source", b"changed")],
    ],
)
def test_missing_duplicate_or_changed_control_does_not_verify(after):
    with pytest.raises(ValueError, match="Unexpected"):
        result([CONTROL], after)


def test_private_receipt_refuses_identical_public_material(tmp_path):
    path = tmp_path / "receipt"
    path.write_bytes(b"same")
    path.chmod(0o644)
    with pytest.raises(ValueError, match="0600"):
        compare.read_private(path, b"same")


def test_later_fixture_replacement_does_not_change_code_or_resource_base(tmp_path):
    import replay_valine_well_20261210 as replay

    path = tmp_path / "driver.py"
    original = b"def _run_fixture():\n    return ('original', __file__)\n"
    path.write_bytes(original)
    driver = replay.authenticated_fixture(path, replay.previous.digest(original))
    other = tmp_path / "other.py"
    other.write_text("raise RuntimeError('unexpected replacement executed')")
    other.replace(path)
    run = replay.fixture_runner(driver)
    assert run() == ("original", str(path))
    assert run.__code__.co_filename == str(path)
    with pytest.raises(ValueError, match="Wrong bytes"):
        replay.authenticated_fixture(path, replay.previous.digest(original))
