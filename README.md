# straddle

Page coherence between two servers that run one virtax machine. The patched virtax is in [virtax-straddle](https://github.com/rmonsur/virtax-straddle), and expects this repository beside it, as `straddle`.

**State:** one Linux guest boots across two real servers. Each runs a patched virtax VMM with one of the guest's two CPUs, and is home to part of its memory. Launching it through `vx` comes next.

- `src/home.rs`, `src/remote.rs`: the protocol, as pure functions
- `src/engine.rs`: runs it for every page over one TCP connection
- `src/soft_memory.rs`: stand-in for the machine's memory
- `src/real_memory.rs`, `src/userfault.rs`: memory a virtual machine can run on (Linux)
- `tests/model.rs`: visits every state one page can reach
- `tests/two_processes.rs`: two processes share memory and look for lost or reordered writes

Run `cargo test --release`, and `scripts/test-linux` for the kernel-enforced memory (needs Docker).

## The one-CPU guest

`scripts/check-one-cpu` runs on a Linux server with KVM, next to the patched virtax VMM. On 27 December, on a Google Cloud `n2-standard-4`:

- A 640 MiB machine, 512 MiB of it lent by the other side, wrote and read back 420 MiB correctly. Its own side never held more than 160 MiB: the 128 MiB it is home to, and the 32 MiB it may borrow.
- When the lending side is killed, the machine ends within a second and says why.
- It is slow: filling memory ran at about 15 MiB/s in that setup.

## The two-CPU guest

`guest/build-kernel` builds the guest's kernel: virtax's own version and configuration, a slower tick, and one patch that sends what is meant for the other CPU through I/O ports. `scripts/check-two-cpus` boots the guest. On 27 December, on one `n2-standard-4`, all 11 boots passed:

- `nproc` is 2. Seen from the host, one VMM runs only CPU 0 and the other only CPU 1.
- A program with a thread on each CPU finds the right number of primes, and its shared counters lose nothing.
- When the second VMM is killed, the machine ends within a second and says why.

The guest has a serial console and an initramfs; it has no disk or network, because virtax's devices reach its memory without the protocol seeing it.

## On two real servers

`scripts/check-two-servers` runs from your own computer against two servers. On 27 December, on two Google Cloud `n2-standard-4` in one zone, with a round trip of at least 163 microseconds between the VMMs:

- All four boots passed, two machines at a time. `nproc` is 2, and every total of the test program is right.
- Counting the primes below ten million was 1.29 to 1.86 times as fast on both CPUs as on one.
- When either server's VMM is killed, the other one says why and ends within a second.
- A 640 MiB machine with 512 MiB of it on the second server wrote and read back 420 MiB correctly. The first server never held more than 155 MiB of it, sampled every few seconds.
- It is slow where the CPUs share: a boot takes about 20 seconds alone, and 26 to 45 with two machines at a time. `scripts/busiest` names the pages that go back and forth most; the tick counter's page leads.

## Not secure on a shared network

The two servers do not yet prove to each other who they are, and the machine's memory travels between them unencrypted. Whoever reaches the port can read and change the machine's memory. Run it only where nobody else can reach the port: a private network with a firewall rule for the two servers, as in the tests above, or a WireGuard tunnel between them.

## Licence

Straddle is under the Apache License 2.0 (`LICENSE`). The patch to the guest's kernel, `guest/*.patch`, is under GPL-2.0-only, as Linux is.
