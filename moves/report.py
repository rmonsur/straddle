"""Says how one move went, from what moves/attempt.py kept, and gives its
verdict. It needs no server: `python3 moves/report.py evidence/.../LOG`.

It exits with 0 for PASS and for EXPECTED_ABORT, 1 for FAIL, 3 for INCOMPLETE.
"""
import gzip
import json
import sys
from pathlib import Path

import stress
import verdict
import transactions
import workload
from record import SERVERS, is_full, lacks, not_comparable, older
from journal import events, moment, named, seconds_between

MIB, GIB = 1 << 20, 1 << 30
WRITERS = 4


def text(log, kind):
    """A file of the attempt, packed or not; empty when there is none."""
    plain, packed = Path(f"{log}.{kind}"), Path(f"{log}.{kind}.gz")
    if packed.exists():
        return gzip.decompress(packed.read_bytes()).decode(errors="replace")
    return plain.read_text(errors="replace") if plain.exists() else ""


def later(utc, since):
    """From one time of a server's clock to another of the same one, as words."""
    then, now = moment(since), moment(utc)
    return f"{(now - then).total_seconds():5.1f} s later" if then and now else "at a time that is not known"


def tell_rounds(source):
    for event in named("round", source):
        f = event.fields
        yield (f"round {f['round']}: {event.number('sent_bytes') // MIB} MiB in {event.number('ms') / 1000:.1f} s, "
               f"{event.number('left_bytes') // MIB} MiB written meanwhile, share {float(f['share']):.2f}")
    for event in named("abort", source):
        yield f"called off: {event.text.split('called off: ', 1)[-1].split(' id=')[0]}"
    for event in named("switch", source):
        yield f"held still {event.number('held_us') / 1000:.0f} ms"


def tell_pages(target):
    for event in named("pull", target)[:1]:
        yield f"ran there with {event.number('bytes') // MIB} MiB still to come"
    ran = [event for event in named("run", target) if event.fields.get("restored") == "true"]
    for event in named("complete", target):
        f = event.fields
        if ran:
            yield f"every page there {later(event.utc, ran[0].utc).strip()}, by that server's clock"
        # A worker that started again counts its time from then on, and all of the memory as fetched.
        again = len(named("pull", target)) > 1
        yield (f"the worker that ended it had started again, and fetched for {event.number('took_ms') / 1000:.1f} s" if again
               else f"the worker fetched for {event.number('took_ms') / 1000:.1f} s, at {f['mb_per_s']} MB/s")
        yield (f"waited for pages {f['waited_for']} times: median {event.number('wait_us_median') / 1000:.1f} ms, "
               f"99 % {event.number('wait_us_99') / 1000:.1f} ms; {f['asked_again']} calls made again")


def tell_clocks(record, source, target):
    """Where the two clocks cannot tell the last page from the release of the memory."""
    came, released = named("complete", target), named("release", source)
    if came and released and is_full(record) and not lacks(record) and abs(seconds_between(came[-1].utc, released[-1].utc)) <= verdict.clocks_error(record):
        yield (f"the last page and the release are closer than the clocks can tell ({verdict.clocks_error(record) * 1000:.1f} ms): "
               "the release is the old server's answer to the new one's word that all had come")


def tell_fault(record):
    broke = record.get("fault")
    if broke:
        yield f"broken on the way: {broke.get('kind')}, on server {broke.get('on')}{'' if broke.get('happened') else ', which did not happen'}"


def tell_drain(record, source):
    drain, reboot = record.get("drain"), record.get("reboot")
    if not drain:
        return
    if not drain["drained"]:
        sent = sum(event.number("sent_bytes") for event in named("round", source))
        yield f"not drained after {drain['seconds']} s: {len(named('abort', source))} moves called off, {sent / GIB:.1f} GiB sent"
        return
    yield f"virtax called server {record['from']} drained after {drain['seconds']} s"
    released = [event.utc for event in named("release", source)]
    if released:
        yield f"  {later(released[-1], drain['drained'])} the last page had left it"
    if reboot and reboot["waited"] and released:
        for what, when in (("asked to start again", reboot["asked"]), ("said that it waits for the last pages", reboot["waited"][0]),
                           ("went down", reboot["went_down"]), ("was up again", reboot["came_up"])):
            yield f"  {later(when, drain['drained'])} it {what}"
        yield f"  its boot: {reboot['boot_before'][:8]}, then {reboot['boot_after'][:8]}"


def check(record, log):
    reads = [text(log, kind) for kind in ("before", "settled", "after")]
    if record.get("program") in ("orders", "pgbench"):
        orders = workload.check_orders(*reads, text(log, "kept"))
        if record["program"] == "orders":
            return orders
        seconds = text(log, "seconds") or transactions.each_second(text(log, "trips"))
        bench = transactions.check(*(text(log, kind) for kind in ("out", "sums", "spans")), seconds)
        return workload.Found([*bench.wrong, *orders.wrong], [*bench.unshown, *orders.unshown], [*bench.lines, *orders.lines])
    if record.get("program") == "stress":
        return stress.check(reads[0], reads[2])
    return workload.check_writers(*reads, record.get("writers", WRITERS))


def record_of(log):
    try:
        return json.loads(text(log, "json"))
    except ValueError:
        return None


def report(log):
    """What there is to say of the attempt, and its verdict."""
    record = record_of(log)
    if not isinstance(record, dict) or not record.get("machine"):
        return [], verdict.Verdict(verdict.INCOMPLETE, ("the record of the attempt",))
    source, target, found, result = inspect_run(log, record)
    intro = []
    if record.get("expected") == verdict.OPEN:
        intro.append(f"how it was to end was left open: it ended as {verdict.ended_as(record, source, target)}")
    lines = [*intro, *tell_rounds(source), *tell_pages(target), *tell_fault(record), *tell_drain(record, source), *found.lines,
             *tell_clocks(record, source, target),
             *(f"NOT COMPARABLE in time: {why}" for why in not_comparable(record)),
             *(f"an older record, which does not hold {what}" for what in older(record))]
    return lines, result


def inspect_run(log, record):
    """Keep the observations used for the verdict so the replay can use them too."""
    source, target = (events(text(log, side), record["machine"]) for side in ("source", "target"))
    found = check(record, log)
    if record.get("expected") == verdict.OPEN:
        record = {**record, "expected": verdict.ended_as(record, source, target)}
    return source, target, found, verdict.judge(record, source, target, found, text(log, "hook"))


def show(lines, result):
    for line in lines:
        print(f"  {line}")
    before = "wrong: " if result.status == verdict.FAIL else "not shown: "
    print(f"{result.status}{': ' if result.reasons else ''}{before if result.reasons else ''}{'; '.join(result.reasons)}")
    return result.exit


if __name__ == "__main__":
    sys.exit(show(*report(sys.argv[1])))
