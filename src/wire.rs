//! Frames on the connection between the two servers.

use std::io::{self, Read, Write};

use crate::aside::{Aside, ASIDE_SIZE};
use crate::protocol::{Access, Message, Want};

pub const PAGE_SIZE: usize = 4096;
const VERSION: u8 = 3;
const HEADER: usize = 10;

pub type PageBytes = [u8; PAGE_SIZE];

/// What both servers must agree on before any page moves.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Layout {
    pub pages: u64,
    /// Pages below this one have the first server as their home.
    pub split: u64,
}

const PAGES_IN_MIB: u64 = (1 << 20) / PAGE_SIZE as u64;

impl Layout {
    /// A machine whose last `lent` MiB have the second server as their home.
    pub fn of_mib(machine: u64, lent: u64) -> io::Result<Self> {
        if lent == 0 || lent >= machine {
            return Err(bad("a server lends more than nothing and less than the whole machine"));
        }
        let pages = machine.checked_mul(PAGES_IN_MIB).ok_or_else(|| bad("no machine is that large"))?;
        Ok(Self { pages, split: pages - lent * PAGES_IN_MIB })
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Frame {
    Hello(Layout),
    Page {
        page: u64,
        message: Message,
        bytes: Option<Box<PageBytes>>,
    },
    /// This server asks for nothing more, and goes on answering.
    Bye,
    Aside(Aside),
    /// To the one question the other server has open.
    Answer(u64),
    /// This server has nothing to say, and is there.
    Alive,
}

const HELLO: u8 = 0;
const REQUEST: u8 = 1;
const GRANT: u8 = 2;
const RECALL: u8 = 3;
const RECALLED: u8 = 4;
const EVICTED: u8 = 5;
const BYE: u8 = 6;
const ASIDE: u8 = 7;
const ALIVE: u8 = 8;
const ANSWER: u8 = 9;
/// Set in the second byte of a frame that a page's bytes follow.
const WITH_BYTES: u8 = 0x80;

fn bad(why: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, why)
}

fn want_code(want: Want) -> u8 {
    match want {
        Want::Read => 0,
        Want::Write => 1,
    }
}

fn want_of(code: u8) -> io::Result<Want> {
    match code {
        0 => Ok(Want::Read),
        1 => Ok(Want::Write),
        _ => Err(bad("no such want")),
    }
}

fn access_code(access: Access) -> u8 {
    match access {
        Access::Invalid => 0,
        Access::Shared => 1,
        Access::Exclusive => 2,
    }
}

fn access_of(code: u8) -> io::Result<Access> {
    match code {
        0 => Ok(Access::Invalid),
        1 => Ok(Access::Shared),
        2 => Ok(Access::Exclusive),
        _ => Err(bad("no such access")),
    }
}

fn codes(message: Message) -> (u8, u8) {
    let (kind, argument) = match message {
        Message::Request(want) => (REQUEST, want_code(want)),
        Message::Grant { want, .. } => (GRANT, want_code(want)),
        Message::Recall(keep) => (RECALL, access_code(keep)),
        Message::Recalled { kept, .. } => (RECALLED, access_code(kept)),
        Message::Evicted { .. } => (EVICTED, 0),
    };
    (kind, if message.carries_page() { argument | WITH_BYTES } else { argument })
}

fn message_of(kind: u8, code: u8) -> io::Result<Message> {
    let data = code & WITH_BYTES != 0;
    let argument = code & !WITH_BYTES;
    let message = match kind {
        REQUEST => Message::Request(want_of(argument)?),
        GRANT => Message::Grant { want: want_of(argument)?, data },
        RECALL => Message::Recall(access_of(argument)?),
        RECALLED => Message::Recalled { kept: access_of(argument)?, data },
        EVICTED if argument == 0 => Message::Evicted { data },
        _ => return Err(bad("no such message")),
    };
    if message.carries_page() != data {
        return Err(bad("bytes with a message that has none"));
    }
    Ok(message)
}

pub fn write(to: &mut impl Write, frame: &Frame) -> io::Result<()> {
    let header = |kind: u8, argument: u8, number: u64| {
        let mut bytes = [0; HEADER];
        bytes[0] = kind;
        bytes[1] = argument;
        bytes[2..].copy_from_slice(&number.to_le_bytes());
        bytes
    };
    match frame {
        Frame::Hello(layout) => {
            to.write_all(&header(HELLO, VERSION, layout.pages))?;
            to.write_all(&layout.split.to_le_bytes())
        }
        Frame::Bye => to.write_all(&header(BYE, 0, 0)),
        Frame::Alive => to.write_all(&header(ALIVE, 0, 0)),
        Frame::Answer(value) => to.write_all(&header(ANSWER, 0, *value)),
        Frame::Aside(aside) => {
            to.write_all(&header(ASIDE, 0, 0))?;
            to.write_all(&aside.to_bytes())
        }
        Frame::Page { page, message, bytes } => {
            if message.carries_page() != bytes.is_some() {
                return Err(bad("a message and its bytes do not go together"));
            }
            let (kind, argument) = codes(*message);
            to.write_all(&header(kind, argument, *page))?;
            bytes.as_ref().map_or(Ok(()), |bytes| to.write_all(bytes.as_slice()))
        }
    }
}

pub fn read(from: &mut impl Read) -> io::Result<Frame> {
    let mut header = [0; HEADER];
    from.read_exact(&mut header)?;
    let [kind, argument, number @ ..] = header;
    let number = u64::from_le_bytes(number);
    match kind {
        HELLO if argument == VERSION => {
            let mut split = [0; size_of::<u64>()];
            from.read_exact(&mut split)?;
            Ok(Frame::Hello(Layout { pages: number, split: u64::from_le_bytes(split) }))
        }
        HELLO => Err(bad("the other server speaks another version")),
        BYE => Ok(Frame::Bye),
        ALIVE => Ok(Frame::Alive),
        ANSWER => Ok(Frame::Answer(number)),
        ASIDE => {
            let mut bytes = [0; ASIDE_SIZE];
            from.read_exact(&mut bytes)?;
            Ok(Frame::Aside(Aside::from_bytes(&bytes)?))
        }
        _ => {
            let message = message_of(kind, argument)?;
            let bytes = message
                .carries_page()
                .then(|| {
                    let mut bytes = Box::new([0; PAGE_SIZE]);
                    from.read_exact(bytes.as_mut_slice()).map(|()| bytes)
                })
                .transpose()?;
            Ok(Frame::Page { page: number, message, bytes })
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn there_and_back(frame: &Frame) -> Frame {
        let mut sent = Vec::new();
        write(&mut sent, frame).expect("a frame that can be written");
        let mut left = sent.as_slice();
        let got = read(&mut left).expect("a frame that can be read");
        assert!(left.is_empty(), "bytes were left over");
        got
    }

    #[test]
    fn every_kind_of_frame_arrives_as_it_was_sent() {
        let messages = [
            Message::Request(Want::Read),
            Message::Request(Want::Write),
            Message::Grant { want: Want::Read, data: true },
            Message::Grant { want: Want::Write, data: false },
            Message::Recall(Access::Invalid),
            Message::Recall(Access::Shared),
            Message::Recalled { kept: Access::Shared, data: true },
            Message::Recalled { kept: Access::Invalid, data: false },
            Message::Evicted { data: true },
            Message::Evicted { data: false },
        ];
        for message in messages {
            let bytes = message.carries_page().then(|| Box::new([7; PAGE_SIZE]));
            let frame = Frame::Page { page: u64::MAX - 1, message, bytes };
            assert_eq!(there_and_back(&frame), frame);
        }
        let hello = Frame::Hello(Layout { pages: 9, split: 4 });
        assert_eq!(there_and_back(&hello), hello);
        assert_eq!(there_and_back(&Frame::Bye), Frame::Bye);
        assert_eq!(there_and_back(&Frame::Alive), Frame::Alive);
        assert_eq!(there_and_back(&Frame::Answer(u64::MAX)), Frame::Answer(u64::MAX));
        let aside = Frame::Aside(Aside::Start { at: 5 });
        assert_eq!(there_and_back(&aside), aside);
    }

    #[test]
    fn frames_that_make_no_sense_are_refused() {
        let refused = [(99, 0), (REQUEST, 2), (REQUEST, WITH_BYTES), (RECALL, 3), (EVICTED, 1), (HELLO, 9)];
        for (kind, argument) in refused {
            let mut sent = vec![kind, argument];
            sent.resize(HEADER + PAGE_SIZE, 0);
            assert!(read(&mut sent.as_slice()).is_err(), "took {kind} {argument}");
        }
    }

    #[test]
    fn a_frame_cut_short_is_an_error() {
        let message = Message::Evicted { data: true };
        let frame = Frame::Page { page: 1, message, bytes: Some(Box::new([1; PAGE_SIZE])) };
        let mut sent = Vec::new();
        write(&mut sent, &frame).expect("a frame that can be written");
        sent.pop();
        assert!(read(&mut sent.as_slice()).is_err());
    }
}
