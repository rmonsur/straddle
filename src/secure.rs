//! The connection between a machine's two servers: each proves that it has the
//! machine's key, and everything after that is encrypted (Noise, NNpsk0).

use std::fmt;
use std::io::{self, BufReader, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::Path;
use std::sync::Arc;
use std::time::{Duration, Instant};

use snow::{Builder, HandshakeState, StatelessTransportState};

/// The key opens the first message, and keys made for this connection alone
/// protect the rest: a key that leaks later does not open what was recorded.
const PATTERN: &str = "Noise_NNpsk0_25519_AESGCM_SHA256";
const PURPOSE: &[u8] = b"straddle 1 ";
const KEY_SIZE: usize = 32;
const PSK_PLACE: u8 = 0;
/// Noise allows no longer message.
const MOST_SEALED: usize = 65535;
const TAG: usize = 16;
const MOST_OPEN: usize = MOST_SEALED - TAG;
const LENGTH: usize = size_of::<u16>();
const HANDSHAKE_WITHIN: Duration = Duration::from_secs(2);
const CONFIRMED: &[u8] = b"confirmed";

fn bad(why: impl fmt::Display) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, why.to_string())
}

/// What a machine's two servers know and nobody else does.
#[derive(Clone, PartialEq, Eq)]
pub struct Key([u8; KEY_SIZE]);

impl fmt::Debug for Key {
    fn fmt(&self, to: &mut fmt::Formatter<'_>) -> fmt::Result {
        to.write_str("Key(..)")
    }
}

impl TryFrom<&[u8]> for Key {
    type Error = io::Error;

    fn try_from(bytes: &[u8]) -> io::Result<Self> {
        bytes.try_into().map(Self).map_err(|_| bad(format!("a key has {KEY_SIZE} bytes, not {}", bytes.len())))
    }
}

impl Key {
    /// Reads the key's bytes from a file that only its owner may read.
    #[cfg(unix)]
    pub fn from_file(path: &Path) -> io::Result<Self> {
        use std::os::unix::fs::PermissionsExt;
        const OTHERS: u32 = 0o077;
        if path.metadata()?.permissions().mode() & OTHERS != 0 {
            return Err(bad(format!("others may read the key in {}", path.display())));
        }
        Self::try_from(std::fs::read(path)?.as_slice())
    }
}

/// Reads that all together end in time, however slowly the bytes come.
struct Until<'a>(&'a TcpStream, Instant);

impl Read for Until<'_> {
    fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
        let left = self.1.saturating_duration_since(Instant::now());
        if left.is_zero() {
            return Err(io::ErrorKind::TimedOut.into());
        }
        self.0.set_read_timeout(Some(left))?;
        self.0.read(into)
    }
}

fn write_sealed(mut to: impl Write, sealed: &[u8]) -> io::Result<()> {
    let length = u16::try_from(sealed.len()).map_err(bad)?;
    to.write_all(&length.to_le_bytes())?;
    to.write_all(sealed)
}

fn read_sealed(from: &mut impl Read, sealed: &mut Vec<u8>) -> io::Result<()> {
    let mut length = [0; LENGTH];
    from.read_exact(&mut length)?;
    sealed.resize(usize::from(u16::from_le_bytes(length)), 0);
    from.read_exact(sealed)
}

fn say(handshake: &mut HandshakeState, to: &TcpStream) -> io::Result<()> {
    let mut sealed = vec![0; MOST_SEALED];
    let length = handshake.write_message(&[], &mut sealed).map_err(bad)?;
    write_sealed(to, &sealed[..length])
}

fn hear(handshake: &mut HandshakeState, from: &mut impl Read) -> io::Result<()> {
    let mut sealed = Vec::new();
    read_sealed(from, &mut sealed)?;
    let mut open = vec![0; MOST_SEALED];
    handshake.read_message(&sealed, &mut open).map(drop).map_err(|_| bad("the other server has not this machine's key"))
}

fn handshake(key: &Key, machine: &str, connects: bool) -> io::Result<HandshakeState> {
    let purpose = [PURPOSE, machine.as_bytes()].concat();
    let builder = Builder::new(PATTERN.parse().map_err(bad)?)
        .prologue(&purpose)
        .and_then(|builder| builder.psk(PSK_PLACE, &key.0))
        .map_err(bad)?;
    if connects { builder.build_initiator() } else { builder.build_responder() }.map_err(bad)
}

/// A connection to a server that has proved it knows the machine's key.
pub struct Channel {
    pub reader: Reader,
    pub writer: Writer,
}

impl Channel {
    fn new(stream: TcpStream, handshake: HandshakeState) -> io::Result<Self> {
        let state = Arc::new(handshake.into_stateless_transport_mode().map_err(bad)?);
        stream.set_nodelay(true)?;
        let reader = Reader {
            from: BufReader::new(stream.try_clone()?),
            state: state.clone(),
            count: 0,
            sealed: Vec::with_capacity(MOST_SEALED),
            open: vec![0; MOST_SEALED],
            unread: 0..0,
        };
        let writer = Writer {
            to: stream,
            state,
            count: 0,
            open: Vec::with_capacity(MOST_OPEN),
            sealed: vec![0; LENGTH + MOST_SEALED],
        };
        Ok(Self { reader, writer })
    }

    /// Fails unless the server at the other end has the key of `machine`.
    pub fn connect(stream: TcpStream, key: &Key, machine: &str) -> io::Result<Self> {
        let mut handshake = handshake(key, machine, true)?;
        say(&mut handshake, &stream)?;
        hear(&mut handshake, &mut Until(&stream, Instant::now() + HANDSHAKE_WITHIN))?;
        stream.set_read_timeout(None)?;
        let mut channel = Self::new(stream, handshake)?;
        channel.writer.write_all(CONFIRMED)?;
        channel.writer.flush()?;
        Ok(channel)
    }

    /// Waits for the server that has the key of `machine`. Others are told to
    /// `refused`, and waiting goes on.
    pub fn accept(
        listener: &TcpListener,
        key: &Key,
        machine: &str,
        mut refused: impl FnMut(SocketAddr, io::Error),
    ) -> io::Result<Self> {
        loop {
            let (stream, from) = listener.accept()?;
            match Self::answer(stream, key, machine) {
                Ok(channel) => return Ok(channel),
                Err(why) => refused(from, why),
            }
        }
    }

    fn answer(stream: TcpStream, key: &Key, machine: &str) -> io::Result<Self> {
        let mut handshake = handshake(key, machine, false)?;
        let until = Instant::now() + HANDSHAKE_WITHIN;
        hear(&mut handshake, &mut Until(&stream, until))?;
        say(&mut handshake, &stream)?;
        let clone = stream.try_clone()?;
        let mut channel = Self::new(stream, handshake)?;
        // The first message may be an old one sent again; only a server that
        // has the key can answer what was said since.
        channel.reader.open_next(&mut Until(&clone, until))?;
        if channel.reader.take_unread() != CONFIRMED {
            return Err(bad("the other server confirms nothing"));
        }
        clone.set_read_timeout(None)?;
        Ok(channel)
    }
}

pub struct Reader {
    from: BufReader<TcpStream>,
    state: Arc<StatelessTransportState>,
    count: u64,
    sealed: Vec<u8>,
    open: Vec<u8>,
    unread: std::ops::Range<usize>,
}

impl Reader {
    fn open_next(&mut self, from: &mut impl Read) -> io::Result<()> {
        read_sealed(from, &mut self.sealed)?;
        self.open_sealed()
    }

    /// Messages are numbered: one that is changed, left out, sent twice or
    /// out of order does not open.
    fn open_sealed(&mut self) -> io::Result<()> {
        let length = self
            .state
            .read_message(self.count, &self.sealed, &mut self.open)
            .map_err(|_| bad("what came is not what the other server sent"))?;
        self.count += 1;
        self.unread = 0..length;
        Ok(())
    }

    fn take_unread(&mut self) -> &[u8] {
        &self.open[std::mem::take(&mut self.unread)]
    }
}

impl Read for Reader {
    fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
        while self.unread.is_empty() && !into.is_empty() {
            read_sealed(&mut self.from, &mut self.sealed)?;
            self.open_sealed()?;
        }
        let length = into.len().min(self.unread.len());
        into[..length].copy_from_slice(&self.open[self.unread.start..][..length]);
        self.unread.start += length;
        Ok(length)
    }
}

/// Sends what is written once it is flushed, or once it fills a message.
pub struct Writer {
    to: TcpStream,
    state: Arc<StatelessTransportState>,
    count: u64,
    open: Vec<u8>,
    sealed: Vec<u8>,
}

impl Write for Writer {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        if self.open.len() == MOST_OPEN {
            self.flush()?;
        }
        let length = bytes.len().min(MOST_OPEN - self.open.len());
        self.open.extend_from_slice(&bytes[..length]);
        Ok(length)
    }

    fn flush(&mut self) -> io::Result<()> {
        if self.open.is_empty() {
            return Ok(());
        }
        let (length, sealed) = self.sealed.split_at_mut(LENGTH);
        let size = self.state.write_message(self.count, &self.open, sealed).map_err(bad)?;
        length.copy_from_slice(&u16::try_from(size).map_err(bad)?.to_le_bytes());
        self.count += 1;
        self.open.clear();
        self.to.write_all(&self.sealed[..LENGTH + size])
    }
}
