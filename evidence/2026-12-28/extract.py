"""Extract only the selected test measurements. Optional. Needs the original local logs."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

logs = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
hashes = {}

def read(name):
    raw = (logs / name).read_bytes()
    hashes[name] = hashlib.sha256(raw).hexdigest()
    return raw.decode()

def zipped(name, data):
    (out / name).write_bytes(gzip.compress(data.encode(), compresslevel=6, mtime=0))

def save(name, data):
    (out / name).write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')

def short(text):
    return hashlib.sha256(text.encode()).hexdigest()[:10]

def events(file):
    lines = read(file).splitlines()
    found = []
    for line in lines:
        names = [
            ('a round of the move went straight', 'round'),
            ('the move is called off: its rounds cannot close', 'abort'),
            ('the move is called off:', 'other_abort'),
            ("the move's switch, step by step", 'switch'),
            ('runs here before all of its memory came', 'pull'),
            ('a moved machine runs here, as it was told', 'run'),
            ('every page of the moved machine is here', 'complete'),
            ('the worker the machine moved to needs nothing more', 'release'),
            ('pages still to come are asked for again', 'retry'),
            ('pages still to come are lost', 'lost'),
            ('pages still to come are wanted no more', 'cancel'),
        ]
        event = next((key for marker,key in names if marker in line),None)
        if event is None:
            continue
        fields = dict(re.findall(r'\b(\w+)="?([a-zA-Z_0-9.]+)',line))
        item = {'event':event, 'utc':line.split()[0],
                'guest':short(re.search(r'mch_[a-z0-9]+',line)[0])}
        for k in 'position round sent_bytes zero_bytes ms left_bytes held_us bytes took_ms waited_for asked_apart wait_us_99 owed_ms'.split():
            if k in fields:
                item[k] = int(fields[k])
        if 'share' in fields:
            item['share'] = float(fields['share'])
        for k in ['from','to','restored']:
            if fields.get(k) in ['one','two','true','false']:
                item[k] = fields[k]
        found.append(item)
    return {'first_utc': lines[0].split()[0], 'last_utc': lines[-1].split()[0], 'events':found}

writer = re.compile(r'\d+\.\d+ run [a-z0-9]+ writer \d+ turn \d+ \d+ MB/s longest \d+ ms checked \d+ GiB bad \d+\n')
all_runs = {}
for tag in ['postgres-201717','postgres-202630','postgres-202940','postgres-031858','postgres-032212',
            'drain-235207','drain-213223','drain-213655','drain-214634','drain-225716','drain-234250','drain-025347',
            'move-194202','move-194741','move-195017','move-195327','move-200148']:
    prefix = tag+'-1gbit'+{'move-194741':'-cut','move-195017':'-restart-target','move-195327':'-restart-source'}.get(tag,'')
    rec = {}
    all_runs[tag] = rec
    for side in ['source','target']:
        name = prefix+'.'+side
        if (logs / name).exists():
            rec[side] = events(name)
    vx = read(prefix+'.vx')
    moved = re.search(r'The machine (mch_[a-z0-9]+) is on (one|two)\.',vx)
    if moved:
        rec['vx'] = {'guest':short(moved[1]),'to':moved[2]}
    drain = re.search(r'Worker (one|two) is draining',vx)
    if drain:
        rec['draining'] = drain[1]
    if tag.startswith('postgres'):
        for suffix in ['before','moved','orders','kept']:
            data = read(prefix+'.'+suffix)
            pattern = r'\d+\n' if suffix=='kept' else r'\d+\nTime: [0-9.]+ ms\n'
            if not data or ''.join(re.findall(pattern,data)) != data:
                raise ValueError('Unexpected or incomplete order output in '+prefix+'.'+suffix)
            zipped(tag+'.'+suffix+'.gz',data)
    else:
        for suffix in ['before','writers']:
            name = prefix+'.'+suffix
            if (logs/name).exists():
                data = read(name)
                if not data or ''.join(writer.findall(data)) != data:
                    raise ValueError('Unexpected or incomplete writer sample in '+name)
                zipped(tag+'.'+suffix+'.gz',data)
save('moves.json',all_runs)
sides = {}
for side in ['first','second']:
    rows = []
    text = re.sub(r'\x1b\[[0-9;]*m','',read('check-a/'+side+'.log'))
    for line in text.splitlines():
        if 'straddle faults=' in line:
            t = line.split()[0]
            rows.append(dict(utc=t,**{k:int(v) for k,v in re.findall(r'\b(faults|sent|received|borrowed_mib)=(\d+)',line)}))
    sides[side] = rows
def guest(file):
    return [line.strip() for line in read(file).splitlines() if re.fullmatch(
        r'(?:straddle-work: |straddle-fill: |the second processor wrote |the database is as it was left: |compressed |compiled |straddle-guest: WORK )[a-zA-Z0-9., |:]+',line.strip())]
for name in ['check-a/first','vx/first','vx/disk','vx/disk-again','vx/fill']:
    sides[name] = guest(name+'.log')
save('guest.json',sides)
save('original-sha256.json',hashes)
