"""Rebase the 313-column native citation roster onto the 1,122 mixed cohort.

Inputs are the sealed 1,120–1,122 cohorts, physical source streams, previous
downloads and current 25-column controls. Output is one verified TSV. 2026-12-14.
"""

from rebase_native_citation_download_1119 import Cutoff, main

VINEGAR = Cutoff(
    doi="10.1099/ijsem.0.001214",
    other=(891003, "urn:kg-microbe:occurrence:v1:2451aaf342ba6d9776d11e336b7d866bafa4fd9e1a22b287e09dc19fc50cd2ef",
           "ad727cf0f3cf69b2b87c3bf26a84730ff3ea0c2944940c312c286f105f6857e2"),
    other_predicate="METPO:2000044",
    deposit=(4397223, "urn:kg-microbe:occurrence:v1:7755fc5362c7fe85efb78c9fef20f4319fd63cf9033baa22469b92ff33ddbfb4",
             "dc96a1cdc38c86761a67f82944427e6691255a9558498c16a96cc1efa849847b"),
    cohorts={1120: "2fc1331912d1843926278346785201226bbedd7fde5182d97e21e4fd161debda",
             1121: "9aa144026fc1dafed3bc6d354a3f404a1cb1e9da4257f5ce3974d8067f7615cb",
             1122: "aae62cbf118918bbdb85ff3830e13d881f0d8bd493f21a2f827accf71106d472"},
    previous_folder="bacdive-trophic-type-doi-coverage-1120-20261214",
    previous_pins={"registered": "7c37f7179b1e9e3fad95a88d22aa4cf70721bef99e3818eab6927db5b85f6210",
                   "publisher-inclusive": "80164254bf2438afebb162eb76bc58f65ee1c0e7f4762d768343fb5582abf390"},
    standard_folder="vinegar-paenibacillus-deposit-non-subclass-doi-1122-20261214",
    standard_pins={"registered": "caaf589b674dbc4cf7cf687c1e8a40f8059c8d0e62737162217e7a2594ef736d",
                   "publisher-inclusive": "9d94963bd2747abc969a9a13cb8f81c132a3d3014181372d20c143d6b30b2c1a"},
)

if __name__ == "__main__":
    main(VINEGAR, __doc__)
