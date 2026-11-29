pub struct Packet(pub u32);
pub fn send(p: Packet) -> u32 { p.0 }
