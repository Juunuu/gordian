pub use crate::socket::Socket as TransportSocket;
impl crate::contract::Transport for crate::socket::Socket { type Data = u32; }
