# Runs in a machine beside the database: one client that is connected all the
# time and has one order after another confirmed. Each line of
# /tmp/orders is an order that Postgres said is kept, or how long that took.
until pg_isready -q -h db -U postgres; do sleep 1; done
psql -q -h db -U postgres -c 'create table if not exists orders (id bigint primary key, at timestamptz default now())'
psql -h db -U postgres -Atqc 'select coalesce(max(id), 0) + 1 from orders' > /tmp/next
{ printf '%s\n' '\timing on'; seq "$(cat /tmp/next)" 100000000 | sed 's/.*/insert into orders (id) values (&) returning id;/'; } |
    psql -h db -U postgres -Atq -v ON_ERROR_STOP=1 > /tmp/orders 2>&1
echo "LOST the connection ended" >> /tmp/orders
sleep infinity
