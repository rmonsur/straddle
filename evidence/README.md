# Evidence

What our checks read from the servers, for anyone to read again. It needs Python 3.9 and nothing else: no server, no network.

```bash
python3 moves/evidence.py check                # the verdict on each run since 30 December, from its own lines
python3 evidence/2026-12-28/replay.py --step   # the runs of 28 December
```
