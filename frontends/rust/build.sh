#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
root=$(realpath ../..)
if (( $# > 1 )) || [[ ${1:-} != '' && $1 != --validate ]]; then
    echo 'Usage: bash build.sh [--validate]' >&2
    exit 2
fi
chmod +x rustc_capture.py build.sh
pin=b940084d7eb6a299eb4bfeb8e34901bc051e7ac4
version=1.99.0
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || { echo 'Initial release scope: Linux x86-64 / WSL2.' >&2; exit 1; }
command -v rustup >/dev/null || { echo 'Install rustup first.' >&2; exit 1; }
components=(--component rust-src --component rust-analyzer)
if [[ ${1:-} == --validate ]]; then
    components+=(--component rustfmt --component clippy)
fi
rustup toolchain install "$version" --profile minimal "${components[@]}"
rustup run "$version" rustc -vV | grep -Fx "commit-hash: $pin" >/dev/null || { echo 'Unexpected rustc revision; refusing incompatible semantic engine.' >&2; exit 1; }
(cd upstream && sha256sum -c SHA256SUMS)
mkdir -p "$root/.build"
scratch=$(mktemp -d "$root/.build/source.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
tar -xzf upstream/rust-analyzer-b940084.tar.gz -C "$scratch"
ra="$scratch/rust-$pin/src/tools/rust-analyzer"
test -f "$ra/Cargo.toml"
mkdir "$ra/crates/gordian"
cp -a extractor/{Cargo.toml,src} "$ra/crates/gordian/"
cp extractor/Cargo.lock "$ra/Cargo.lock"
for p in visibility exact-cfg context units active-cfg; do patch -d "$ra" -p1 < "extractor/$p.patch"; done
# The upstream workspace inherits its own dependency versions and release profile.
export CARGO_TARGET_DIR="$root/.build/target"
export RUSTUP_TOOLCHAIN="$version"
if [[ ${1:-} == --validate ]]; then
    # Check the owned extractor and the upstream packages touched by our patches.
    packages=(-p gordian -p base-db -p hir -p hir-def -p ide -p project-model)
    (cd "$ra" && cargo fmt "${packages[@]}" -- --check)
    (cd "$ra" && cargo clippy --locked --release "${packages[@]}" --no-deps -j "${GORDIAN_BUILD_JOBS:-5}" -- -D warnings)
fi
(cd "$ra" && cargo build --locked --release -p gordian -j "${GORDIAN_BUILD_JOBS:-5}")
install -m 755 "$CARGO_TARGET_DIR/release/gordian" "$root/.build/gordian-engine.new"
mv "$root/.build/gordian-engine.new" "$root/.build/gordian-engine"
echo 'Build complete. Run the root Gordian CLI or test.sh.'
