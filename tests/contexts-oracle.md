# Compilation-context oracle

Written from the fixture source and intended Cargo behavior before the first Cargo or HIR experiment on this fixture. The execution matrix uses a Linux host. The target column refers to the requested destination triple.

| Source and caller | Required destination |
|---|---|
| src/lib.rs route, ordinary library | src/lib.rs ordinary |
| src/lib.rs route, test library | src/lib.rs unit |
| tests/integration.rs check_integration | src/lib.rs ordinary in the ordinary library via selected, plus ordinary build_route, via_macro and target_route |
| src/main.rs main, ordinary binary and test harness | src/lib.rs route in the ordinary library |
| src/lib.rs build_route, both library variants | src/lib.rs cfg_yes |
| src/lib.rs target_route, both library variants | probe/src/lib.rs dispatch in target_side unit |
| probe/src/lib.rs dispatch, host feature unit | host_feature and linux |
| probe/src/lib.rs dispatch, destination feature unit | target_feature and linux/windows/android matching the destination |
| build.rs main | host_linux and probe/src/lib.rs dispatch in host_side unit |
| macro/src/lib.rs choose | probe/src/lib.rs dispatch in host_side unit |
| src/lib.rs via_macro, both library variants | macro/src/lib.rs choose as macro and src/lib.rs from_macro as expanded call in its own library context |

No opposite-feature or opposite-platform helper may be active in either instance of probe/src/lib.rs. The ordinary library excludes unit and check_unit, the test library excludes ordinary, and both exclude cfg_no. Match actual destination definitions and contexts. Cargo's native test run must pass both harness assertions. Cross-target check must compile all selected targets without linking or execution of target binaries. Host build scripts and proc macros are expected to run.
