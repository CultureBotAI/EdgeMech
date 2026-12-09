# One BacDive shape control across two finalized producers

The newer M5 BacDive finalization record names the retained raw strain file and records its full SHA-256, `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`. The September finalization record omits that file from its input list. Both copies of the retained download passed a full-file hash check.

The original shape control at merged occurrence 4,421,356 has exactly one corresponding edge in each finalized producer. The September producer's row 1,727,627 and the M5 producer's row 1,707,631 have identical bytes across all 13 columns. The September merged row agrees on all 13 producer fields. The subject node agrees across all nine fields the two producers share, including identifier, name and category. M5 adds an empty `has_attribute_type` column for this subject. The September merged node also has an empty value there and differs from the September producer on `provided_by`.

The check authenticated the full producer edge and node members on both hosts and the September merged members against their manifests. An ignore-independent recursive scan of `data/merged` on each host found only the September manifest, SHA-256 `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2`. Its BacDive marker matches the September producer. No retained later merged release links the M5 producer to a graph release in those directories. The generating raw version for September remains open. This control adds zero scientific reviews.

The private comparison receipt has SHA-256 `5e68af41b816630569300c846fa0fffe05bb2c7ee22a1e28d33a365551785f00`. Reproduce it with `scripts/adhoc/compare_bacdive_shape_control_producers_20261209.py` using the two pinned checkouts and the M5 read-only SSH connection.
