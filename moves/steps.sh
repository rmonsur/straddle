# For the scripts that move a machine, from the repository's root, after
# `. scripts/servers`: the network between the servers, and their machines.
pool_port=7100
vx() { scripts/cluster vx "$@"; }
field() { python3 -c "import json,sys; print(json.load(sys.stdin).get('$1') or '')"; }

# limit RATE: what the servers may send each other, both ways. The pool is not
# slowed: here the first server has it, but it stands for storage that has a
# network of its own. On the slowed link connections take turns, as they do on
# Ubuntu by default: a small answer does not wait behind all of a move.
limit() {
    local rate=$1
    first run "$(slowed "$rate" "$(private dev2)")" & local one=$!
    second run "$(slowed "$rate" "$(private dev)")" & local two=$!
    wait $one && wait $two
}
slowed() {
    echo "sudo tc qdisc del dev ens4 root 2> /dev/null; [ $1 = off ] || {
        sudo tc qdisc add dev ens4 root handle 1: htb default 10 &&
        sudo tc class add dev ens4 parent 1: classid 1:10 htb rate 10gbit quantum 60000 &&
        sudo tc class add dev ens4 parent 1: classid 1:20 htb rate $1 burst 256k quantum 60000 &&
        sudo tc qdisc add dev ens4 parent 1:20 fq_codel &&
        sudo tc filter add dev ens4 parent 1: protocol ip prio 1 u32 match ip sport $pool_port 0xffff flowid 1:10 &&
        sudo tc filter add dev ens4 parent 1: protocol ip prio 1 u32 match ip dport $pool_port 0xffff flowid 1:10 &&
        sudo tc filter add dev ens4 parent 1: protocol ip prio 2 u32 match ip dst $2/32 flowid 1:20; }"
}

# The images of the machines, by digest: a tag may be another image tomorrow.
PYTHON=python:3-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
# shellcheck disable=SC2034 # scripts/check-postgres reads it.
POSTGRES=postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325

# running NAME: the id of the machine of that name that runs, if there is one.
running() {
    vx machine list --json | python3 -c "
import json, sys
print(next((m['id'] for m in json.load(sys.stdin)['machines'] if m.get('name') == '$1' and m.get('phase') == 'running'), ''))"
}

is_ready() { [ "$(vx disk get "$1" --json | field ready)" = True ]; }

# make NAME IMAGE PROGRAM CREATE-OPTIONS...: the id of a new machine that runs
# PROGRAM's text, as the last word of the command the options begin.
make() {
    local name=$1 image=$2 program=$3 disk; shift 3
    disk=$(vx disk from-image "$image" --name "$name" --json | field id)
    for _ in $(seq 60); do is_ready "$disk" && break; sleep 1; done
    vx machine create "$disk" --name "$name" --json "$@" --command "$(cat "$program")" | field id
}

# forget NAME: ends the machines of that name, and their disks.
forget() {
    local id
    for id in $(vx machine list --json | python3 -c "
import json, sys
print(*(m['id'] for m in json.load(sys.stdin)['machines'] if m.get('name') == '$1'))"); do
        vx machine stop "$id" --wait > /dev/null 2>&1
        vx machine remove "$id" --disks all > /dev/null || return 1
    done
}

# nothing_runs: says which machine runs all the same.
nothing_runs() {
    local left
    left=$(vx machine list --json | python3 -c "
import json, sys
print(*(m.get('name') or m['id'] for m in json.load(sys.stdin)['machines'] if m.get('phase') != 'stopped'))") || return 1
    [ -z "$left" ] || { echo "other machines are there, remove them first: $left" >&2; return 1; }
}

# both_alive: waits until virtax counts on both workers again.
both_alive() {
    for _ in $(seq 60); do [ "$(vx node list | grep -c alive)" = 2 ] && return; sleep 2; done
    return 1
}

# make_writers [CREATE-OPTIONS...]: the id of a new machine of PROCS writers of
# MIB MiB each.
make_writers() {
    make mover "$PYTHON" moves/writer.py --command python3 --command -c --cpus "${PROCS:-4}" \
        --memory "${MEMORY:-6G}" --env "PROCS=${PROCS:-4}" --env "MIB=${MIB:-1024}" "$@"
}
