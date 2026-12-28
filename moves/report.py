"""Says how one move went, from what `scripts/check-move` gathered."""
import re
import sys

MIB = 1 << 20


def lines(kind):
    with open(f"{sys.argv[1]}.{kind}", errors="replace") as text:
        return text.read().splitlines()


def fields(line):
    return dict(re.findall(r'(\w+)="?([^ "]+)"?', line))


def show_rounds(source):
    for line in source:
        if "a round of the move went" in line:
            f = fields(line)
            print(f"  round {f['round']}: {int(f['sent_bytes']) // MIB} MiB in {int(f['ms']) / 1000:.1f} s "
                  f"at {f['mb_per_s']} MB/s, share {float(f['share']):.2f}, left {int(f['left_bytes']) // MIB} MiB")


def show_end(source, target):
    called_off = False
    held = [fields(l) for l in source if "the move's switch, step by step" in l]
    for f in held:
        print(f"  held still {int(f['held_us']) / 1000:.0f} ms")
    for line in source:
        if "called off" in line:
            called_off = True
            print("  CALLED OFF:", line.split("called off: ", 1)[-1][:300])
    late = [fields(l) for l in target if "every page of the moved machine is here" in l]
    for f in late:
        print(f"  ran there while {int(f['bytes']) // MIB} MiB followed in {int(f['took_ms']) / 1000:.1f} s at {f['mb_per_s']} MB/s; "
              f"waited for {f['waited_for']} times: median {int(f['wait_us_median']) / 1000:.1f} ms, "
              f"99 % {int(f['wait_us_99']) / 1000:.1f} ms, most {int(f['wait_us_most']) / 1000:.1f} ms; asked again {f['asked_again']}")
    again = sum("pages still to come are asked for again" in line for line in target)
    if again:
        print(f"  calls that failed and were made again: {again}")
    for line in target:
        if "are lost" in line:
            print("  ", line[:300])
    return called_off


def at(line):
    """When a writer said this, in seconds."""
    found = re.match(r"(\d+\.\d+) run", line)
    return float(found[1]) if found else 0.0


def runs(said):
    """Which runs of the writers wrote these lines: one, unless the machine started again."""
    return {m[1] for line in said if (m := re.search(r" run (\w+) writer", line))}


def show_writers(said, before):
    bad = max((int(m[1]) for l in said if (m := re.search(r" bad (\d+)", l))), default=0)
    bad += sum("BAD" in line for line in said)
    if not runs(before):
        print("  the writers named no run before the move: whether the machine started again is not known")
        return 1
    again = runs(said) != runs(before)
    if again:
        print("  THE MACHINE STARTED AGAIN: nothing it had in memory came along")
    # What a machine says goes back to its start: this move is what came since.
    told = max(map(at, before), default=0.0)
    since = [line for line in said if at(line) > told]
    longest = max((int(m[1]) for l in since if (m := re.search(r"longest (\d+) ms", l))), default=0)
    checked = {m[1]: int(m[2]) for l in said if (m := re.search(r"writer (\d+) .*checked (\d+) GiB", l))}
    slowest = min((int(m[1]) for l in since if (m := re.search(r" (\d+) MB/s", l))), default=0)
    print(f"  writers: {sum(checked.values())} GiB checked, {bad} spoiled blocks; "
          f"slowest second {slowest} MB/s, longest without a write {longest} ms")
    return bad + again + (not sum(checked.values()))


def answers(said):
    return [float(m[1]) for line in said if (m := re.match(r"Time: ([\d.]+) ms", line))]


def show_answers(when, took):
    took = sorted(took) or [0.0]
    print(f"    {when}: {len(took)} answers, median {took[len(took) // 2]:.1f} ms, "
          f"99 % within {took[len(took) * 99 // 100]:.0f} ms, longest {took[-1]:.0f} ms")


def show_orders(said, before, moved, kept):
    """What the client was told is kept, against what the database has."""
    orders = [int(line) for line in said if line.isdigit()]
    if not kept:
        print("  the database could not be read, so its orders were not compared")
        return 1
    lost = set(orders) - {int(line) for line in kept if line.isdigit()}
    ended = sum("LOST" in line or "ERROR" in line for line in said)
    print(f"  client: {len(orders)} orders confirmed, {len(lost)} of them lost, connection ended {ended} times")
    before = before[:-1]  # The last line may have been read half written.
    earlier = answers(before)
    if said[:len(before)] != before:
        print("  the client's answers are not all here")
        return 1
    show_answers("before the move", earlier)
    show_answers("from its start on", answers(said)[len(earlier):])
    # An answer that never comes is in no list: some must come once it has moved.
    since = len(answers(said)) - len(answers(moved))
    print(f"    in the 5 s after it had moved: {since} answers")
    return len(lost) + ended + (since <= 0)


def main():
    source, target = lines("source"), lines("target")
    show_rounds(source)
    called_off = show_end(source, target)
    if sys.argv[2:] == ["orders"]:
        return show_orders(lines("orders"), lines("before"), lines("moved"), lines("kept")) + called_off
    return show_writers(lines("writers"), lines("before")) + called_off


sys.exit(1 if main() else 0)
