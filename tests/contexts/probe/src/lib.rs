#[cfg(any(all(feature = "host_side", feature = "target_side"),
          not(any(feature = "host_side", feature = "target_side"))))]
compile_error!("expected exactly one context feature");

#[cfg(feature = "host_side")]
fn host_feature() -> u8 { 10 }
#[cfg(feature = "target_side")]
fn target_feature() -> u8 { 20 }

#[cfg(feature = "host_side")]
use host_feature as selected;
#[cfg(feature = "target_side")]
use target_feature as selected;

#[cfg(target_os = "linux")]
fn linux() -> u8 { 1 }
#[cfg(target_os = "windows")]
fn windows() -> u8 { 2 }
#[cfg(target_os = "android")]
fn android() -> u8 { 3 }

#[cfg(target_os = "linux")]
use linux as platform;
#[cfg(target_os = "windows")]
use windows as platform;
#[cfg(target_os = "android")]
use android as platform;

pub fn dispatch() -> u8 { selected() + platform() }
