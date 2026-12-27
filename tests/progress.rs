//! An instruction can need several pages at once, such as page tables it
//! marks. With the servers some way apart it must still get them all.

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant};

use straddle::engine::{at_home, Engine, Server};
use straddle::protocol::Want;
use straddle::secure::{Channel, Key};
use straddle::soft_memory::SoftMemory;
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 4, split: 2 };
const MACHINE: &str = "a machine";
/// One way, about as between two servers of one zone.
const AWAY: Duration = Duration::from_micros(250);
const INSTRUCTIONS: usize = 20;
/// Without contention an instruction needs three tries.
const MOST_TRIES: usize = 40;
const CHUNK: usize = 1 << 16;

/// Passes on what comes, each piece `AWAY` later than it came.
fn carry(mut from: TcpStream, mut to: TcpStream) {
    let (pieces, late) = mpsc::channel::<(Instant, Vec<u8>)>();
    thread::spawn(move || {
        for (due, piece) in late {
            while Instant::now() < due {
                std::hint::spin_loop();
            }
            if to.write_all(&piece).is_err() {
                return;
            }
        }
    });
    let mut piece = vec![0; CHUNK];
    while let Ok(read @ 1..) = from.read(&mut piece) {
        if pieces.send((Instant::now() + AWAY, piece[..read].to_vec())).is_err() {
            return;
        }
    }
}

fn start(server: Server, channel: Channel) -> Arc<Engine<SoftMemory>> {
    let memory = SoftMemory::new(LAYOUT.pages, |page| at_home(LAYOUT, server, page));
    Engine::start(memory, LAYOUT, server, channel).expect("the servers agree")
}

fn far_apart() -> (Arc<Engine<SoftMemory>>, Arc<Engine<SoftMemory>>) {
    let near = TcpListener::bind("127.0.0.1:0").expect("a port");
    let far = TcpListener::bind("127.0.0.1:0").expect("a port");
    let (near_at, far_at) = (near.local_addr().expect("an address"), far.local_addr().expect("an address"));
    thread::spawn(move || {
        let (here, _) = near.accept().expect("the first");
        let there = TcpStream::connect(far_at).expect("the second");
        for stream in [&here, &there] {
            stream.set_nodelay(true).expect("no delay of its own");
        }
        let (back, forth) = (there.try_clone().expect("a stream"), here.try_clone().expect("a stream"));
        thread::spawn(move || carry(here, there));
        carry(back, forth);
    });
    let key = Key::try_from([1; 32].as_slice()).expect("a key");
    let its_key = key.clone();
    let second = thread::spawn(move || {
        let channel = Channel::accept(&far, &its_key, MACHINE, |_, why| panic!("{why}")).expect("the first");
        start(Server::Second, channel)
    });
    let stream = TcpStream::connect(near_at).expect("the way");
    let first = start(Server::First, Channel::connect(stream, &key, MACHINE).expect("the second"));
    (first, second.join().expect("the second starts"))
}

/// Tries as a processor does: each try stops at the first page it lacks.
fn write_both(engine: &Engine<SoftMemory>) -> usize {
    for tries in 1.. {
        let lacking = (0..2).find(|&page| engine.memory.store(page, 0, 1).is_err());
        match lacking {
            Some(page) => engine.fault(page, Want::Write).expect("the servers share"),
            None => return tries,
        }
        assert!(tries < MOST_TRIES * INSTRUCTIONS, "no progress");
    }
    unreachable!("it tries until it has both")
}

#[test]
fn an_instruction_gets_both_its_pages_while_the_other_server_reads_them() {
    let (first, second) = far_apart();
    let done = Arc::new(AtomicBool::new(false));
    let (reader, over) = (first.clone(), done.clone());
    let reads = thread::spawn(move || {
        while !over.load(Ordering::Relaxed) {
            for page in 0..2 {
                if reader.memory.load(page, 0).is_err() {
                    reader.fault(page, Want::Read).expect("the servers share");
                }
            }
        }
    });
    let tries: Vec<_> = (0..INSTRUCTIONS).map(|_| write_both(&second)).collect();
    done.store(true, Ordering::Relaxed);
    reads.join().expect("the reader ends");
    let worst = tries.iter().max().expect("some");
    assert!(*worst <= MOST_TRIES, "{tries:?}");
}
