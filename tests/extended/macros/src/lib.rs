use proc_macro::TokenStream;
#[proc_macro]
pub fn generated_call(_input: TokenStream) -> TokenStream {
    "engine_alias::operations::work()".parse().unwrap()
}
