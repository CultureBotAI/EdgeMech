# Selected review scope for the September KG-Microbe release

The December 9 scope decision makes **16,044,752 occurrences eligible for review**. It excludes **1,592,683 occurrences** whose subject, predicate, object and primary knowledge source exactly match a tuple in one of the release’s 14 admitted ontology or ontology-stub edge files. The decision applies to all 36 observed predicates and includes tuples also emitted by another producer. An occurrence whose primary source name matches an ontology source remains eligible when its full tuple has no match. There are 1,575 such occurrences.

| Release disposition | Occurrences |
| --- | ---: |
| Eligible for review | 16,044,752 |
| Excluded ontology tuples with `biolink:subclass_of` | 1,401,323 |
| Excluded ontology tuples with `biolink:part_of` or `biolink:has_part` | 35,013 |
| Excluded ontology tuples with other predicates | 156,347 |
| **All release occurrences** | **17,637,435** |

The excluded predicates also include 59,865 occurrences of `biolink:has_chemical_role`.

The production scope is available on M5 in `~/agent-work/EdgeMech/doi-and-scope-20261209/selected-review-scope-v1/`. Each of its 882 compressed bitmaps has one bit for each occurrence in its inclusive ordinal range. A set bit means eligible and a clear bit means excluded. Ordinals start at one and follow the frozen merged edge member. The manifest gives the range and both compressed and decompressed SHA-256 values for every shard. The transfer contained those bitmaps, the manifest and its aggregate verification receipt.

## Source verification

The release archive acceptance receipt identifies the 14 admitted ontology edge files. Their M1 bytes match its source checksums. The ordinal index joins those files to the 882 frozen census partitions, preserves each release occurrence and records a digest for every compressed output shard. An independent implementation read the ontology TSVs as bytes and replayed all 17,637,435 rows of the original merged edge TSV. The final member hash, ordinal order, structural flags and named candidate memberships agreed. The one-shard pilot verified all 20,000 rows before the full run. [Ordinal index builder](../../scripts/adhoc/build_release_scope_index_20261209.py) · [Independent replay](../../scripts/adhoc/verify_release_scope_index_20261209.py)

The selected bitmap passed a second check of every bit against the replayed ordinal index. Its 882 ranges are disjoint and exhaustive, and unused bits in the last byte of each shard are zero. On M5 the verifier reopened all 882 files, recomputed their digests and counts, and reproduced the complete eligible and excluded totals. [Selected scope writer and verifier](../../scripts/adhoc/select_release_review_scope_20261209.py)

| Verified input or result | SHA-256 |
| --- | --- |
| Frozen census manifest | `a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e` |
| September release manifest | `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2` |
| Original merged release edge TSV | `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a` |
| Release ontology file verification | `667070867f17dec5b1e3d1d4394dc99409e1b315d9bc4379fc2dbd69d053f908` |
| Local structural and historical index manifest | `69b39e206edebedf1d06696b87285b879c775e1fd0796c61156c799057a4ecd3` |
| Independent original-member replay | `ad9e8775d81c4aeca648430245b6a63225b55590367fe25b35a2db854d3c7d0e` |
| Selected eligibility manifest | `cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8` |
| Aggregate verification against original ordinal evidence | `3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028` |
| M5 readback from the final deployment path | `829c8abd334fbdae00ec933a12f304d7944664588950fef19cfd0fc629e3ce25` |

## Lookup and baseline status

Run this from a checkout containing the reader. The same command works against the local copy of the selected scope.

```sh
python scripts/adhoc/select_release_review_scope_20261209.py get \
  --index ~/agent-work/EdgeMech/doi-and-scope-20261209/selected-review-scope-v1 \
  --manifest-sha256 cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8 \
  --ordinal 17637435
```

The earlier 1,287-ID historical candidate ledger contains 593 release members. Of those, 468 are eligible and 125 are excluded. All ten occurrences in the separately identified historical quote pilot are eligible and three also occur in the 468. These two evidence sets identify 475 distinct eligible candidates for historical review qualification. Additional sources and the baseline cutoff can change that count. The selected scope awards zero scientific reviews. Assignment to the previously unreviewed and previously assessed queues requires qualification of the complete pre-cutoff evidence inventory.
