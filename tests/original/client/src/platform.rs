#[cfg(target_os = "linux")]
pub fn platform() -> u32 { crate::state::send(9) }
#[cfg(target_os = "windows")]
pub fn platform() -> u32 { map_engine::transmit(map_engine::state::Packet(9)) }
#[cfg(target_os = "android")]
pub fn platform() -> u32 { map_engine::emit!(9) }
