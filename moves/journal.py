"""What the workers' journals say of one machine's move, as events."""
import re
from dataclasses import dataclass, field
from datetime import datetime

# The first that a line holds names its event.
MARKS = (
    ("a round of the move went straight", "round"),
    ("the move is called off", "abort"),
    ("the move's switch, step by step", "switch"),
    ("runs here before all of its memory came", "pull"),
    ("a moved machine runs here, as it was told", "run"),
    ("every page of the moved machine is here", "complete"),
    ("the worker the machine moved to needs nothing more", "release"),
    ("no page of it is owed", "unwanted"),
    ("pages still to come are asked for again", "retry"),
    ("pages still to come are lost", "lost"),
    ("this worker still owed pages of it: they are lost", "lost"),
    ("pages still to come are wanted no more", "cancel"),
)
NAMES = dict(MARKS)
COLOURS = re.compile(r"\x1b\[[0-9;]*m")
FIELD = re.compile(r'([\w.]+)=(?:Some\()?"?([^\s"})]+)')


@dataclass(frozen=True)
class Event:
    name: str
    utc: str
    fields: dict = field(default_factory=dict)
    text: str = ""

    def number(self, name):
        return int(self.fields.get(name, 0))

    @property
    def attempt(self):
        return self.fields.get("attempt")

    @property
    def position(self):
        return self.fields.get("virtax.raft.position")


def events(text, machine):
    """The events of `machine` in a journal, in the order it has them."""
    found = []
    for line in COLOURS.sub("", text).splitlines():
        if not re.search(rf"\b{re.escape(machine)}\b", line):
            continue
        name = next((name for mark, name in MARKS if mark in line), None)
        if name:
            found.append(Event(name, line.split()[0], dict(FIELD.findall(line)), line))
    return found


def moment(utc):
    """A time as the servers write it; None for what is none."""
    try:
        return datetime.fromisoformat(utc.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def stamp(line):
    """The time a line of journalctl begins with, as the workers write theirs."""
    return line.split()[0].replace("+00:00", "Z") if line.split() else ""


def seconds_between(earlier, later):
    return (moment(later) - moment(earlier)).total_seconds()


def named(name, among):
    return [event for event in among if event.name == name]


def in_order(*times):
    """Whether these times of one clock are all known, and none is before the one it follows."""
    moments = [moment(time) for time in times]
    return None not in moments and all(before <= after for before, after in zip(moments, moments[1:]))
