//! Two engines in one process, some way apart when a test wants it.

use std::io::{self, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant};

use straddle::engine::{at_home, Engine, Memory, Server};
use straddle::protocol::Access;
use straddle::secure::{Channel, Key};
use straddle::soft_memory::SoftMemory;
use straddle::wire::{Layout, PageBytes};

const MACHINE: &str = "a machine";
const CHUNK: usize = 1 << 16;

/// The way between the two servers.
#[derive(Clone, Default)]
pub struct Way {
    /// How long a byte takes, one way.
    pub away: Duration,
    /// Once set, nothing arrives any more, and nobody is told.
    pub cut: Arc<AtomicBool>,
}

impl Way {
    fn carry(self, mut from: TcpStream, mut to: TcpStream) {
        let (pieces, late) = mpsc::channel::<(Instant, Vec<u8>)>();
        let cut = self.cut.clone();
        thread::spawn(move || {
            for (due, piece) in late {
                while Instant::now() < due {
                    std::hint::spin_loop();
                }
                if !cut.load(Ordering::Relaxed) && to.write_all(&piece).is_err() {
                    return;
                }
            }
        });
        let mut piece = vec![0; CHUNK];
        while let Ok(read @ 1..) = from.read(&mut piece) {
            if pieces.send((Instant::now() + self.away, piece[..read].to_vec())).is_err() {
                return;
            }
        }
    }

    /// The two ends of a connection that goes this way.
    pub fn channels(self) -> (Channel, Channel) {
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
            let way = self.clone();
            thread::spawn(move || way.carry(here, there));
            self.carry(back, forth);
        });
        let key = Key::try_from([1; 32].as_slice()).expect("a key");
        let its_key = key.clone();
        let second = thread::spawn(move || {
            Channel::accept(&far, &its_key, MACHINE, |_, why| panic!("{why}")).expect("the first")
        });
        let stream = TcpStream::connect(near_at).expect("the way");
        let first = Channel::connect(stream, &key, MACHINE).expect("the second");
        (first, second.join().expect("the second is met"))
    }
}

/// Both engines over `channels`, each with the memory `memory` makes for it.
pub fn engines<M: Memory>(
    layout: Layout,
    channels: (Channel, Channel),
    memory: impl Fn(SoftMemory, Server) -> M,
) -> (Arc<Engine<M>>, Arc<Engine<M>>) {
    let soft = |server| SoftMemory::new(layout.pages, |page| at_home(layout, server, page));
    let (first, second) = (memory(soft(Server::First), Server::First), memory(soft(Server::Second), Server::Second));
    let (to_second, to_first) = channels;
    let other = thread::spawn(move || Engine::start(second, layout, Server::Second, to_first));
    let first = Engine::start(first, layout, Server::First, to_second).expect("the servers agree");
    (first, other.join().expect("the second starts").expect("the servers agree"))
}

/// Memory whose pages take long to drop, or cannot be.
pub struct Dropping {
    pub soft: SoftMemory,
    pub takes: Duration,
    pub fails: bool,
}

impl Memory for Dropping {
    fn install(&self, page: u64, bytes: Box<PageBytes>, access: Access) -> io::Result<()> {
        self.soft.install(page, bytes, access)
    }

    fn protect(&self, page: u64) -> io::Result<()> {
        self.soft.protect(page)
    }

    fn unprotect(&self, page: u64) -> io::Result<()> {
        self.soft.unprotect(page)
    }

    fn read(&self, page: u64) -> io::Result<Box<PageBytes>> {
        self.soft.read(page)
    }

    fn drop_page(&self, page: u64) -> io::Result<()> {
        thread::sleep(self.takes);
        match self.fails {
            true => Err(io::Error::other("the page does not go")),
            false => self.soft.drop_page(page),
        }
    }

    fn wake(&self, page: u64) -> io::Result<()> {
        self.soft.wake(page)
    }
}
