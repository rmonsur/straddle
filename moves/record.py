"""What the record of a run must hold for its verdict to mean something, and
whether how long the run took may be held against another's."""
import re

SERVERS = ("one", "two")
# Records from FORMAT on hold all that is asked of them below. The runs of 30
# December before it lack some of it, and `older` says what. From LOOKS_TWICE
# on a run also looks for other machines once it is over.
FORMAT, LOOKS_TWICE = 2, 3
BUILD = {"worker": r"[0-9a-f]{64}", "vmm": r"[0-9a-f]{64}", "host_module": r"\w+", "kernel": r"\S+", "move_late": "[01]", "built_from": r"virtax\S*@\S+"}
IMAGE = r"\S+@sha256:[0-9a-f]{64}"
# What each build of a comparison is: where it is from, and whether late pages are on.
STOCK_FROM, FORK_FROM = "virtax@", "virtax-straddle@"
# How far from the second it was to begin in a move may be asked for.
MOMENT_WITHIN = 1.0
ARMS = {"stock": (STOCK_FROM, "0"), "off": (FORK_FROM, "0"), "on": (FORK_FROM, "1")}


def is_full(record):
    return record.get("format", 1) >= FORMAT


def older(record):
    """What a record of before does not hold, for whoever reads its verdict."""
    if is_full(record):
        return []
    missing = ["the attempt in the line that says the machine runs", "where the journals were read from", "how much went over the slowed network"]
    if "fault" in record:
        missing.append("that pages were still to come just before the fault")
    return missing


def lacks(record):
    """The parts of a full record that are not there, or say nothing."""
    machine, missing = record.get("machine_is") or {}, []
    for server in SERVERS:
        if not isinstance((record.get("clocks") or {}).get(server), (int, float)):
            missing.append(f"how far the clock of {server} may be off")
        build = (record.get("builds") or {}).get(server) or {}
        missing += [f"the {name} of {server}" for name, form in BUILD.items() if not re.fullmatch(form, str(build.get(name, "")))]
    missing += [f"where the journal of the {side} was read from" for side in ("source", "target") if not (record.get("cursors") or {}).get(side)]
    missing += [f"the machine's {name}" for name in ("cpus", "memory") if not isinstance(machine.get(name), int) or machine[name] <= 0]
    if not re.fullmatch(IMAGE, str(machine.get("image", ""))):
        missing.append("the machine's image, by its digest")
    if not (record.get("revisions") or {}).get("straddle"):
        missing.append("the commit of the checks")
    return missing


def wrong_builds(record, needs_late):
    """Both servers must run the same build, and it must be the one meant:
    late pages are only there where they are on."""
    builds = [(record.get("builds") or {}).get(server) or {} for server in SERVERS]
    if builds[0] != builds[1]:
        return ["that both servers run the same build"]
    if needs_late and builds[0].get("move_late") != "1":
        return ["that late pages were on, without which none can come"]
    arm = ARMS.get(record.get("build"))
    if arm and not (str(builds[0].get("built_from")).startswith(arm[0]) and builds[0].get("move_late") == arm[1]):
        return [f"that the build is the one it is called: {record['build']}"]
    return []


def not_comparable(record):
    """Why the times of this run may not be held against another's. That is no
    word on whether the move did what it was to do."""
    asked = ["beside", *(["beside_after"] if record.get("format", 1) >= LOOKS_TWICE else [])]
    why = [f"which other machines ran {'after' if name == 'beside_after' else 'beside it'} is not known" for name in asked if not isinstance(record.get(name), list)]
    others = sorted({other for name in asked for other in record.get(name) or []})
    timing = record.get("timing")
    if timing and "load_s" not in timing:
        why.append("it is not known when it was asked for")
    elif timing and abs(timing["load_s"] - timing["target_s"]) > MOMENT_WITHIN:
        why.append(f"it was asked for {timing['load_s']:.1f} s after the load began, and not {timing['target_s']:.0f} s")
    return [*why, *([f"these machines ran as well: {', '.join(others)}"] if others else [])]
