# Runs in the machine that moves: Postgres, and a job that rewrites a big table
# again and again, as a nightly one does. Unless told
# otherwise all of it stays in memory: the move is measured, and not a disk.
docker-entrypoint.sh postgres -c shared_buffers=${BUFFERS:-4GB} -c max_wal_size=8GB -c checkpoint_timeout=${CHECKPOINTS:-1h} -c autovacuum_naptime=5s &
until pg_isready -q -h localhost -U postgres; do sleep 1; done
psql -q -U postgres -c "create unlogged table if not exists stock as
    select id, 0 as sold, repeat('x', 200) as what from generate_series(1, ${ROWS:-2000000}) id"
while psql -q -U postgres -c 'update stock set sold = sold + 1'; do echo "rewrote the table"; done
