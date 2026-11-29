use proc_macro::TokenStream;

#[proc_macro]
pub fn choose(_: TokenStream) -> TokenStream {
    assert_eq!(ctx_host::dispatch(), 11);
    "crate::from_macro()".parse().unwrap()
}
