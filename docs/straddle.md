# One machine on two servers

Page coherence between two servers that run one virtax machine. The patched virtax is in [virtax-straddle](https://github.com/rmonsur/virtax-straddle), and expects this repository beside it, as `straddle`.

One Linux guest boots across two real servers. Each runs a patched virtax VMM with one of the guest's two CPUs, and is home to half of its memory. The guest sees one machine: `nproc` says 2, and its memory is the sum of both parts.

**State:** this works on a real virtax cluster of two servers. virtax's own `vx` starts the machine, stops it and opens its console, and the connection between the servers is authenticated and encrypted.

```text
$ vx machine console mch_ff10bcda93d9ad1a76ff
straddle# nproc
2
straddle# head -1 /proc/meminfo
MemTotal:         986620 kB
straddle# straddle-work
straddle-work: one processor counts the primes in 6.16s
straddle-work: processor 0 searched 4950000 numbers
straddle-work: processor 1 searched 5050000 numbers
straddle-work: one processor counts the primes in 5.61s
straddle-work: 2 processors count them in 3.46s, 1.62 times as fast
straddle-work: 2 threads, 664579 primes, 40000 adds, 4000 locked adds, 3.8s
```

**To run it yourself,** from two empty servers to a machine on both: [docs/setup.md](setup.md).

## What is new, and where

virtax runs a machine on one server. What we added:

- **This repository:** the coherence protocol, the encrypted connection, the patch to the guest's kernel, and the checks.
- **In the fork's VMM,** `worker/vmm/src/vm/straddle/`: makes a VMM one side of a machine. It shares the memory, carries interrupts and device accesses, starts the second CPU, and keeps its clock at the first's.
- **In the fork's worker,** `worker/bin/src/work/straddle.rs`: starts a machine on two workers from a label.

The fork also holds the [moves that finish](moves.md), which have nothing to do with these. The rest is virtax 0.1.23 as released, but for the few lines that call either. `git diff 5e2917f34` there shows all of it on the branch `entry`; the controller's part is on [a branch of its own](https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8).

## How it works

- **Memory.** Every 4 KiB page has a home on one server. A server may hold a page to read together with the other, or to write alone. When a CPU touches a page its server does not hold, Linux stops it (`userfaultfd`), the page comes over the network, and the CPU goes on. Each server holds only so much of the other's part and sends the rest back.
- **Progress.** A server keeps a page that just came for 100 microseconds, so that the instruction that wanted it can finish. One instruction can need several pages at once, and each takes longer than that to come. In early runs a CPU could try the same instruction tens of thousands of times, and one boot in four took over a minute. So a page that keeps going back and forth is kept for 2 milliseconds every eighth time (`src/hold.rs`, `tests/progress.rs`).
- **The second CPU.** The guest's kernel starts it, and interrupts it, through I/O ports in place of the interrupt controller. The VMM carries those to the other server.
- **Devices.** They all belong to the first server. What the second CPU says to them is forwarded.
- **Time.** The guest takes the clocks of its CPUs to be equal. The second server sets its CPU's clock to the first's, and compares the two every second, since no two servers' clocks tick quite alike. It corrects its own only when it must be wrong, and never lets it go back.
- **When a server is lost,** half of the memory is lost with it, so the other VMM says why and ends the machine. A server that has nothing to send says every half second that it is there. After 10 seconds of silence it counts as lost; a shorter cut of the network only makes the guest wait.

- `src/home.rs`, `src/remote.rs`: the protocol, as pure functions
- `src/engine.rs`: runs it for every page over one connection
- `src/asking.rs`: asks the other server something, such as what a device says, and waits for the answer
- `src/clock.rs`: how far one server's clock is from the other's
- `src/guest.rs`: the I/O ports the guest's kernel and the VMM have agreed on
- `src/hold.rs`: how long a server keeps a page that just came
- `src/secure.rs`: that connection, authenticated and encrypted
- `src/soft_memory.rs`: stand-in for the machine's memory
- `src/real_memory.rs`, `src/userfault.rs`: memory a virtual machine can run on (Linux)
- `tests/model.rs`: visits every state one page can reach
- `tests/secure.rs`: what a server without the key tries, and is refused
- `tests/failures.rs`: a slow, a failing and a silent server
- `tests/two_processes.rs`: two processes share memory and look for lost or reordered writes

Run `cargo test`, and `scripts/test-linux` for the kernel-enforced memory (needs Docker). `scripts/coverage` runs on the first server: the tests run 94.9 % of the library's lines.

## The one-CPU guest

`scripts/check-one-cpu` runs on a Linux server with KVM, next to the patched virtax VMM. On 27 December, on a Google Cloud `n2-standard-4`:

- A 640 MiB machine, 512 MiB of it lent by the other side, wrote and read back 420 MiB correctly. Its own side never held more than 160 MiB: the 128 MiB it is home to, and the 32 MiB it may borrow.
- When the lending side is killed, the machine ends within a second and says why.
- It is slow: filling memory ran at about 15 MiB/s in that setup.

## The two-CPU guest

`guest/build-kernel` builds the guest's kernel: virtax's own version and configuration, a slower tick, and one patch that sends what is meant for the other CPU through I/O ports. `scripts/check-two-cpus` boots the guest. On 27 December, on one `n2-standard-4`, all 6 boots of the present version passed:

- `nproc` is 2. Seen from the host, one VMM runs only CPU 0 and the other only CPU 1.
- A program with a thread on each CPU finds the right number of primes, and its shared counters lose nothing.
- When the second VMM is killed, the machine ends within a second and says why.

In this check the guest has a serial console and an initramfs. With `vx` it can have a disk as well: see [A disk](#a-disk).

## On two real servers

`scripts/check-two-servers` runs from your own computer against two servers. On 27 December, on two Google Cloud `n2-standard-4` in one zone, which are virtual machines themselves, with the connection encrypted. An unencrypted round trip between the VMMs took at least 163 microseconds.

- All 8 boots of the present version passed, two machines at a time. `nproc` is 2, and every total of the test program is right.
- Counting the primes below ten million was 1.33 to 1.78 times as fast on both CPUs as on one that stays on the first server.
- When either server's VMM is killed, the other one says why and ends within a second.
- Before encryption was added, a 640 MiB machine with 512 MiB of it on the second server wrote and read back 420 MiB correctly. The first server never held more than 155 MiB of it, sampled every few seconds.
- It is slow where the CPUs share: with two machines at a time, a boot takes 19 to 28 seconds. `scripts/busiest` names the pages that go back and forth most; the pages of the kernel's page tables and its tick counter lead.

## Starting one with vx

A machine runs on two workers when it has the label `straddle.with`, which names both:

```bash
DISK=$(vx disk create 1G --name unused --json | jq -r .id)
vx machine create "$DISK" --kind efi --cpus 2 --memory 1G --on one --label straddle.with=one,two
```

Both, because `--on` holds for the first start only: the cluster may start the machine again on the other one. The worker the machine is on asks the other, over virtax's own calls between workers, to run its side. The control node, the API and `vx` are virtax's own, unchanged. The machine gets a shell on its console; it does not see the disk that `vx` wants it to have.

### Seen from both servers

`nproc` says 2 on any machine with two CPUs. So `scripts/watch-split MACHINE` asks the two servers instead, by what Linux says of each VMM's threads and by the VMMs' own logs, while the test program runs. On 30 December:

| | server one, `dev` | server two, `dev2` |
|---|---|---|
| The VMM's process | `virtax-vmm`, 38505 | `virtax-vmm`, 2778 |
| The only CPU of the machine it runs | `virtax-cpu-0` | `virtax-cpu-1` |
| Pages sent and received | 45,991 and 48,287 | 48,287 and 45,991 |

The program on the one console found 664,579 primes with a thread on each CPU, and its counters lost none of 40,000 atomic adds and 4,000 under a lock.

With two such machines running at once, it told their VMMs apart, and what one side of each had sent was what its other side had received. [Both screens are kept](../evidence/README.md).

`scripts/compare-split` runs the same program in an ordinary virtax machine with two CPUs on the first server. Three runs each, one after the other:

| | One CPU | Two CPUs, against one |
|---|---|---|
| Ordinary machine, one server | 5.6 s | 1.94, 1.96 and 1.96 times as fast |
| Machine on two servers | 6.3 s | 1.62, 1.62 and 1.75 times as fast |

The ordinary machine boots virtax's own kernel, the other the same version with our patch. This program keeps to its own memory, which is the best case for two servers; [compressing files](#a-disk) is a bad one.

### A disk

`scripts/make-disk`, on worker `one`, makes a file that holds Debian 13 with a compiler and SQLite. A machine whose second label is `--label straddle.disk=debian` boots from it. The file is on that one server; it is not one of virtax's own replicated disks, so such a machine can start on worker `one` only.

The first server's VMM serves the disk and touches the guest's memory as the first CPU does, so pages the second server holds come over first. An interrupt of the disk for the second CPU is sent to its server. On 28 December, with `straddle-disk-work`:

- The first CPU compiled 8 C files in 5.7 seconds. The second CPU, on the other server, wrote 200,000 rows to an SQLite database on the disk. After the machine was stopped and started, the database passed SQLite's integrity check and held the same rows.
- **Two CPUs were slower than one at this kind of work.** Compressing 33 MB of files took 9.7 seconds on one CPU and 31.1 on both, with the same files as the result (one run, with a build running on the first server at the time). Starting programs and using files keeps both CPUs in the kernel, whose own pages then go back and forth. Work that stays in a program's own memory, such as counting primes, does gain.

`vx machine get` says why when such a machine cannot start: `Waiting for: the cluster has no worker nobody, which straddle.with names`.

`scripts/cluster` makes such a cluster of two servers, from your own computer: `pool`, then `up`, which runs virtax's own installer, then `ours`, which puts our worker, VMM and guest in place of the release's. It pins virtax 0.1.23, the release the fork is merged with: our worker would do nothing in a cluster of a later one whose rules it does not know.

`scripts/check-vx` goes through the life of such machines, all at the same time. Everything passed on 27 December, twice, again on 28 December with the disk part added, and twice on 30 December. The numbers are of the first day:

- `nproc` is 2, and the prime count was 1.58 and 1.26 times as fast on both CPUs as on one.
- One program filled 640 MiB and read it back right, more than the 512 MiB either server is home to. Writing took 42 seconds and reading 21.
- When the second server's VMM was killed, `vx` showed the machine as stopped within 4 seconds, and `vx machine start` started it again.
- A machine placed on worker `two` has its second side on `one`. It went on after its network was cut for 3 seconds. When the network stayed cut, both sides had ended within 18 seconds.
- `vx machine stop` presses the guest's power button, and both sides had ended within 5 seconds. A reboot of the guest ends both sides too.
- A pause is refused, and the machine keeps running.
- Four CPUs, a worker that does not exist, and a machine's own worker as the second are refused with the reason.

## Security

The two sides prove to each other that they have the machine's key, and encrypt everything after that ([Noise](https://noiseprotocol.org), `NNpsk0` with X25519, AES-256-GCM and SHA-256, from the `snow` library). A side that lacks the key, or has another machine's, is refused before it learns anything of the machine, and does not keep the right one waiting. Messages that were changed, left out or sent again do not open. Keys made for each connection protect it, so a machine key that leaks later does not open what was recorded.

With `vx`, both workers make the machine's key from the cluster's `node_key`, the machine's id and a number fresh for each start. The key itself is never sent.

What this does not cover:

- virtax's nodes send the `node_key` to each other without encryption. Whoever can read that traffic can make a machine's key too, and could then stand between the two servers. Keep the cluster's network private.
- Each server can read and change the whole machine, as any host can.
- A stranger who keeps more than 16 connections open to the port can delay the start: each is given two seconds.

## Limits

- Two servers, two CPUs, and up to 3 GiB of memory in one piece.
- No network. The disk is a file on the first server, not one of virtax's own.
- Two CPUs are slower than one where both are busy in the kernel: see [A disk](#a-disk).
- The machine cannot be paused, moved, saved or resized; the VMM refuses. `vx machine pause` itself reports no error, as it does not wait for the answer.
- When the guest reboots, the machine stops. `vx machine start` starts it again.
- Intel servers with `options kvm_intel eptad=0`. The VMM refuses to run a side anywhere else.
- `vx` shows the machine on the first worker only. virtax's placement knows of the second side only what is used of its server's memory at the time. That is the half it lends, less the pages the first server writes to just then, and what it borrows; each of the two is up to a quarter of the machine. So a server that is nearly full can be given another machine and run out.
- The guest is told which half of its memory is near each CPU (NUMA, through ACPI's SRAT), but the kernel's own data is still shared, and that is what costs.
- It is an experiment. Other systems have spread one guest over several servers before: [GiantVM](https://github.com/GiantVM) is one, and TidalScale sold another.

## Licence

Straddle is under the Apache License 2.0 (`../LICENSE`). The patch to the guest's kernel, `../guest/*.patch`, is under GPL-2.0-only, as Linux is.
