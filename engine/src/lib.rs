//! Vektr64 chess engine.

pub mod position;

/// Score of delivering mate at the root. A mate in `n` plies scores `MATE - n`.
pub const MATE: i32 = 30000;
/// Larger than any reachable score.
pub const INF: i32 = 32000;
/// Maximum search depth in plies.
pub const MAX_PLY: usize = 128;
pub mod params;
pub mod nnue;
pub mod search;
pub mod ordering;
pub mod see;
pub mod tt;
pub mod smp;
pub mod time;
pub mod bench;
pub mod datagen;
pub mod uci;
