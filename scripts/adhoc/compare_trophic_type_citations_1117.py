"""Add mapped BacDive ecological nutrition-type citations to both 1,117 DOI rosters.

Inputs are the pinned source/classification and the 285-column predecessor,
the physical index, the prior halophily delta, and the actual review cohorts.
Outputs are private signed pair, source-candidate and per-key tables. 2026-12-14.
"""

from bacdive_trophic_type_citation_paths import PILOT_DOI
from compare_halophily_citations_1116 import Layer, main

TROPHIC = Layer(
    name="trophic_type",
    predecessor_name="halophily",
    source_pins={
        "pilot": ("79ca22ca99c069abd25cfe8c5bee5579b66f183f7b43a246f1685c6cb6e9976c",
                  "e471ab42a927f807d3caa30777d2909559ee62501e150cd273254fe48556d1f7"),
        "full": ("b1b2d6309e9db3f399bd4dc88c05978e01d169b50f308fdb7383640ebd6cf231",
                 "5ce4c4d8127572f0041c74315bd04c5f096291b329f637d9844924c90d9dd8e5"),
    },
    cohort="non-subclass-predicate-coverage-1117-20261214/cohort.sqlite",
    cohort_sha="417deea56178c7d93fa6479c028baca416e5b8755acc1759a01d8a5c27d6a676",
    rosters="bacdive-halophily-doi-coverage-1117-20261214",
    prefix_pins={"registered": "3e5fec8ec1c75de2f54d66825b742ce6aa6796122b42079368af8e4c977615e9",
                 "publisher-inclusive": "87001e97aff4045c1b573bbc39fc4c3b0dd8c1f3f2c30c491101e83c402e0118"},
    pilot_doi=PILOT_DOI,
    additional_prior=("bacdive-halophily-citation-coverage-1116-20261214/comparison/full/candidate-pairs.tsv",
                      "11c54fcdf59de66e6b4de60e9d55256ce8ae7564df595a4e4d6d5ed12d0d5999"),
)


if __name__ == "__main__":
    main(TROPHIC, __doc__)
