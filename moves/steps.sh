# For the scripts that move a machine, from the repository's root, after
# `. scripts/servers`. What `went` gathers is in $log.*, for moves/report.py.
pool_port=7100
vx() { scripts/cluster vx "$@"; }
field() { python3 -c "import json,sys; print(json.load(sys.stdin).get('$1') or '')"; }
now() { date -u '+%Y-%m-%d %H:%M:%S'; }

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

said() { "$1" run "sudo journalctl -u virtax-worker --since '$began UTC' -o cat --no-pager" | sed -E 's/\x1b\[[0-9;]*m//g'; }

# during FAULT: has it happen once the machine runs there and pages still come.
during() {
    local workers="tcp -m multiport --ports 7202,7203,7402,7403"
    for _ in $(seq 150); do
        said "$target" | grep -q 'runs here before all' && break
        sleep 1
    done
    echo "pages still come: $1"
    case $1 in
    # The server that is cut off ends the cut itself, whatever happens here.
    cut) second run "for chain in INPUT OUTPUT; do sudo iptables -I \$chain -p $workers -j DROP; done; sleep 10
        for chain in INPUT OUTPUT; do sudo iptables -D \$chain -p $workers -j DROP; done" ;;
    restart-target) "$target" run 'sudo systemctl restart virtax-worker' ;;
    restart-source) "$source" run 'sudo systemctl restart virtax-worker' ;;
    esac
}

# move MACHINE LOG [FAULT]: to the server it is not on, until all of it is there.
move() {
    local machine=$1 fault=${3:-} from to; log=$2
    [ -n "$machine" ] || { echo "there is no machine to move" >&2; return 1; }
    from=$(vx machine get "$machine" --json | field on)
    [ "$from" = one ] && to=two source=first target=second || { to=one source=second target=first; }
    began=$(now) SECONDS=0
    echo "$machine moves from $from to $to${fault:+, with $fault}"
    [ -z "$fault" ] || during "$fault" & local faults=$!
    perl -e 'alarm shift; exec @ARGV' "${GIVE_UP:-420}" scripts/cluster vx machine move "$machine" --to "$to" --wait > "$log.vx" 2>&1
    echo "vx answered after $SECONDS s: $(tail -1 "$log.vx")"
    wait $faults
    for _ in $(seq 60); do
        said "$target" > "$log.target"
        grep -q 'runs here before all' "$log.target" || break
        ! grep -qE 'every page of the moved machine is here|still to come are' "$log.target" || break
        sleep 3
    done
    said "$source" > "$log.source"
}
