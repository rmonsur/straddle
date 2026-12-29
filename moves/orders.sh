# Runs in a machine beside the database: one client that is connected all the
# time and has one order after another confirmed. /tmp/orders begins with the
# connection's process in Postgres and when that began. Each line after is an
# order that Postgres said is kept, by which process, or how long that took.
until pg_isready -q -h db -U postgres; do sleep 1; done
psql -q -h db -U postgres -c 'create table if not exists orders (id bigint primary key, at timestamptz default now())'
psql -h db -U postgres -Atqc 'select coalesce(max(id), 0) + 1 from orders' > /tmp/next
session="select 'session ' || pid || ' ' || extract(epoch from backend_start) from pg_stat_activity where pid = pg_backend_pid();"
{ printf '%s\n' "$session" '\timing on'; seq "$(cat /tmp/next)" 100000000 | sed "s/.*/insert into orders (id) values (&) returning id || ' ' || pg_backend_pid();/"; } |
    PGAPPNAME=orders psql -h db -U postgres -Atq -v ON_ERROR_STOP=1 > /tmp/orders 2>&1
echo "LOST the connection ended" >> /tmp/orders
sleep infinity
