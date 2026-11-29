#[path = "../one.rs"]
mod backend;
#[path = "../shared.rs"]
mod shared;
fn main() { assert_eq!(shared::run(), 21); }
