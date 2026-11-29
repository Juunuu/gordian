use engine_alias::{alias, operations::Number, traits::{DefaultOp, Defaulted, Overridden}};
macro_rules! outer { ($e:expr) => { inner!($e) }; }
macro_rules! inner { ($e:expr) => { $e + engine_alias::operations::other() }; }
pub fn aliased() -> u32 { alias() }
pub fn macro_nested() -> u32 { outer!(alias()) }
pub fn macro_proc() -> u32 { hir_macros::generated_call!() }
pub fn operator() -> Number { Number(1) + Number(2) }
pub fn defaulted() -> u32 { Defaulted.value() }
pub fn overridden() -> u32 { Overridden.value() }
pub fn generic<T: DefaultOp>(t: &T) -> u32 { t.value() }
pub fn closure() -> u32 { let f = || alias(); f() }
pub fn indirect(f: fn() -> u32) -> u32 { f() }
pub fn reference_only() -> fn() -> u32 { alias }
