#[test]
fn check_integration() {
    assert_eq!(context_lab::selected(), 1);
    assert_eq!(context_lab::build_route(), 3);
    assert_eq!(context_lab::via_macro(), 4);
    assert_eq!(context_lab::target_route(), if cfg!(target_os = "linux") { 21 } else if cfg!(target_os = "windows") { 22 } else { 23 });
}
