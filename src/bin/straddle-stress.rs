//! One of two processes that share memory and try to catch it being wrong.
//!
//! `straddle-stress first|second ADDRESS soft|real [SHARE]`: the first listens and
//! the second connects. `soft` checks access in software, `real` has the kernel
//! do it (Linux, as root). SHARE divides the work, for slow machines.
//! STRADDLE_KEY_FILE names the file with the key that both have.

use std::env;
use std::error::Error;
use std::io::{self, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::Instant;

use straddle::ending::Broken;
use straddle::engine::{at_home, Engine, Memory, Server};
use straddle::secure::{Channel, Key};
use straddle::soft_memory::{Fault, SoftMemory, WORDS};
use straddle::wire::Layout;

const LAYOUT: Layout = Layout { pages: 64, split: 32 };
const MACHINE: &str = "straddle-stress";
const THREADS: u64 = 3;
const ADDS: u64 = 20_000;
const ROUNDS: u64 = 2_000;
const SERVERS: u64 = 2;

/// The first pages of each home are for the servers to meet and to pass
/// messages; the counters are in the others.
const MEETING: u64 = 0;
const FLAG: u64 = 1;
const LETTER: u64 = 33;
const RESERVED: [u64; 3] = [MEETING, FLAG, LETTER];

/// The shared memory as a program sees it: every access succeeds in the end.
trait Cells: Send + Sync {
    fn load(&self, page: u64, word: usize) -> Result<u64, Broken>;
    fn store(&self, page: u64, word: usize, value: u64) -> Result<(), Broken>;
    fn add(&self, page: u64, word: usize, more: u64) -> Result<u64, Broken>;
}

fn patiently<T>(
    engine: &Engine<SoftMemory>,
    page: u64,
    access: impl Fn(&SoftMemory) -> Result<T, Fault>,
) -> Result<T, Broken> {
    loop {
        match access(&engine.memory) {
            Ok(value) => return Ok(value),
            Err(Fault(want)) => engine.fault(page, want)?,
        }
    }
}

impl Cells for Engine<SoftMemory> {
    fn load(&self, page: u64, word: usize) -> Result<u64, Broken> {
        patiently(self, page, |memory| memory.load(page, word))
    }

    fn store(&self, page: u64, word: usize, value: u64) -> Result<(), Broken> {
        patiently(self, page, |memory| memory.store(page, word, value))
    }

    fn add(&self, page: u64, word: usize, more: u64) -> Result<u64, Broken> {
        patiently(self, page, |memory| memory.add(page, word, more))
    }
}

#[cfg(target_os = "linux")]
impl Cells for Engine<straddle::real_memory::RealMemory> {
    fn load(&self, page: u64, word: usize) -> Result<u64, Broken> {
        Ok(self.memory.word(page, word).load(Ordering::Acquire))
    }

    fn store(&self, page: u64, word: usize, value: u64) -> Result<(), Broken> {
        self.memory.word(page, word).store(value, Ordering::Release);
        Ok(())
    }

    fn add(&self, page: u64, word: usize, more: u64) -> Result<u64, Broken> {
        Ok(self.memory.word(page, word).fetch_add(more, Ordering::AcqRel))
    }
}

fn wait_for<M: Memory>(engine: &Engine<M>, page: u64, word: usize, value: u64) -> Result<(), Broken>
where
    Engine<M>: Cells,
{
    while engine.load(page, word)? < value {
        // A copy that may be read never faults, so nothing else would tell
        // this loop that the server it waits for is gone.
        engine.check()?;
        thread::yield_now();
    }
    Ok(())
}

fn meet<M: Memory>(engine: &Engine<M>, meeting: usize) -> Result<(), Broken>
where
    Engine<M>: Cells,
{
    engine.add(MEETING, meeting, 1)?;
    wait_for(engine, MEETING, meeting, SERVERS)
}

/// xorshift64: the same places in every run of one seed.
fn random(state: &mut u64) -> u64 {
    *state ^= *state << 13;
    *state ^= *state >> 7;
    *state ^= *state << 17;
    *state
}

fn counter_page(random: u64) -> Option<u64> {
    Some(random % LAYOUT.pages).filter(|page| !RESERVED.contains(page))
}

/// Many threads on both servers add to the same words: no add may be lost.
fn add<M: Memory>(engine: &Engine<M>, seed: u64, adds: u64) -> Result<(), Broken>
where
    Engine<M>: Cells,
{
    let mut state = seed;
    let mut done = 0;
    while done < adds {
        let Some(page) = counter_page(random(&mut state)) else { continue };
        let word = random(&mut state) as usize % WORDS;
        engine.add(page, word, 1)?;
        done += 1;
    }
    Ok(())
}

fn total<M: Memory>(engine: &Engine<M>) -> Result<u64, Broken>
where
    Engine<M>: Cells,
{
    let pages = (0..LAYOUT.pages).filter_map(counter_page);
    pages
        .flat_map(|page| (0..WORDS).map(move |word| (page, word)))
        .try_fold(0, |sum, (page, word)| Ok(sum + engine.load(page, word)?))
}

/// Writes a letter on one page, then raises a flag on another with another
/// home: whoever sees the flag must see the letter. The servers take turns.
fn pass_letters<M: Memory>(engine: &Engine<M>, server: Server, rounds: u64) -> Result<(), Box<dyn Error>>
where
    Engine<M>: Cells,
{
    let mine = u64::from(server == Server::Second);
    for round in 1..=rounds {
        if round % SERVERS == mine {
            for word in 0..WORDS {
                engine.store(LETTER, word, round)?;
            }
            engine.store(FLAG, 0, round)?;
        } else {
            wait_for(engine, FLAG, 0, round)?;
            let (first, last) = (0, WORDS - 1);
            for word in [first, last] {
                let read = engine.load(LETTER, word)?;
                if read != round {
                    return Err(format!("round {round}: the flag was up, the letter said {read}").into());
                }
            }
        }
    }
    Ok(())
}

fn evict_until<M: Memory>(engine: &Engine<M>, over: &AtomicBool, seed: u64) -> Result<(), Broken>
where
    Engine<M>: Cells,
{
    let mut state = seed;
    while !over.load(Ordering::Relaxed) {
        engine.evict(random(&mut state) % LAYOUT.pages)?;
        thread::yield_now();
    }
    Ok(())
}

fn stress<M: Memory>(engine: &Arc<Engine<M>>, server: Server, share: u64) -> Result<(), Box<dyn Error>>
where
    Engine<M>: Cells,
{
    let started = Instant::now();
    let base = if server == Server::First { 1 } else { 1 + THREADS };
    let over = AtomicBool::new(false);
    meet(engine, 0)?;
    thread::scope(|scope| -> Result<(), Box<dyn Error>> {
        let evictor = scope.spawn(|| evict_until(engine, &over, u64::MAX - base));
        let adders: Vec<_> =
            (base..base + THREADS).map(|seed| scope.spawn(move || add(engine, seed, ADDS / share))).collect();
        let letters = pass_letters(engine, server, ROUNDS / share);
        let added: Vec<_> = adders.into_iter().map(|adder| adder.join().expect("an adder that ends")).collect();
        over.store(true, Ordering::Relaxed);
        evictor.join().expect("an evictor that ends")?;
        added.into_iter().collect::<Result<Vec<()>, _>>()?;
        letters
    })?;
    meet(engine, 1)?;
    let (sum, due) = (total(engine)?, ADDS / share * THREADS * SERVERS);
    if sum != due {
        return Err(format!("the counters say {sum}, and {due} were added").into());
    }
    engine.finish()?;
    let counts = engine.counts();
    writeln!(
        io::stdout(),
        "ok: {sum} adds, {} letters, {} faults, {} pages sent, {} received, {:.1} s",
        ROUNDS / share,
        counts.faults,
        counts.pages_sent,
        counts.pages_received,
        started.elapsed().as_secs_f64()
    )?;
    Ok(())
}

fn share_soft(server: Server, channel: Channel, share: u64) -> Result<(), Box<dyn Error>> {
    let memory = SoftMemory::new(LAYOUT.pages, |page| at_home(LAYOUT, server, page));
    let engine = Engine::start(memory, LAYOUT, server, channel)?;
    writeln!(io::stdout(), "sharing")?;
    stress(&engine, server, share)
}

#[cfg(target_os = "linux")]
fn share_real(server: Server, channel: Channel, share: u64) -> Result<(), Box<dyn Error>> {
    let memory = straddle::real_memory::RealMemory::new(LAYOUT, server)?;
    let engine = Engine::start(memory, LAYOUT, server, channel)?;
    let (faults, watched) = (engine.clone(), engine.clone());
    thread::spawn(move || faults.serve_faults());
    // A thread stopped at a page cannot be told that the page will never
    // come, so when sharing breaks the whole process ends.
    thread::spawn(move || {
        let broken = watched.until_broken();
        let _ = writeln!(io::stderr(), "{broken}");
        std::process::exit(1);
    });
    writeln!(io::stdout(), "sharing")?;
    stress(&engine, server, share)
}

#[cfg(not(target_os = "linux"))]
fn share_real(_: Server, _: Channel, _: u64) -> Result<(), Box<dyn Error>> {
    Err("real memory needs Linux".into())
}

fn main() -> Result<(), Box<dyn Error>> {
    let arguments: Vec<String> = env::args().skip(1).collect();
    let words: Vec<&str> = arguments.iter().map(String::as_str).collect();
    let (role, address, kind, share) = match words[..] {
        [role, address, kind] => (role, address, kind, 1),
        [role, address, kind, share] => (role, address, kind, share.parse::<u64>()?.max(1)),
        _ => return Err("usage: straddle-stress first|second ADDRESS soft|real [SHARE]".into()),
    };
    let key = Key::from_file(env::var("STRADDLE_KEY_FILE").map_err(|_| "STRADDLE_KEY_FILE is not set")?.as_ref())?;
    let (server, channel) = match role {
        "first" => {
            let listener = TcpListener::bind(address)?;
            writeln!(io::stdout(), "{}", listener.local_addr()?)?;
            let refused = |from, why| drop(writeln!(io::stderr(), "refused {from}: {why}"));
            (Server::First, Channel::accept(&listener, &key, MACHINE, refused)?)
        }
        "second" => (Server::Second, Channel::connect(TcpStream::connect(address)?, &key, MACHINE)?),
        _ => return Err("the server is first or second".into()),
    };
    match kind {
        "soft" => share_soft(server, channel, share),
        "real" => share_real(server, channel, share),
        _ => Err("the memory is soft or real".into()),
    }
}
