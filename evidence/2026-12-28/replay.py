"""Offline audit of the included, preselected Straddle traces. Python 3.9+."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import gzip
import hashlib
import json
import re
import sys
import textwrap

DATA = Path(__file__).resolve().parent / 'data'
GIB = 2**30
MIB = 2**20

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read(name):
    return gzip.decompress((DATA/name).read_bytes()).decode()

def check_files():
    expected = json.loads((DATA.parent/'checksums.json').read_text())
    for name,digest in expected.items():
        require(hashlib.sha256((DATA/name).read_bytes()).hexdigest()==digest,'changed file '+name)

def stamp(iso):
    return datetime.fromisoformat(iso.replace('Z','+00:00'))

def index(rec):
    events = defaultdict(list)
    for end in ['source','target']:
        for e in rec.get(end,{}).get('events',[]):
            events[e['event']].append(e)
    require(not any(events[k] for k in ['lost','cancel','other_abort']),'failed or cancelled transfer')
    require(len({e['guest'] for ee in events.values() for e in ee})==1,'mixed machines or no events')
    return events

def outcome(rec):
    events = index(rec)
    if events['abort']:
        require(not any(events[k] for k in ['run','switch','complete','release']) and 'vx' not in rec,'conflicting outcomes')
        return events,'ABORT'
    require(events['pull'] and events['run'] and events['run'][0].get('restored')=='true','no target restore')
    if 'vx' in rec:
        require(len(events['switch'])==1 and rec['vx']['to']==events['switch'][0]['to']
                and rec['vx']['guest']==events['switch'][0]['guest']
                and rec['vx']['to']!=events['pull'][0]['from'],'wrong destination')
    if not events['complete']:
        return events,'INCOMPLETE'
    require(len(events['complete'])==1 and stamp(events['complete'][0]['utc'])>stamp(events['run'][0]['utc']),'completion out of order')
    if 'source' in rec:
        require(len(events['release'])==1,'no source release')
    return events,'COMPLETE'

def drain(records):
    window = records['drain-235207']['source']
    events,mode = outcome(records['drain-235207'])
    require(mode=='ABORT','stock evidence missing')
    attempts = defaultdict(list)
    for e in events['round']:
        attempts[e['position']].append(e)
    aborted = {e['position'] for e in events['abort']}
    require(len(aborted)==len(events['abort'])==37 and len(attempts)==38,'unexpected attempt count')
    require(all([e['round'] for e in attempts[pos]]==list(range(6)) for pos in aborted),'missing round')
    sent = sum(e['sent_bytes'] for p in aborted for e in attempts[p])
    elapsed = (stamp(window['last_utc'])-stamp(window['first_utc'])).total_seconds()
    print('01   A worker cannot drain       /   4 writers, 4 GiB working set')
    print(f'     {elapsed/60:.1f} min of stock logs   {len(aborted)} aborted attempts   {sent/GIB:.1f} GiB sent')
    print('     Sum of sent_bytes for the 37 aborts only. Attempt 38 is partial.')
    print('     Each marker below represents one aborted move.')
    print('     '+'x'*len(aborted)+' ...')
    print('\n     Other drain captures       from       restore to all pages')
    for tag in ['213223','213655','214634','225716','234250','025347']:
        name = 'drain-'+tag
        r = records[name]
        ev,status = outcome(r)
        require(ev['pull'][0]['from']==r['draining'],name+' source mismatch')
        if status=='COMPLETE':
            delta = (stamp(ev['complete'][0]['utc'])-stamp(ev['run'][0]['utc'])).total_seconds()
            msg = f'{delta:.2f} s'
        else:
            msg = f'INCOMPLETE ({len(ev["retry"])} retries)'
        print(f'     {name:26} {r["draining"]:10} {msg}')
    print('     No verified reboot or safe-shutdown time in these extracts.')

def client(name):
    before, moved, orders, kept = [read(name+'.'+k+'.gz') for k in ['before','moved','orders','kept']]
    require(orders.startswith(moved) and moved.startswith(before) and 0<len(before)<len(moved)<len(orders),name+' client prefix or progress')
    lines = orders.splitlines()
    require(len(lines)%2==0 and all(line==str(i) for i,line in enumerate(lines[::2],1)),name+' ID gap, error or repeat')
    require(all(re.fullmatch(r'Time: [0-9.]+ ms',s) for s in lines[1::2]),name+' missing timing')
    first = before.count('\n')//2
    times = sorted(float(s.split()[1]) for s in lines[2*first+1::2])
    ids = set(map(int,kept.splitlines()))
    count = len(lines)//2
    missing = sum(i not in ids for i in range(1,count+1))
    require(not missing,name+' missing IDs')
    return orders, count, first, times[len(times)*99//100],times[-1]

def postgres(records):
    print('02   PostgreSQL                 /   stock and two round trips')
    print('     Run        Result       Held       Tail     IDs seen   Missing')
    details = []
    for tag,expected,prior in [('201717','ABORT',None),('202630','COMPLETE',None),
                               ('202940','COMPLETE','202630'),('031858','COMPLETE',None),
                               ('032212','COMPLETE','031858')]:
        name = 'postgres-'+tag
        rec = records[name]
        events,status = outcome(rec)
        require(status==expected,name+' outcome')
        data,count,before,p99,peak = client(name)
        if prior:
            prev = 'postgres-'+prior
            require(data.startswith(read(prev+'.orders.gz')),name+' earlier replies changed')
            require(rec['vx']['guest']==records[prev]['vx']['guest'] and rec['vx']['to']!=records[prev]['vx']['to'],'pair mismatch')
        held = f"{events['switch'][0]['held_us']/1000:.1f} ms" if status=='COMPLETE' else '-'
        tail = f"{events['complete'][0]['took_ms']/1000:.2f} s" if status=='COMPLETE' else '-'
        print(f'     {tag}     {status:9} {held:>9}   {tail:>8}   {count:>8,}         0')
        details.append(f'     {tag}     {before:>8,} before     p99 {p99:5.2f} ms     max {peak:6.2f} ms')
    print('     IDs are cumulative per client. The first run is the stock control.')
    print('     Query times below cover the interval after the before snapshot.')
    print('\n'.join(details))
    print('\n     Outbound run 202630    /    UTC, from the two worker journals')
    ev = index(records['postgres-202630'])
    for n,row in enumerate(ev['round'],1):
        print(f'     {row["utc"][11:23]}   round {n}     {row["left_bytes"]/MIB:,.1f} MiB left')
    for key,desc in [('pull','target begins fetching late pages'),('run','target confirms restored execution'),
                     ('complete','target reports all pages present'),('release','source reports no further need')]:
        print(f'     {ev[key][0]["utc"][11:23]}   {desc}')
    print('     Clock offsets between hosts are unknown. Read each side in order.')

def memory(records):
    print('03   Writer checks               /   four writers, observed intervals')
    print('     Run          Result         Gap       GiB increase*   Bad')
    for tag,desc in [('200148','stock'),('194202','ordinary'),('194741','link cut'),
                     ('195017','restart dst'),('195327','restart src')]:
        name='move-'+tag
        events,outcome_label = outcome(records[name])
        def samples(ext):
            data = read(name+'.'+ext+'.gz')
            pat=r'([0-9.]+) run (\w+) writer (\d+) turn \d+ \d+ MB/s longest (\d+) ms checked (\d+) GiB bad (\d+)'
            parsed = [re.fullmatch(pat,l) for l in data.splitlines()]
            require(all(parsed) and parsed,name+' bad sample format')
            return parsed
        a,b = samples('before'),samples('writers')
        require(len({x[2] for x in a+b})==1 and all(int(x[6])==0 for x in a+b),name+' run changed or bad pages')
        latest = lambda rows:{x[3]:int(x[5]) for x in rows}
        start,end = latest(a),latest(b)
        require(set(start)==set(end)==set('0123') and all(end[k]>start[k] for k in start),name+' missing writer progress')
        gap = max(int(x[4]) for x in b if float(x[1])>max(float(y[1]) for y in a))
        delta = sum(end.values())-sum(start.values())
        print(f'     {desc:12} {outcome_label:11} {gap:6} ms   {delta:9}          0')
    print('     *Difference of whole GiB lifetime counters across each sample.')
    print('     INCOMPLETE means the trace lacks a last-page event, even though')
    print('     writers progressed. The labelled fault comes from the run name.')

def guest():
    g = json.loads((DATA/'guest.json').read_text())
    print('04   One guest, two VMMs         /   standalone check-a')
    print('     UTC         First VMM                 Second VMM')
    print('                 sent     received         sent     received')
    for a,b in zip(g['first'],g['second']):
        require(abs((stamp(a['utc'])-stamp(b['utc'])).total_seconds())<1,'counters unsynchronised')
        print(f"     {a['utc'][11:19]}    {a['sent']:6,}    {a['received']:7,}         {b['sent']:6,}    {b['received']:7,}")
    require(g['first'] and g['second'] and any('WORK PASS' in l for l in g['check-a/first']),'missing guest work')
    for line in g['check-a/first']:
        print('     '+line.split(': ',1)[1])
    print('\n     Separate vx console excerpts')
    checks = []
    for key in ['vx/fill','vx/disk','vx/disk-again']:
        for line in g[key]:
            line = line.replace('straddle-fill: pass 0: ','')
            if ': ok ' in line:
                line,check = line.split(': ok ',1)
                checks.append(check)
                if key=='vx/disk-again':
                    continue
            print(textwrap.fill(line, width=78, initial_indent='     ', subsequent_indent='       '))
    require(len(checks)==2 and checks[0]==checks[1]=='200000|20000100000|6400000','database results differ')
    print('     SQLite before stop    ok  '+checks[0])
    print('     SQLite after start    ok  '+checks[1])
    print('     The counters and vx excerpts are from different tests.')

def main():
    check_files()
    records = json.loads((DATA/'moves.json').read_text())
    print('STRADDLE   /   Recorded test data   /   Virtax 0.1.23 baseline')
    print('Selected traces, December 2026. No live cluster is connected.')
    for section in [drain,postgres,memory,lambda _:guest()]:
        if '--step' in sys.argv:
            input('\nPress Enter for the next trace   ')
        print('\n'+'-'*72)
        section(records)
    print('\nFiles and listed checks verified. Incomplete traces remain unresolved.')

if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,IndexError) as exc:
        sys.exit('Verification failed. '+str(exc))
