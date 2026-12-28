# Runs in the machine that moves: Postgres, and two jobs that rewrite four big
# tables again and again. The load stays in memory, as the move is measured and
# not a disk: a table is under a quarter of Postgres's memory, since it writes
# out the pages of a bigger one as it goes, and its pages are half empty, so
# that a row's next version fits beside it and the table does not grow.
docker-entrypoint.sh postgres -c shared_buffers=4GB -c max_wal_size=8GB -c checkpoint_timeout=1h -c autovacuum_naptime=5s &
until pg_isready -q -h localhost -U postgres; do sleep 1; done
fill() {
    psql -q -U postgres -c "create unlogged table if not exists $1 with (fillfactor = 45) as
        select id, 0 as sold, repeat('x', 200) as what from generate_series(1, 900000) id"
}
rewrite() {
    while psql -q -U postgres -c "update $1 set sold = sold + 1" -c "update $2 set sold = sold + 1"; do
        echo "rewrote $1 and $2"
    done
}
for table in stock prices baskets visits; do fill $table; done
rewrite stock prices & rewrite baskets visits &
wait
