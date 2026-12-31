"""Reads what the programs in a machine that moves say, before and after."""
import time

import servers
import workload

SWEEP_SECONDS = 180
LOOKS_EVERY = 4
ORDERS_GO_ON = 5
TAIL = "4000"


class Writers:
    kind = "writers"
    others = ()

    def __init__(self, machine):
        self.machine = machine

    def read(self, tail=TAIL):
        return servers.vx("machine", "logs", self.machine, "--tail", tail, timeout=90)[0]

    def go_on(self, kept):
        """Until each has read all of its memory again, or for long enough."""
        settled = kept.keep("settled", self.read())
        writers = len(workload.latest(workload.said(settled)))
        for _ in range(SWEEP_SECONDS // LOOKS_EVERY):
            time.sleep(LOOKS_EVERY)
            if writers and workload.swept(settled, self.read("40"), writers):
                break
        kept.keep("after", self.read())


class Orders:
    kind = "orders"

    def __init__(self, database, client):
        self.database, self.client, self.others = database, client, (client,)

    def read(self):
        return servers.vx("machine", "exec", self.client, "--", "cat", "/tmp/orders", timeout=120)[0]

    def go_on(self, kept):
        kept.keep("settled", self.read())
        time.sleep(ORDERS_GO_ON)
        kept.keep("after", self.read())
        asks = ("select id from orders", "select 'session ' || pid || ' ' || extract(epoch from backend_start) "
                "from pg_stat_activity where application_name = 'orders'")
        words = [word for ask in asks for word in ("-c", ask)]
        kept.keep("kept", servers.vx("machine", "exec", self.database, "--", "psql", "-U", "postgres", "-At", *words, timeout=120)[0])
