# From nothing to a machine on two servers

You need two servers with Intel processors that offer KVM, on one private network, and a computer of your own to work from. This guide uses two virtual machines at Google Cloud, which is what the scripts expect. [Other servers](#other-servers) says what to change.

On your own computer: `gcloud` (logged in), `ssh`, `rsync`, `jq`, `curl`, `python3` (3.9 or later), `perl` and `uuidgen`, and both repositories side by side:

```text
somewhere/straddle          this repository
somewhere/virtax-straddle   the patched virtax, which builds against ../straddle
```

All commands below run in `straddle`, on your own computer.

## 1. Settings

```bash
ssh-keygen -t ed25519 -f ~/.ssh/straddle_ed25519 -N ''
cp .cloud.example .cloud    # then put your project in it; .cloud is not committed
. ./.cloud
```

`.cloud` holds everything the scripts need to know: `STRADDLE_PROJECT`, `STRADDLE_ZONE` and `STRADDLE_KEY`, the private SSH key. The names of the servers are fixed: `dev` is the first, which also builds, and `dev2` the second.

## 2. Two servers

```bash
region=${STRADDLE_ZONE%-*}
gcloud config set project "$STRADDLE_PROJECT"
gcloud services enable compute.googleapis.com
gcloud compute networks create straddle --subnet-mode=custom
gcloud compute networks subnets create straddle --network=straddle --region="$region" --range=10.128.0.0/20
gcloud compute firewall-rules create ssh-from-home --network=straddle \
    --allow=tcp:22 --source-ranges="$(curl -fsS https://checkip.amazonaws.com)/32"
gcloud compute firewall-rules create straddle-peers --network=straddle \
    --allow=tcp:7000-7403,udp:6082 --source-tags=straddle-peer --target-tags=straddle-peer

for server in dev:100GB dev2:60GB; do
    gcloud compute instances create "${server%:*}" --zone="$STRADDLE_ZONE" \
        --machine-type=n2-standard-4 --enable-nested-virtualization --can-ip-forward \
        --image-family=ubuntu-2604-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size="${server#*:}" \
        --network=straddle --subnet=straddle --tags=straddle-peer --no-service-account --no-scopes \
        --max-run-duration=4h --instance-termination-action=STOP --no-restart-on-failure \
        --metadata=ssh-keys="ubuntu:$(cat "$STRADDLE_KEY.pub")"
done
```

virtax carries what machines on different servers say to each other over UDP 6082. Without it a machine that has moved cannot be reached from one on the other server.

The two cost about $0.45 an hour together, and stop by themselves after four hours. `scripts/dev down` stops one, `scripts/dev up` starts it again; `STRADDLE_SERVER=dev2` in front means the second.

Each server's KVM has to be loaded with `eptad=0`. Otherwise every walk of the guest's page tables counts as a write to them, and no page of them could be on both servers:

```bash
for server in dev dev2; do
    STRADDLE_SERVER=$server scripts/dev run 'echo "options kvm_intel eptad=0" | sudo tee /etc/modprobe.d/straddle.conf
        sudo modprobe -r kvm_intel && sudo modprobe kvm_intel && cat /sys/module/kvm_intel/parameters/eptad'
done    # prints N for each
```

## 3. Build

```bash
scripts/sync                                         # copies both repositories to dev
scripts/dev run 'bash straddle/scripts/build setup'  # about 40 minutes the first time
```

`setup` runs virtax's own `./setup --release`, which installs Rust, Go and the rest. Leave the word out later: a build after a change takes minutes. `scripts/build` then builds:

| What | Where, in the home directory of `dev` |
| --- | --- |
| the patched worker and VMM | `build/release/virtax-worker`, `build/release/virtax-vmm` |
| a program that boots a guest without a cluster | `build/release/examples/straddle-boot` |
| the guest's kernel: virtax's version and configuration, and our patch | `kernel/bzImage` |
| the guest's first program and its tools | `initramfs` |

## 4. Check it without a cluster

```bash
scripts/dev run 'sudo bash straddle/scripts/check-one-cpu'    # one CPU, memory on two sides
scripts/dev run 'sudo bash straddle/scripts/check-two-cpus'   # two CPUs, two VMMs, one server
scripts/two-servers copy                                      # gives dev2 what it needs for the next one
scripts/check-two-servers                                     # two CPUs on two servers
```

## 5. A cluster

Use servers that hold nothing else: `up` installs virtax on both, and `ours` and `stock` end every machine that runs.

```bash
scripts/cluster pool    # the disk both workers share: a sparse file on dev, over NVMe/TCP
scripts/cluster up      # virtax's own installer puts release 0.1.23 on both servers
scripts/cluster ours    # puts our worker, VMM and guest in place of the release's
scripts/dev run 'bash straddle/scripts/make-disk'    # Debian on a disk, for the last part of check-vx
scripts/check-vx        # a machine's whole life on two workers, about four minutes
```

Then use it yourself:

```bash
disk=$(scripts/cluster vx disk create 1G --name unused --json | jq -r .id)
scripts/cluster vx machine create "$disk" --kind efi --cpus 2 --memory 1G --on one --label straddle.with=one,two
scripts/cluster vx machine list
```

For the console, log in to `dev` with `ssh -t` and the key from `.cloud`. `scripts/cluster vx` has put `vx` and its key there:

```bash
export VIRTAX_API=$(hostname -I | cut -d' ' -f1) VIRTAX_API_KEY=$(cat ~/.vx-key)
~/.local/bin/vx machine console MACHINE
```

## 6. Moves that finish

Each of these makes its machines the first time, says `PASS`, `FAIL` or `INCOMPLETE` with the reason, and exits with 0 only when everything it wants to see is there. They slow the network between the servers to the rate given.

```bash
scripts/check-move 1gbit                             # programs that rewrite 4 GiB, about four minutes
scripts/check-move 1gbit cut                         # and with the network cut on the way
scripts/check-postgres 1gbit                         # a busy Postgres, with a client connected
scripts/check-drain 1gbit                            # the server of the first machine, taken out of service
scripts/check-drain 1gbit reboot                     # and started again while it still has pages
```

Each works by itself, in any order, with one condition: `check-drain` drains the server that `mover` is on, and moves whatever else is there. With `reboot` that must be server two, because server one also runs virtax's control node and the shared disk, and `mover` must be the only machine on it. `scripts/cluster vx machine list` says where each is; `scripts/check-move 1gbit` moves `mover` to the other.

virtax as released, for comparison. Putting it in place ends every machine, so the checks make new ones; remove the old ones first:

```bash
scripts/cluster vx machine list                      # then `scripts/cluster vx machine remove ID --disks all`
scripts/cluster stock
EXPECT=abort scripts/check-move 1gbit                # says EXPECTED_ABORT, and exits with 0
EXPECT=held-up scripts/check-drain 1gbit             # tries for ten minutes
GIVE_UP=8400 EXPECT=held-up scripts/check-drain 1gbit    # as long as we once did
```

`JOBS`, `TABLES`, `PROCS` and `MIB` count only when a machine is made: a running `database` or `mover` is used as it is. To take the limit off the network again: `bash -c '. scripts/servers; . moves/steps.sh; limit off'`.

After a server was stopped or started again, the shared disk, the extra address of `dev` and our host module are gone. Bring them back, then virtax:

```bash
scripts/cluster pool
scripts/dev run 'sudo systemctl restart virtax-control virtax-console'
scripts/cluster ours
```

`scripts/cluster wipe` forgets the cluster with every machine and disk in it.

## When something does not work

- **`the server does not answer over SSH`**: your own address has changed. Update the rule `ssh-from-home`.
- **`REMOTE HOST IDENTIFICATION HAS CHANGED`**: you made the servers anew. Remove `.known_hosts`.
- **`needs an Intel processor and its KVM loaded with eptad=0`**: step 2, on that server.
- **`this worker is held up`** in the worker's log: the cluster runs a later virtax than the fork is merged with.

## Other servers

- `scripts/servers` alone asks `gcloud` for the servers' addresses, and `scripts/dev` starts and stops them. Replace those few lines.
- `scripts/cluster` names the network interface `ens4`, and `10.128.0.250` as a second address for `dev`, because each of virtax's nodes wants its own and `dev` runs two. `dev2` reaches it through the first address, by `iptables` rules that `pool` sets on both; ports 7202 and 7203 are for that.
- The servers reach each other at ports 7000 to 7403: 7100 is the shared disk, 7300 to 7399 are the machines on two servers, the rest is virtax's.

## Clean up

```bash
gcloud compute instances delete dev dev2 --zone="$STRADDLE_ZONE"
gcloud compute firewall-rules delete ssh-from-home straddle-peers
gcloud compute networks subnets delete straddle --region="${STRADDLE_ZONE%-*}"
gcloud compute networks delete straddle
```
