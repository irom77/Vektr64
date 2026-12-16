//! Transposition table: what the search already learned about a position.

use std::sync::atomic::{AtomicU64, Ordering};

use cozy_chess::{Move, Piece, Square};

use crate::{MATE, MAX_PLY};

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Bound {
    Exact,
    /// The true score is at least this (the search failed high).
    Lower,
    /// The true score is at most this (the search failed low).
    Upper,
}

#[derive(Clone, Copy)]
pub struct Entry {
    pub mv: Option<Move>,
    pub score: i32,
    pub depth: u8,
    pub bound: Bound,
}

/// One entry as two words. `data` packs score (bits 0-15), move (16-31), depth (32-39) and
/// bound (40-47; 0 = empty, otherwise `Bound` + 1). `check` is `key ^ data`, so a torn write
/// from two threads never matches the key it was probed with.
struct Slot {
    check: AtomicU64,
    data: AtomicU64,
}

const MATE_BOUND: i32 = MATE - MAX_PLY as i32;

pub struct TT {
    slots: Vec<Slot>,
    mask: usize,
}

fn pack_move(mv: Option<Move>) -> u16 {
    match mv {
        None => 0,
        Some(m) => {
            let promo = match m.promotion {
                None => 0,
                Some(p) => p as u16 + 1,
            };
            // A real move never has from == to, so 0 is free to mean "none".
            (m.from as u16) | (m.to as u16) << 6 | promo << 12
        }
    }
}

fn unpack_move(bits: u16) -> Option<Move> {
    if bits == 0 {
        return None;
    }
    let promo = (bits >> 12) as usize;
    Some(Move {
        from: Square::index((bits & 63) as usize),
        to: Square::index((bits >> 6 & 63) as usize),
        promotion: if promo == 0 { None } else { Some(Piece::index(promo - 1)) },
    })
}

impl TT {
    /// A table using at most `mb` MiB, and never fewer than 1024 entries.
    pub fn new(mb: usize) -> TT {
        let budget = mb * 1024 * 1024 / std::mem::size_of::<Slot>();
        let mut count = 1024;
        while count * 2 <= budget {
            count *= 2;
        }
        let slots = (0..count).map(|_| Slot { check: AtomicU64::new(0), data: AtomicU64::new(0) }).collect();
        let tt = TT { slots, mask: count - 1 };
        // The allocation above comes back as untouched zero pages, which the OS would then map
        // one by one during the first searches (about 10,000 page faults per 16 MiB inside the
        // search clock). Writing every slot now moves that cost here, before any clock runs.
        tt.clear();
        tt
    }

    pub fn clear(&self) {
        for slot in &self.slots {
            slot.check.store(0, Ordering::Relaxed);
            slot.data.store(0, Ordering::Relaxed);
        }
    }

    pub fn size_bytes(&self) -> usize {
        self.slots.len() * std::mem::size_of::<Slot>()
    }

    /// Starts loading the slot for `hash` into the cache, so a `probe` that follows soon after
    /// does not wait on main memory. Changes nothing the table holds.
    #[inline]
    pub fn prefetch(&self, hash: u64) {
        #[cfg(target_arch = "x86_64")]
        {
            let slot = &self.slots[hash as usize & self.mask] as *const Slot as *const i8;
            // SAFETY: a prefetch is only a hint; `slot` points into `slots`.
            unsafe { std::arch::x86_64::_mm_prefetch(slot, std::arch::x86_64::_MM_HINT_T0) };
        }
        #[cfg(not(target_arch = "x86_64"))]
        let _ = hash;
    }

    /// Looks up `hash`. Mate scores come back relative to `ply`.
    pub fn probe(&self, hash: u64, ply: usize) -> Option<Entry> {
        let slot = &self.slots[hash as usize & self.mask];
        let data = slot.data.load(Ordering::Relaxed);
        let check = slot.check.load(Ordering::Relaxed);
        let bound = (data >> 40) as u8;
        if bound == 0 || check ^ data != hash {
            return None;
        }
        let mut score = data as u16 as i16 as i32;
        if score >= MATE_BOUND {
            score -= ply as i32;
        } else if score <= -MATE_BOUND {
            score += ply as i32;
        }
        let bound = match bound {
            1 => Bound::Exact,
            2 => Bound::Lower,
            _ => Bound::Upper,
        };
        Some(Entry { mv: unpack_move((data >> 16) as u16), score, depth: (data >> 32) as u8, bound })
    }

    /// Stores an entry whose score is relative to `ply`. Always replaces.
    pub fn store(&self, hash: u64, ply: usize, e: Entry) {
        // Mate scores are kept as distance from this node, not from the root.
        let mut score = e.score;
        if score >= MATE_BOUND {
            score += ply as i32;
        } else if score <= -MATE_BOUND {
            score -= ply as i32;
        }
        let bound: u64 = match e.bound {
            Bound::Exact => 1,
            Bound::Lower => 2,
            Bound::Upper => 3,
        };
        let data = (score as i16 as u16 as u64)
            | (pack_move(e.mv) as u64) << 16
            | (e.depth as u64) << 32
            | bound << 40;
        let slot = &self.slots[hash as usize & self.mask];
        // A search that failed low has no best move; keep the one this position had before.
        let data = if e.mv.is_none() {
            let old = slot.data.load(Ordering::Relaxed);
            if slot.check.load(Ordering::Relaxed) ^ old == hash && (old >> 40) as u8 != 0 {
                data | (old & 0xFFFF_0000)
            } else {
                data
            }
        } else {
            data
        };
        slot.data.store(data, Ordering::Relaxed);
        slot.check.store(hash ^ data, Ordering::Relaxed);
    }
}
