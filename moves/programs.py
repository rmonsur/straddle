"""Reads what the programs in a machine that moves say, before and after."""
import os
import time
from pathlib import Path

import servers
import stress
import timed
import transactions
import workload

SWEEP_SECONDS = 180
LOOKS_EVERY = 4
ORDERS_GO_ON = 5
TAIL = "4000"
RECONCILE = Path(__file__).resolve().parent.parent / "bench" / "reconcile.sql"
ENDS_WITHIN = 700


def wait_until(target, load):
    """Waits until the load has run for `target` seconds, and says for how long
    it then had: setting up may have taken longer than that."""
    began = time.monotonic()
    time.sleep(max(0.0, target - load))
    return {"target_s": target, "load_s": round(load + time.monotonic() - began, 1)}


class Writers:
    kind = "writers"
    others = ()

    def __init__(self, machine):
        self.machine = self.has_load = machine

    def read(self, tail=TAIL):
        return servers.vx("machine", "logs", self.machine, "--tail", tail, timeout=90)[0]

    def wait_for_the_moment(self):
        """AFTER seconds since the first of them spoke, if that is asked for."""
        if os.environ.get("AFTER"):
            first = workload.said(self.read("4000"))[0]
            now = float(servers.read("one", "date +%s.%N"))
            return wait_until(float(os.environ["AFTER"]), now - float(first["at"]))
        return None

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
        self.has_load = client

    def file(self, name):
        return servers.vx("machine", "exec", self.client, "--", "cat", f"/tmp/{name}", timeout=120)[0]

    def read(self):
        return self.file("orders")

    def wait_for_the_moment(self):
        """The client has no moment of its own."""

    def go_on(self, kept):
        kept.keep("settled", self.read())
        time.sleep(ORDERS_GO_ON)
        kept.keep("after", self.read())
        asks = ("select id from orders", "select 'session ' || pid || ' ' || extract(epoch from backend_start) "
                "from pg_stat_activity where application_name = 'orders'")
        words = [word for ask in asks for word in ("-c", ask)]
        kept.keep("kept", servers.vx("machine", "exec", self.database, "--", "psql", "-U", "postgres", "-At", *words, timeout=120)[0])


class Pgbench(Orders):
    """pgbench beside the single orders. It ends by itself, and then the
    database must hold what it was told is kept."""
    kind = "pgbench"
    # Of a run whose load waited to be let go: moves/timed.py.
    timing = None

    def __init__(self, database, client):
        super().__init__(database, client)
        self.after, self.long, self.scale = (int(os.environ[name]) for name in ("AFTER", "SECONDS_LONG", "SCALE"))

    def wait_for_the_moment(self):
        began = self.began()
        return wait_until(self.after, float(self.clock()) - began)

    def began(self):
        return float(self.file("began"))

    def clock(self):
        return servers.vx("machine", "exec", self.client, "--", "date", "+%s.%N", timeout=60)[0]

    def go_on(self, kept):
        for _ in range(ENDS_WITHIN // LOOKS_EVERY):
            if servers.vx("machine", "exec", self.client, "--", "test", "-e", "/tmp/ended", timeout=60)[1] == 0:
                break
            time.sleep(LOOKS_EVERY)
        super().go_on(kept)
        out = kept.keep("out", self.file("version") + self.file("out"))
        asked = RECONCILE.read_text().replace(":scale", str(self.scale)).replace(":expected", str(transactions.finished(out) or 0))
        kept.keep("sums", servers.vx("machine", "exec", self.database, "--", "psql", "-U", "postgres", "-AtX", "-c", asked, timeout=300)[0])
        kept.keep("trips", servers.vx("machine", "exec", self.client, "--", "sh", "-c", "gzip -dc /tmp/trips.gz", timeout=600)[0])
        kept.keep("spans", transactions.spans(Path(f"{kept.log}.trips").read_text(), *self.span()))

    def span(self):
        """When the load began, the second of it that counts, and how long it lasts."""
        if not self.timing:
            return self.began(), self.after, self.long
        return self.timing["go"][1], self.timing["load_s"], self.long


class Stress(Writers):
    kind = "stress"

    def go_on(self, kept):
        """Until it has ended: only then does it say whether its memory was right."""
        kept.keep("settled", self.read())
        for _ in range(ENDS_WITHIN // LOOKS_EVERY):
            if stress.ended(self.read("40")):
                break
            time.sleep(LOOKS_EVERY)
        kept.keep("after", self.read())


def of(machine, client):
    """The programs of a machine: a database when it has a client, else writers."""
    if not client:
        return Stress(machine) if os.environ.get("METHOD") else Writers(machine)
    return Pgbench(machine, client) if os.environ.get("SCALE") else Orders(machine, client)
