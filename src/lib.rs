//! Page coherence between two servers that run one machine.
//!
//! `home` and `remote` are the protocol: pure functions from a page's state
//! and an event to its next state and the actions to take. `engine` runs them
//! against a `Memory` and an encrypted TCP connection.

pub mod aside;
mod asking;
mod cache;
pub mod clock;
pub mod counts;
pub mod ending;
pub mod engine;
pub mod guest;
mod hold;
pub mod home;
mod listen;
pub mod protocol;
#[cfg(target_os = "linux")]
pub mod real_memory;
pub mod remote;
pub mod secure;
mod slot;
pub mod soft_memory;
mod traffic;
#[cfg(target_os = "linux")]
mod userfault;
pub mod wire;
