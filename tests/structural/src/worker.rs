pub struct Worker<T: crate::contract::Transport> {
    pub socket: crate::socket::Socket,
    pub data: T::Data,
}
pub fn count(socket: &crate::socket::Socket) -> u32 {
    socket.count + crate::socket::LIMIT
}
#[cfg(any())]
pub fn inactive() -> u32 { crate::hidden::invisible() }
