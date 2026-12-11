"""The public-return enrollment excludes every predecessor identity component."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_ordinary_census_209_20261211 import disjoint  # noqa: E402


@pytest.mark.parametrize("component", ["ordinal", "occurrence_id", "row_sha256"])
def test_collision_on_any_identity_component_is_rejected(component):
    old = dict(ordinal=1, occurrence_id="a", row_sha256="r")
    new = dict(ordinal=2, occurrence_id="b", row_sha256="s")
    disjoint([old], new)
    with pytest.raises(ValueError, match="Previous or repeated identity"):
        disjoint([old], {**new, component: old[component]})
