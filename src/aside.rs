//! What the servers tell each other besides memory: interrupts, the start of
//! a processor, device accesses, and the time.

use std::io;

pub const ASIDE_SIZE: usize = 24;

const INTERRUPT: u8 = 0;
const START: u8 = 1;
const ACCESS_READ: u8 = 2;
const ACCESS_WRITE: u8 = 3;
const TIME: u8 = 4;
const RATE: u8 = 5;

const PORTS: u8 = 0;
const MEMORY: u8 = 1;
/// The most bytes one device access moves.
pub const MOST_BYTES: u8 = 8;

const DETAIL_AT: usize = 1;
const LENGTH_AT: usize = 2;
const TARGET_AT: usize = 4;
const ADDRESS_AT: usize = 8;
const VALUE_AT: usize = 16;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Space {
    Ports,
    Memory,
}

/// One processor's access to a device of the machine.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DeviceAccess {
    pub space: Space,
    pub address: u64,
    pub length: u8,
    /// What it writes; none if it reads.
    pub value: Option<u64>,
}

/// What one server asks the other, which answers with a number.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Question {
    /// Answered with what was read, or 0 once a write is done.
    Access(DeviceAccess),
    /// The machine's time stamp counter.
    Time,
    /// How many thousand times a second that counter ticks.
    Rate,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Aside {
    Interrupt {
        processor: u32,
        vector: u8,
    },
    /// Starts the other server's processor at this address, as a SIPI does.
    Start {
        at: u32,
    },
    /// Wants an `Engine::answer`.
    Ask(Question),
}

fn bad(what: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, what)
}

#[derive(Default)]
struct Fields {
    kind: u8,
    detail: u8,
    length: u8,
    target: u32,
    address: u64,
    value: u64,
}

fn part<const N: usize>(bytes: &[u8; ASIDE_SIZE], at: usize) -> [u8; N] {
    std::array::from_fn(|index| bytes[at + index])
}

impl Fields {
    fn to_bytes(&self) -> [u8; ASIDE_SIZE] {
        let mut bytes = [0; ASIDE_SIZE];
        bytes[0] = self.kind;
        bytes[DETAIL_AT] = self.detail;
        bytes[LENGTH_AT] = self.length;
        bytes[TARGET_AT..ADDRESS_AT].copy_from_slice(&self.target.to_le_bytes());
        bytes[ADDRESS_AT..VALUE_AT].copy_from_slice(&self.address.to_le_bytes());
        bytes[VALUE_AT..].copy_from_slice(&self.value.to_le_bytes());
        bytes
    }

    fn of(bytes: &[u8; ASIDE_SIZE]) -> Self {
        Self {
            kind: bytes[0],
            detail: bytes[DETAIL_AT],
            length: bytes[LENGTH_AT],
            target: u32::from_le_bytes(part(bytes, TARGET_AT)),
            address: u64::from_le_bytes(part(bytes, ADDRESS_AT)),
            value: u64::from_le_bytes(part(bytes, VALUE_AT)),
        }
    }

    fn access(&self, value: Option<u64>) -> io::Result<Aside> {
        let space = match self.detail {
            PORTS => Space::Ports,
            MEMORY => Space::Memory,
            _ => return Err(bad("no such device space")),
        };
        if self.length == 0 || self.length > MOST_BYTES {
            return Err(bad("a device access of no such length"));
        }
        let access = DeviceAccess { space, address: self.address, length: self.length, value };
        Ok(Aside::Ask(Question::Access(access)))
    }
}

impl Aside {
    pub fn to_bytes(self) -> [u8; ASIDE_SIZE] {
        let fields = match self {
            Self::Interrupt { processor, vector } => {
                Fields { kind: INTERRUPT, detail: vector, target: processor, ..Fields::default() }
            }
            Self::Start { at } => Fields { kind: START, target: at, ..Fields::default() },
            Self::Ask(Question::Access(DeviceAccess { space, address, length, value })) => Fields {
                kind: if value.is_some() { ACCESS_WRITE } else { ACCESS_READ },
                detail: if space == Space::Ports { PORTS } else { MEMORY },
                length,
                address,
                value: value.unwrap_or(0),
                ..Fields::default()
            },
            Self::Ask(Question::Time) => Fields { kind: TIME, ..Fields::default() },
            Self::Ask(Question::Rate) => Fields { kind: RATE, ..Fields::default() },
        };
        fields.to_bytes()
    }

    pub fn from_bytes(bytes: &[u8; ASIDE_SIZE]) -> io::Result<Self> {
        let fields = Fields::of(bytes);
        match fields.kind {
            INTERRUPT => Ok(Self::Interrupt { processor: fields.target, vector: fields.detail }),
            START => Ok(Self::Start { at: fields.target }),
            ACCESS_READ => fields.access(None),
            ACCESS_WRITE => fields.access(Some(fields.value)),
            TIME => Ok(Self::Ask(Question::Time)),
            RATE => Ok(Self::Ask(Question::Rate)),
            _ => Err(bad("no such aside")),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_aside_arrives_as_it_was_sent() {
        let access = DeviceAccess { space: Space::Memory, address: u64::MAX - 2, length: 4, value: None };
        let asides = [
            Aside::Interrupt { processor: 1, vector: 0xfd },
            Aside::Start { at: 0x9_9000 },
            Aside::Ask(Question::Access(access)),
            Aside::Ask(Question::Access(DeviceAccess { space: Space::Ports, value: Some(0), ..access })),
            Aside::Ask(Question::Time),
            Aside::Ask(Question::Rate),
        ];
        for aside in asides {
            assert_eq!(Aside::from_bytes(&aside.to_bytes()).expect("an aside"), aside);
        }
    }

    #[test]
    fn asides_that_make_no_sense_are_refused() {
        for (kind, detail, length) in [(99, 0, 1), (ACCESS_READ, 2, 1), (ACCESS_READ, 0, 0), (ACCESS_WRITE, 1, 9)] {
            let bytes = Fields { kind, detail, length, ..Fields::default() }.to_bytes();
            assert!(Aside::from_bytes(&bytes).is_err(), "took {kind} {detail} {length}");
        }
    }
}
