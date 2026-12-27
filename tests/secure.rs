//! What a server that lacks the machine's key can do, and what it cannot.

use std::io::{self, Read, Write};
use std::net::{Shutdown, SocketAddr, TcpListener, TcpStream};
use std::sync::mpsc::{self, Receiver};
use std::thread::{self, JoinHandle};
use std::time::Duration;

use straddle::secure::{Channel, Key};

const MACHINE: &str = "a machine";
const SECRET: &[u8] = b"what the machine has in its memory";
const LONG: usize = 200_000;
const STRANGERS: usize = 5;
const PATIENCE: Duration = Duration::from_secs(10);

fn key(byte: u8) -> Key {
    Key::try_from([byte; 32].as_slice()).expect("a key")
}

fn tcp(at: SocketAddr) -> TcpStream {
    TcpStream::connect(at).expect("a server that listens")
}

/// Waits for the machine's server, and tells why it refuses others.
fn waiting() -> (SocketAddr, Receiver<String>, JoinHandle<Channel>) {
    let listener = TcpListener::bind("127.0.0.1:0").expect("a port");
    let at = listener.local_addr().expect("its address");
    let (tell, told) = mpsc::channel();
    let accepted = thread::spawn(move || {
        let refused = |_, why: io::Error| tell.send(why.to_string()).expect("the test hears");
        Channel::accept(&listener, &key(1), MACHINE, refused).expect("the machine's server comes")
    });
    (at, told, accepted)
}

fn talk(from: &mut Channel, to: &mut Channel) {
    let long: Vec<u8> = (0..LONG).map(|at| at as u8).collect();
    for sent in [SECRET, &long, b"."] {
        from.writer.write_all(sent).expect("sent");
        from.writer.flush().expect("sent");
        let mut got = vec![0; sent.len()];
        to.reader.read_exact(&mut got).expect("received");
        assert!(got == sent, "{} bytes changed on their way", sent.len());
    }
}

/// Passes bytes on and gives all that the connecting server sent.
fn overhear(to: SocketAddr, change: impl Fn(&mut [u8]) + Send + 'static) -> (SocketAddr, Receiver<Vec<u8>>) {
    let listener = TcpListener::bind("127.0.0.1:0").expect("a port");
    let at = listener.local_addr().expect("its address");
    let (tell, told) = mpsc::channel();
    thread::spawn(move || {
        let (mut near, mut far) = (listener.accept().expect("a server").0, tcp(to));
        let (mut back, mut answers) = (near.try_clone().expect("a copy"), far.try_clone().expect("a copy"));
        thread::spawn(move || io::copy(&mut answers, &mut back));
        let mut part = vec![0; 1 << 16];
        while let Ok(length @ 1..) = near.read(&mut part) {
            tell.send(part[..length].to_vec()).expect("the test hears");
            change(&mut part[..length]);
            if far.write_all(&part[..length]).is_err() {
                break;
            }
        }
        let _ = far.shutdown(Shutdown::Write);
    });
    (at, told)
}

#[test]
fn servers_with_the_key_talk_both_ways_and_nobody_reads_along() {
    let (at, refused, accepted) = waiting();
    let (at, overheard) = overhear(at, |_| ());
    let mut first = Channel::connect(tcp(at), &key(1), MACHINE).expect("the same key");
    let mut second = accepted.join().expect("the second");
    talk(&mut first, &mut second);
    talk(&mut second, &mut first);
    drop((first, second));
    let heard: Vec<u8> = overheard.into_iter().flatten().collect();
    assert!(heard.len() > LONG, "the test overhears nothing");
    assert!(!heard.windows(SECRET.len()).any(|part| part == SECRET), "the secret can be read");
    assert_eq!(refused.try_iter().count(), 0);
}

#[test]
fn a_server_without_the_key_is_refused_and_the_right_one_still_gets_in() {
    let (at, refused, accepted) = waiting();
    let told = || refused.recv_timeout(PATIENCE).expect("it is refused");
    assert!(Channel::connect(tcp(at), &key(2), MACHINE).is_err(), "another key");
    println!("{}", told());
    assert!(Channel::connect(tcp(at), &key(1), "another machine").is_err(), "another machine");
    println!("{}", told());
    tcp(at).write_all(&[0; 500]).expect("sent");
    println!("{}", told());
    let silent = tcp(at);
    println!("{}", told());
    let mut first = Channel::connect(tcp(at), &key(1), MACHINE).expect("the same key");
    talk(&mut first, &mut accepted.join().expect("the second"));
    drop(silent);
}

#[test]
fn silent_callers_do_not_hold_the_right_one_up() {
    let (at, _refused, accepted) = waiting();
    let silent: Vec<TcpStream> = (0..STRANGERS).map(|_| tcp(at)).collect();
    let mut first = Channel::connect(tcp(at), &key(1), MACHINE).expect("the same key");
    talk(&mut first, &mut accepted.join().expect("the second"));
    drop(silent);
}

#[test]
fn a_listener_without_the_key_is_refused() {
    let (at, _refused, _accepted) = waiting();
    assert!(Channel::connect(tcp(at), &key(2), MACHINE).is_err());
}

#[test]
fn a_recorded_connection_sent_again_is_refused() {
    let (at, refused, accepted) = waiting();
    let (through, overheard) = overhear(at, |_| ());
    let first = Channel::connect(tcp(through), &key(1), MACHINE).expect("the same key");
    drop((first, accepted.join().expect("the second")));
    drop(refused);
    let recorded: Vec<u8> = overheard.into_iter().flatten().collect();

    let (at, refused, _accepted) = waiting();
    let mut again = tcp(at);
    again.write_all(&recorded).expect("sent");
    let why = refused.recv_timeout(PATIENCE).expect("it is refused");
    assert!(why.contains("not what the other server sent"), "{why}");
}

#[test]
fn a_changed_byte_is_noticed() {
    let (at, _refused, accepted) = waiting();
    // Only the long message is changed: what comes before is the handshake.
    let (at, _overheard) = overhear(at, |part| {
        if part.len() > 1000 {
            part[500] ^= 1;
        }
    });
    let mut first = Channel::connect(tcp(at), &key(1), MACHINE).expect("the same key");
    let mut second = accepted.join().expect("the second");
    first.writer.write_all(&[7; 4096]).expect("sent");
    first.writer.flush().expect("sent");
    assert!(second.reader.read_exact(&mut [0; 4096]).is_err(), "it took what nobody sent");
}

#[test]
fn a_key_is_never_shown_and_has_one_length() {
    assert_eq!(format!("{:?}", key(1)), "Key(..)");
    assert!(Key::try_from([1; 31].as_slice()).is_err());
}

#[cfg(unix)]
#[test]
fn a_key_that_others_may_read_is_not_taken() {
    use std::os::unix::fs::PermissionsExt;
    let path = std::env::temp_dir().join(format!("straddle-key-{}", std::process::id()));
    std::fs::write(&path, [1; 32]).expect("a file");
    let with = |mode| {
        std::fs::set_permissions(&path, PermissionsExt::from_mode(mode)).expect("its mode");
        Key::from_file(&path)
    };
    let (open, closed) = (with(0o644), with(0o600));
    std::fs::remove_file(&path).expect("removed");
    assert!(open.is_err());
    assert_eq!(closed.expect("a key"), key(1));
}
