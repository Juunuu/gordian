#[macro_export]
macro_rules! emit { ($v:expr) => { $crate::state::send($crate::state::Packet($v)) }; }
