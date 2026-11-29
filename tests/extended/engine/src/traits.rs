pub trait DefaultOp {
    fn value(&self) -> u32 { crate::operations::work() }
}
pub struct Defaulted;
impl DefaultOp for Defaulted {}
pub struct Overridden;
impl DefaultOp for Overridden {
    fn value(&self) -> u32 { crate::operations::other() }
}
