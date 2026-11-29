pub trait Transport { fn send(&self, value: u32) -> u32; }
