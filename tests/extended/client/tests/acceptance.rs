#[test]
fn values() {
    use hir_client::calls::*;
    assert_eq!(aliased(), 11);
    assert_eq!(macro_nested(), 23);
    assert_eq!(macro_proc(), 11);
    assert_eq!(operator().0, 3);
    assert_eq!(defaulted(), 11);
    assert_eq!(overridden(), 12);
    assert_eq!(closure(), 11);
    assert_eq!(hir_client::generated(), 12);
    assert_eq!(hir_client::shared_lib(), 21);
    #[cfg(feature = "extra")]
    assert_eq!(hir_client::selected::chosen(), 12);
    #[cfg(not(feature = "extra"))]
    assert_eq!(hir_client::selected::chosen(), 11);
}
