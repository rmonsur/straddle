//! Fills memory with a different value in every word, then reads it all back.
//!
//! `straddle-fill MIB [PASSES]` runs inside the guest and fails on the first wrong word.

use std::io::{self, Write};
use std::time::Instant;

const WORDS_IN_MIB: usize = (1 << 20) / size_of::<u64>();
/// Odd, so that no two words of the memory get the same value.
const SPREAD: u64 = 0x9e37_79b9_7f4a_7c15;
const PASSES: u64 = 2;

fn value(at: usize, pass: u64) -> u64 {
    (at as u64 + 1).wrapping_mul(SPREAD) ^ pass
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mib: usize = std::env::args().nth(1).ok_or("usage: straddle-fill MIB [PASSES]")?.parse()?;
    let passes = std::env::args().nth(2).map_or(Ok(PASSES), |passes| passes.parse())?;
    let mut words = vec![0_u64; mib * WORDS_IN_MIB];
    for pass in 0..passes {
        let started = Instant::now();
        for (at, word) in words.iter_mut().enumerate() {
            *word = value(at, pass);
        }
        let wrote = started.elapsed();
        if let Some(at) = words.iter().enumerate().position(|(at, word)| *word != value(at, pass)) {
            return Err(format!("word {at} is wrong in pass {pass}").into());
        }
        let read = started.elapsed() - wrote;
        writeln!(
            io::stdout(),
            "straddle-fill: pass {pass}: {mib} MiB written in {wrote:.1?}, read back right in {read:.1?}"
        )?;
    }
    Ok(())
}
