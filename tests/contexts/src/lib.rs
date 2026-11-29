#[cfg(not(test))]
pub fn ordinary() -> u8 { 1 }
#[cfg(test)]
pub fn unit() -> u8 { 2 }

#[cfg(not(test))]
pub use ordinary as selected;
#[cfg(test)]
pub use unit as selected;

pub fn route() -> u8 { selected() }
pub fn from_macro() -> u8 { 4 }
pub fn via_macro() -> u8 { ctx_macro::choose!() }

#[cfg(from_build = "enabled")]
fn cfg_yes() -> u8 { 3 }
#[cfg(not(from_build = "enabled"))]
fn cfg_no() -> u8 { 0 }
#[cfg(from_build = "enabled")]
use cfg_yes as config;
#[cfg(not(from_build = "enabled"))]
use cfg_no as config;
pub fn build_route() -> u8 { config() }
pub fn target_route() -> u8 { ctx_dep::dispatch() }

#[test]
fn check_unit() { assert_eq!(route(), 2); }
