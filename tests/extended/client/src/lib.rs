pub mod calls;
#[path = "one.rs"]
mod one;
#[path = "two.rs"]
mod two;
#[path = "shared.rs"]
mod shared;
use one as backend;
#[cfg_attr(feature = "extra", path = "optional.rs")]
#[cfg_attr(not(feature = "extra"), path = "ordinary.rs")]
pub mod selected;
#[cfg(target_os = "linux")]
pub mod linux_only {
    #[cfg(feature = "extra")]
    pub fn nested() -> u32 { engine_alias::operations::other() }
}
include!(concat!(env!("OUT_DIR"), "/generated.rs"));
pub fn shared_lib() -> u32 { shared::run() }
#[cfg(test)]
mod tests {
    #[test]
    fn inline_test() { assert_eq!(crate::two::dispatch(), 22); }
}
