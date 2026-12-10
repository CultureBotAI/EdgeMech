"""Protect original multiplicity and signed accounting in the three-target #669 audit."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_capable_unresolved_targets_20261210 as check  # noqa: E402


def previous():
    return {"groups": [
        {"range": "unknown", "source": "a", "native_predicate": p, "raw_object_category_cells": [check.MATERIAL],
         "count": n} for p, n in (("positive", 3), ("negative", 1))
    ] + [{"range": outcome, "source": "a", "native_predicate": "grow", "raw_object_category_cells": [check.GROWTH],
          "count": 3} for outcome in ("unknown", "pass")]}


def test_pilot_counts_only_the_enrolled_unknown_profile():
    check.reconcile(Counter({(check.PLASTIC, "a", "positive"): 3, (check.PLASTIC, "a", "negative"): 1}),
                    previous(), {check.PLASTIC: check.MATERIAL})


def test_swapping_two_signs_cannot_preserve_the_origin():
    with pytest.raises(ValueError):
        check.reconcile(Counter({(check.PLASTIC, "a", "positive"): 1, (check.PLASTIC, "a", "negative"): 3}),
                        previous(), {check.PLASTIC: check.MATERIAL})


def test_two_distinct_media_aggregate_to_one_category_without_losing_rows():
    pos = Counter({(check.PLASTIC, "a", "positive"): 3, (check.PLASTIC, "a", "negative"): 1,
                   ("first", "a", "grow"): 1, ("second", "a", "grow"): 2})
    types = {check.PLASTIC: check.MATERIAL, "first": check.GROWTH, "second": check.GROWTH}
    check.reconcile(pos, previous(), types)
    pos["second", "a", "grow"] -= 1
    with pytest.raises(ValueError):
        check.reconcile(pos, previous(), types)
