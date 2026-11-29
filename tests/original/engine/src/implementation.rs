use crate::api::Transport;
pub struct Socket;
pub struct Relay;
impl Transport for Socket { fn send(&self, value: u32) -> u32 { value } }
impl Transport for Relay { fn send(&self, value: u32) -> u32 { value + 1 } }
impl Socket { pub fn flush(&self) {} }
