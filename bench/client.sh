# Runs in a machine beside the database: pgbench as it comes with Postgres 17,
# and a slow stream of single orders. /tmp/orders holds what Postgres said of
# each, as in moves/orders.sh; pgbench's counts cannot say which one was lost.
# /tmp/began is when pgbench began, by this machine's clock.
export PGHOST=db PGUSER=postgres
until pg_isready -q; do sleep 1; done
cd /tmp || exit 1
psql -q -c 'create table orders (id bigint primary key, at timestamptz default now())'
pgbench -i -q -s "$SCALE" > init.out 2>&1 || exit 1
pgbench --version > version
touch ready
until [ -z "${GATE:-}" ] || [ -e /tmp/go ]; do sleep 0.01; done
session="select 'session ' || pid || ' ' || extract(epoch from backend_start) from pg_stat_activity where pid = pg_backend_pid();"
{
    printf '%s\n' "$session" '\timing on'
    order=0
    while true; do
        order=$((order + 1))
        echo "insert into orders (id) values ($order) returning id || ' ' || pg_backend_pid();"
        sleep 0.1
    done
} | PGAPPNAME=orders psql -Atq -v ON_ERROR_STOP=1 > orders 2>&1 &
date +%s.%N > began
pgbench -n -b tpcb-like -c "$CLIENTS" -j "$THREADS" -T "$SECONDS_LONG" -P 1 -r -l --random-seed="$SEED" > out 2> err
echo "exit $?" >> out
cat pgbench_log.* | gzip > trips.gz
touch ended
sleep infinity
