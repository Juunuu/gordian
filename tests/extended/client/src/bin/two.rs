#[path = "../two.rs"]
mod backend;
#[path = "../shared.rs"]
mod shared;
#[path = "../shared.rs"]
mod shared_again;
fn main() { assert_eq!(shared::run(), 22); assert_eq!(shared_again::run(), 22); }
