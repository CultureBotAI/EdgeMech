-- Reconcile stronger same-record alternatives with a frozen census and its
-- direct citation ledger. EdgeMech #321, 2026-12-12. Inputs are tables s, c
-- (ordinal, occurrence_id, row_sha256, role), and direct (ordinal, doi, work).
CREATE TEMP TABLE check_enrollment(identity_matches INTEGER NOT NULL CHECK(identity_matches=1));
INSERT INTO check_enrollment SELECT NOT EXISTS (
    SELECT 1 FROM s JOIN c ON c.ordinal=CAST(s.alternative_ordinal AS INTEGER)
    WHERE c.occurrence_id IS NOT s.alternative_occurrence_id
       OR c.row_sha256 IS NOT s.alternative_row_sha256
);
SELECT s.route, coalesce(c.role,'outside census') AS enrollment, s.alternative_qualification,
       count(*) AS doi_keys, count(DISTINCT s.bacdive_id) AS records,
       sum(EXISTS(SELECT 1 FROM direct d WHERE d.ordinal=c.ordinal AND d.doi=s.doi)) AS documented_direct_pairs
FROM s LEFT JOIN c ON c.ordinal=CAST(s.alternative_ordinal AS INTEGER)
GROUP BY 1,2,3 ORDER BY 1,2,3;
