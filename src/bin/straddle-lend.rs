//! Lends this server's memory to a machine that runs on another one.
//!
//! `straddle-lend ADDRESS MACHINE MACHINE_MIB LENT_MIB` waits for the VMM of the
//! machine with the id MACHINE. STRADDLE_KEY_FILE names the file with the key
//! that both have.

#[cfg(target_os = "linux")]
fn main() -> Result<(), Box<dyn std::error::Error>> {
    use std::io::{self, Write};
    use std::net::TcpListener;
    use std::thread;
    use std::time::Duration;

    use straddle::engine::{Engine, Server};
    use straddle::real_memory::RealMemory;
    use straddle::secure::{Channel, Key};
    use straddle::wire::Layout;

    const TELL_EVERY: Duration = Duration::from_secs(5);

    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let [address, id, machine, lent] = &arguments[..] else {
        return Err("usage: straddle-lend ADDRESS MACHINE MACHINE_MIB LENT_MIB".into());
    };
    let key = Key::from_file(std::env::var("STRADDLE_KEY_FILE").map_err(|_| "STRADDLE_KEY_FILE is not set")?.as_ref())?;
    let layout = Layout::of_mib(machine.parse()?, lent.parse()?)?;
    let memory = RealMemory::new(layout, Server::Second)?;
    let listener = TcpListener::bind(address)?;
    writeln!(io::stdout(), "lending {lent} MiB at {}", listener.local_addr()?)?;
    let refused = |from, why| drop(writeln!(io::stdout(), "refused {from}: {why}"));
    let channel = Channel::accept(&listener, &key, id, refused)?;
    writeln!(io::stdout(), "lending to {id}")?;
    let engine = Engine::start(memory, layout, Server::Second, channel)?;
    let told = engine.clone();
    thread::spawn(move || loop {
        thread::sleep(TELL_EVERY);
        let counts = told.counts();
        let _ = writeln!(io::stdout(), "pages sent {}, received {}", counts.pages_sent, counts.pages_received);
    });
    let broken = engine.until_broken();
    let counts = engine.counts();
    let why = if engine.left() { "the machine ended".to_owned() } else { broken.to_string() };
    writeln!(io::stdout(), "ended after {} pages sent, {} received: {why}", counts.pages_sent, counts.pages_received)?;
    if engine.left() {
        Ok(())
    } else {
        Err(broken.into())
    }
}

#[cfg(not(target_os = "linux"))]
fn main() -> Result<(), Box<dyn std::error::Error>> {
    Err("lending memory needs Linux".into())
}
