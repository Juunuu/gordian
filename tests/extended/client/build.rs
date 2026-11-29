fn main() {
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    std::fs::write(out.join("generated.rs"), "pub fn generated() -> u32 { engine_alias::operations::other() }\n").unwrap();
    println!("cargo:rerun-if-changed=build.rs");
}
