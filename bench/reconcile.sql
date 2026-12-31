-- For a database that pgbench filled once at :scale and that nothing else
-- wrote to. :expected is how many transactions the client saw finish. All is
-- well when what follows the first number is all 0. From the review.
WITH
a AS (SELECT aid, sum(delta) AS net FROM pgbench_history GROUP BY aid),
t AS (SELECT tid, sum(delta) AS net FROM pgbench_history GROUP BY tid),
b AS (SELECT bid, sum(delta) AS net FROM pgbench_history GROUP BY bid),
problems AS (
 SELECT count(*) AS errors FROM pgbench_accounts p FULL JOIN a ON p.aid = a.aid
 WHERE p.aid IS NULL OR p.aid NOT BETWEEN 1 AND (100000 * :scale) OR p.abalance IS DISTINCT FROM coalesce(a.net, 0)
 UNION ALL
 SELECT count(*) FROM pgbench_tellers p FULL JOIN t ON p.tid = t.tid
 WHERE p.tid IS NULL OR p.tid NOT BETWEEN 1 AND (10 * :scale) OR p.tbalance IS DISTINCT FROM coalesce(t.net, 0)
 UNION ALL
 SELECT count(*) FROM pgbench_branches p FULL JOIN b ON p.bid = b.bid
 WHERE p.bid IS NULL OR p.bid NOT BETWEEN 1 AND :scale OR p.bbalance IS DISTINCT FROM coalesce(b.net, 0)
)
SELECT 'history ' || (SELECT count(*) FROM pgbench_history),
       'missing ' || (:expected - (SELECT count(*) FROM pgbench_history)),
       'balances ' || (SELECT sum(errors) FROM problems),
       'malformed ' || (SELECT count(*) FROM pgbench_history WHERE aid IS NULL OR bid IS NULL OR tid IS NULL OR delta IS NULL OR delta NOT BETWEEN -5000 AND 5000),
       'sizes ' || (abs((SELECT count(*) FROM pgbench_accounts) - 100000 * :scale) + abs((SELECT count(*) FROM pgbench_tellers) - 10 * :scale) + abs((SELECT count(*) FROM pgbench_branches) - :scale));
