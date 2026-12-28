# Runs in the machine that moves: Postgres, and a job that rewrites a big table
# again and again, as a nightly one does.
docker-entrypoint.sh postgres -c shared_buffers=2GB -c max_wal_size=8GB -c autovacuum_naptime=5s &
until pg_isready -q -h localhost -U postgres; do sleep 1; done
psql -q -U postgres -c "create unlogged table if not exists stock as
    select id, 0 as sold, repeat('x', 200) as what from generate_series(1, ${ROWS:-4000000}) id"
while psql -q -U postgres -c 'update stock set sold = sold + 1'; do echo "rewrote the table"; done
