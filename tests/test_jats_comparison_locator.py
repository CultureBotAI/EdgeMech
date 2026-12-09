"""Make the recorded cell depend on both its row and column, and on the caption's citation."""

import hashlib
import importlib
from pathlib import Path

import pytest

XML = b"""<article><front><article-meta><article-id pub-id-type="doi">10.1111/a</article-id>
</article-meta></front><body><table-wrap id="t1"><caption><p><xref ref-type="bibr" rid="r1">Earlier study</xref>
</p></caption><table><thead><tr><th>Property</th><th>Focal</th><th><italic>Comparator</italic></th></tr></thead>
<tbody><tr><td>Shape</td><td>oval</td><td>round</td></tr></tbody></table></table-wrap></body>
<back><ref-list><ref id="r1"><pub-id pub-id-type="doi">10.1111/b</pub-id></ref></ref-list></back></article>"""


@pytest.mark.parametrize("before,after,failure", [
    (b"none", b"none", None),
    (b"<tbody>", b'<tbody><tr><td>Other</td><td colspan="2">combined</td></tr>', None),
    (b"<td>oval</td><td>round", b'<td colspan="2">combined', "cover the named column"),
    (b"<th>Focal", b"<th>Comparator", "named column"),
    (b"<td>oval", b'<td rowspan="2">oval', "Merged table cells"),
    (b'rid="r1"', b'rid="r2"', "table caption"),
    (b"<td>Shape", b"<td>Other", "property row"),
])
def test_comparison_table_locator(monkeypatch, before, after, failure):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    locate = importlib.import_module("locate_jats_comparison_cell_20261209").locate
    data = XML.replace(before, after)
    args = (data, hashlib.sha256(data).hexdigest(), "10.1111/a", "t1", "Comparator", "Shape", "10.1111/b")
    if failure:
        with pytest.raises(ValueError, match=failure):
            locate(*args)
    else:
        result = locate(*args)
        assert (result["column_one_based"], result["cell_text"], result["caption_reference_id"]) == (3, "round", "r1")
        assert result["cited_article_body_verified"] is False
        assert result["scientific_review_credit"] == 0


def test_reference_for_different_comparator_stays_at_caption_scope(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    locate = importlib.import_module("locate_jats_comparison_cell_20261209").locate
    data = (XML.replace(b"Earlier study", b"Source for Focal only")
            .replace(b"</p>", b'<xref ref-type="bibr" rid="r2">Source for Comparator</xref></p>')
            .replace(b"</ref-list>", b'<ref id="r2"><pub-id pub-id-type="doi">10.1111/c</pub-id></ref></ref-list>'))
    result = locate(data, hashlib.sha256(data).hexdigest(), "10.1111/a", "t1", "Comparator", "Shape", "10.1111/b")
    assert result["cell_text"] == "round" and result["caption_reference_id"] == "r1"
    assert result["caption_reference_scope"] == "table_caption_only"
    assert result["cited_reference_attributed_to_cell"] is False
