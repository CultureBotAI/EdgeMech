"""A matching morphology in a neighbouring species description cannot support this strain."""

from pathlib import Path

import pytest


def test_own_species_shape_and_type_strain(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    import verify_bacdive_13_malorum_shape_20261209 as case

    target = "Description of Acetobacter malorum sp. nov.\n"
    other = "Description of Acetobacter cerevisiae sp. nov.\nCells are Gram-negative, ellipsoidal, "
    pages = {2: "A. malorum sp. nov.\nLMG 1746T\nA. orleanensis",
             5: "Table 3.\n2, A. malorum sp. nov. (nl1)",
             7: other + "\n" + target + "Cells are Gram-negative, rod-shaped, ",
             8: "type strainis LMG 1746T (lDSM 14337T)"}
    monkeypatch.setattr(case, "document_page", lambda pdf, page: pages[page])
    metadata = {"pdf_bytes": 0, "outline_word_in_paper": "ellipsoidal"}
    with pytest.raises(ValueError, match="Morphology"):
        case.check_paper(b"", metadata)
    pages[7] = target + "Cells are Gram-negative, ellipsoidal, "
    case.check_paper(b"", metadata)
    pages[8] = "type strainis LMG 1746T (lDSM 14338T)"
    with pytest.raises(ValueError, match="type-strain"):
        case.check_paper(b"", metadata)
