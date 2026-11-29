use map_engine::{api::Transport, implementation::Socket, state::Packet, transmit};
pub fn direct() -> u32 { transmit(Packet(1)) }
pub fn local() -> u32 { crate::state::send(2) }
pub fn callback() -> fn(Packet) -> u32 { transmit }
pub fn indirect(f: fn(Packet) -> u32) -> u32 { f(Packet(3)) }
pub fn concrete() -> u32 { let s = Socket; s.flush(); s.send(4) }
pub fn generic<T: Transport>(t: &T) -> u32 { t.send(5) }
pub fn dynamic(t: &dyn Transport) -> u32 { t.send(6) }
pub fn expanded() -> u32 { map_engine::emit!(7) }
pub async fn asynchronous() -> u32 { direct() }
pub fn unicode() -> u32 { let café = 8; transmit(Packet(café)) }
