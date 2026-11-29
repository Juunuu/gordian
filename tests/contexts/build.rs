#[cfg(target_os = "linux")]
fn host_linux() -> u8 { 11 }

fn main() {
    assert_eq!(ctx_dep::dispatch(), host_linux());
    println!("cargo::rustc-check-cfg=cfg(from_build, values(\"enabled\"))");
    println!("cargo::rustc-cfg=from_build=\"enabled\"");
}
