# Runs in the machine that moves: Postgres, and JOBS jobs that rewrite TABLES
# tables of 47 MiB, one after another, again and again. The load stays in memory, as
# the move is measured and not a disk. For that no update takes long, since the
# old rows it could still see are kept until it ends, and a table's pages are
# half empty, so that a row's next version takes the place of its last but one.
docker-entrypoint.sh postgres -c shared_buffers=4GB -c max_wal_size=8GB -c checkpoint_timeout=1h -c autovacuum=off &
until pg_isready -q -h localhost -U postgres; do sleep 1; done
fill() {
    for n in $(seq "$1" "$2"); do
        echo "create unlogged table if not exists stock_$n with (fillfactor = 45) as
            select id, 0 as sold, repeat('x', 200) as what from generate_series(1, 90000) id;"
    done | psql -q -U postgres
}
rewrite() {
    while true; do
        for n in $(seq "$1" "$2"); do echo "update stock_$n set sold = sold + 1;"; done
        echo "\\echo rewrote tables $1 to $2"
    done | psql -q -U postgres
}
each=$((TABLES / JOBS))
fill 1 "$TABLES"
for job in $(seq "$JOBS"); do rewrite $(((job - 1) * each + 1)) $((job * each)) & done
wait
