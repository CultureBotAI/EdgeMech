"""Keep strain names separate from superscript footnotes in the growth panel."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_oeni_xylose_panel_20261210 import annotated_names  # noqa: E402


def test_split_only_raised_footnote():
    page = """<page xmlns="urn:test">
    <line><word yMin="5" yMax="12">Cine</word><word yMin="3" yMax="8">a</word></line>
    <line><word yMin="5" yMax="12">Sigma</word></line>
    <line><word yMin="5" yMax="12">Species</word><word yMin="5" yMax="12">a</word></line>
    </page>"""
    assert annotated_names(page) == {"Cinea": ("Cine", "a")}
