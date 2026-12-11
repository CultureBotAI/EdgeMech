"""Exercise one catalogue selection on synthetic source metadata."""

import json
import subprocess
from pathlib import Path

SELECTOR = Path(__file__).parents[1] / "scripts/adhoc/select_assay_reagent_catalogue_identity_20261211.jq"


def select(wells):
    return subprocess.run(
        ["jq", "-ce", "--arg", "subject", "kgmicrobe.assay:Demo_panel_A",
         "--arg", "reagent", "CHEBI:2", "-f", str(SELECTOR)],
        input=json.dumps({"api_kits": [{"kit_name": "Demo panel", "wells": wells}]}),
        text=True, capture_output=True, check=False,
    )


def test_exact_item_and_position():
    item = {"name": "A", "type": ["chemical"], "label": ["example"],
            "chebi_id": ["CHEBI:1", "CHEBI:2"]}
    assert json.loads(select([item]).stdout)["source_pointer"] == "/api_kits/0/wells/0/chebi_id/1"
    assert select([item, item]).returncode != 0
    assert select([{**item, "type": ["enzyme"]}]).returncode != 0
    assert select([{**item, "name": "B"}]).returncode != 0
