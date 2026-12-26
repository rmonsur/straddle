//! A program with one thread on each processor, for the guest.
//!
//! It counts primes with one thread on each processor, and before and after
//! that with one thread that stays on the first, and says how much faster all
//! were than the better of those two. Then all threads add to one counter, under a lock
//! and without one. Every total must be right.

use std::io::{self, Write};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Barrier, Mutex};
use std::thread;
use std::time::{Duration, Instant};

type Problem = Box<dyn std::error::Error + Send + Sync>;

const NUMBERS: u64 = 10_000_000;
const PRIMES: u64 = 664_579;
/// Each thread takes the next so many numbers when it is done with its last.
const BITE: u64 = 50_000;
const ADDS: u64 = 20_000;
const LOCKED_ADDS: u64 = 2_000;

#[cfg(target_os = "linux")]
fn stay_on(processor: usize) -> io::Result<()> {
    // SAFETY: a zeroed set is valid, and the call reads only the set.
    let done = unsafe {
        let mut set: libc::cpu_set_t = std::mem::zeroed();
        libc::CPU_SET(processor, &mut set);
        libc::sched_setaffinity(0, size_of::<libc::cpu_set_t>(), &set)
    };
    if done == 0 {
        Ok(())
    } else {
        Err(io::Error::last_os_error())
    }
}

#[cfg(not(target_os = "linux"))]
fn stay_on(_processor: usize) -> io::Result<()> {
    Ok(())
}

fn is_prime(number: u64) -> bool {
    number >= 2 && (2..).take_while(|divisor| divisor * divisor <= number).all(|divisor| number % divisor != 0)
}

#[derive(Default)]
struct Totals {
    next: AtomicU64,
    primes: AtomicU64,
    adds: AtomicU64,
    locked: Mutex<u64>,
}

/// Counts primes until no number is left; answers how many numbers it took.
fn count_primes(totals: &Totals) -> u64 {
    let mut taken = 0;
    loop {
        let from = totals.next.fetch_add(BITE, Ordering::Relaxed);
        if from >= NUMBERS {
            return taken;
        }
        let primes = (from..NUMBERS.min(from + BITE)).filter(|number| is_prime(*number)).count();
        totals.primes.fetch_add(primes as u64, Ordering::Relaxed);
        taken += BITE;
    }
}

/// Answers how many numbers it took, and how long all threads searched.
fn work(processor: usize, totals: &Totals, together: &Barrier) -> Result<(u64, Duration), Problem> {
    stay_on(processor)?;
    together.wait();
    let started = Instant::now();
    let taken = count_primes(totals);
    together.wait();
    let searched = started.elapsed();
    for _ in 0..ADDS {
        totals.adds.fetch_add(1, Ordering::Relaxed);
    }
    for _ in 0..LOCKED_ADDS {
        *totals.locked.lock().map_err(|_| "a thread died with the lock")? += 1;
    }
    Ok((taken, searched))
}

/// Left to itself the thread would move between the servers and be slower than
/// one processor is.
fn alone() -> Result<Duration, Problem> {
    stay_on(0)?;
    let totals = Totals::default();
    let started = Instant::now();
    count_primes(&totals);
    let took = started.elapsed();
    if totals.primes.load(Ordering::Relaxed) != PRIMES {
        return Err("one thread counted wrong".into());
    }
    writeln!(io::stdout(), "straddle-work: one processor counts the primes in {took:.2?}")?;
    Ok(took)
}

fn main() -> Result<(), Problem> {
    let threads = thread::available_parallelism()?.get();
    let before = alone()?;
    let totals = Arc::new(Totals::default());
    let together = Arc::new(Barrier::new(threads));
    let started = Instant::now();
    let working: Vec<_> = (0..threads)
        .map(|processor| {
            let (totals, together) = (totals.clone(), together.clone());
            thread::spawn(move || work(processor, &totals, &together))
        })
        .collect();
    let mut longest = Duration::ZERO;
    for (processor, thread) in working.into_iter().enumerate() {
        let (taken, searched) = thread.join().map_err(|_| "a thread panicked")??;
        writeln!(io::stdout(), "straddle-work: processor {processor} searched {taken} numbers")?;
        longest = longest.max(searched);
    }
    let all_took = started.elapsed();
    let faster = before.min(alone()?).as_secs_f64() / longest.as_secs_f64();
    writeln!(
        io::stdout(),
        "straddle-work: {threads} processors count them in {longest:.2?}, {faster:.2} times as fast"
    )?;
    let primes = totals.primes.load(Ordering::Relaxed);
    let adds = totals.adds.load(Ordering::Relaxed);
    let locked = *totals.locked.lock().map_err(|_| "a thread died with the lock")?;
    writeln!(
        io::stdout(),
        "straddle-work: {threads} threads, {primes} primes, {adds} adds, {locked} locked adds, {all_took:.1?}"
    )?;
    let threads = threads as u64;
    if (primes, adds, locked) != (PRIMES, threads * ADDS, threads * LOCKED_ADDS) {
        return Err("a total is wrong".into());
    }
    Ok(())
}
