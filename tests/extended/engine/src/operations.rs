pub fn work() -> u32 { 11 }
pub fn other() -> u32 { 12 }
pub struct Number(pub u32);
impl std::ops::Add for Number {
    type Output = Self;
    fn add(self, rhs: Self) -> Self { Self(self.0 + rhs.0) }
}
