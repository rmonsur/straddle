"""Which two VMMs are the two sides of one machine, and whether they ran it.

A server names of each of its VMMs the machine it is the second side of, if it
is one, and both ends of its connections to other VMMs. The first side is the
one VMM on the other server that has the other end of the second's connection.
"""
SERVERS = ("one", "two")
WORK, WORK_DID = "straddle-work", "664579 primes, 40000 adds, 4000 locked adds"
# The two servers say what they counted once a second each, not at once.
PAGES_BETWEEN = 64


def pair(machine, vmms):
    """Both sides by server, and why there is no such pair."""
    seconds = [(server, vmm) for server in SERVERS for vmm in vmms.get(server, []) if vmm["second_of"] == machine]
    if len(seconds) != 1:
        return None, f"{len(seconds)} VMMs are the second side of {machine}"
    (there, second), = seconds
    here = next(server for server in SERVERS if server != there)
    firsts = [(vmm, link) for vmm in vmms.get(here, []) for link in vmm["links"] if link[::-1] in second["links"]]
    if len(firsts) != 1:
        return None, f"{len(firsts)} VMMs have the other end of its connection"
    (first, link), = firsts
    return {here: {**first, "link": link}, there: {**second, "link": link[::-1]}}, ""


def same(before, now):
    """Whether these are the same two processes over the same connection."""
    return all(before[server][what] == now[server][what] for server in SERVERS for what in ("pid", "link"))


def ran(side):
    return {name: used for name, used in side["cpus"].items() if used > 0}


def counted(side):
    """The pages it sent and received."""
    counts = side["counts"] or (0, 0, 0, 0)
    return int(counts[1]), int(counts[2])


def missing(before, now, console, status, commands):
    """What does not show of a machine that ran on both servers between two readings."""
    if not before or not now:
        return ["two readings of both sides"]
    if not same(before, now):
        return ["the same two processes and connection in both readings"]
    lacks = []
    own = [ran(now[server]) for server in SERVERS]
    if any(len(cpus) != 1 for cpus in own) or set(own[0]) & set(own[1]):
        lacks.append("one processor of its own on each server")
    if any(used <= before[server]["cpus"].get(name, 0.0) for server, cpus in zip(SERVERS, own) for name, used in cpus.items()):
        lacks.append("that each server ran its processor meanwhile")
    (sent_one, got_one), (sent_two, got_two) = (counted(now[server]) for server in SERVERS)
    if any(after <= earlier for server in SERVERS for earlier, after in zip(counted(before[server]), counted(now[server]))):
        lacks.append("that pages went both ways meanwhile")
    if max(abs(sent_one - got_two), abs(sent_two - got_one)) > PAGES_BETWEEN:
        lacks.append("that each received what the other sent")
    if status != 0:
        lacks.append("that the console did all it was asked")
    if WORK in commands and WORK_DID not in console:
        lacks.append(f"the right totals of {WORK}")
    return lacks
