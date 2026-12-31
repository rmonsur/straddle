# Runs in the machine that moves: Postgres 17 as it comes, but for room in
# memory and in its log for a workload of this size.
exec docker-entrypoint.sh postgres -c shared_buffers=4GB -c max_wal_size=8GB
