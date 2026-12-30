//! C.4. Diagnostic retries only. No reference move or reference score enters selection.
use super::*;

pub(super) enum Scope {
    Site(u64),
    Branch { parent: usize, from: u64 },
    Global,
}

pub(super) struct Verify {
    scope: Scope,
    king: bool,
    horizon: bool,
    floor: i32,
    busy: Option<usize>,
    pub(super) kings: u64,
    pub(super) retries: u64,
    pub(super) raised: u64,
    pub(super) cost: u64,
}

impl Searcher {
    pub fn verify_replies(&mut self, mode: &str, floor: i32, scope: &str) -> Result<(), String> {
        let t = self.trace.as_mut().ok_or("missing trace")?;
        let (king, horizon) = match mode {
            "king" => (true, false),
            "quiet" => (false, true),
            "both" => (true, true),
            _ => return Err("expected king, quiet or both".into()),
        };
        if !(3..=8).contains(&floor) || t.verify.is_some() {
            return Err("invalid retry depth or duplicate".into());
        }
        let scope = if scope == "global" {
            Scope::Global
        } else if let Some((p, n)) = scope.split_once(':') {
            let parent = p.parse().map_err(|_| "invalid parent")?;
            if parent == 0 || parent >= t.hashes.len() {
                return Err("parent outside path".into());
            }
            Scope::Branch {
                parent,
                from: n.parse().map_err(|_| "invalid start")?,
            }
        } else {
            Scope::Site(scope.parse().map_err(|_| "invalid site")?)
        };
        t.verify = Some(Verify {
            scope,
            king,
            horizon,
            floor,
            busy: None,
            kings: 0,
            retries: 0,
            raised: 0,
            cost: 0,
        });
        Ok(())
    }

    pub(super) fn verifying(&self, ply: usize) -> bool {
        self.trace
            .as_ref()
            .and_then(|t| t.verify.as_ref())
            .and_then(|v| v.busy)
            == Some(ply)
    }

    pub(super) fn retry_king(
        &mut self,
        pos: &Position,
        b: &Board,
        mv: Move,
        ply: usize,
        start: u64,
        alpha: i32,
    ) -> bool {
        let Some(t) = self.trace.as_mut() else {
            return false;
        };
        let Some(v) = &mut t.verify else { return false };
        if !v.king
            || v.busy.is_some()
            || self.aborted
            || alpha.abs() > 250
            || self.excluded[ply].is_some()
            || b.piece_on(mv.from) != Some(Piece::King)
            || !material(b, 3)
        {
            return false;
        }
        match v.scope {
            Scope::Site(n) if n != start => return false,
            Scope::Branch { parent, from }
                if start < from || ply + 1 > parent || !pos.follows(&t.hashes, ply + 1) =>
            {
                return false
            }
            _ => (),
        }
        v.kings += 1;
        if !matches!(v.scope, Scope::Global) {
            println!("king_retry {} {} {}", self.root_depth, ply, start);
        }
        true
    }

    pub(super) fn retry_quiet(
        &mut self,
        pos: &mut Position,
        ply: usize,
        window: (i32, i32),
        start: u64,
        score: i32,
    ) -> i32 {
        let (alpha, beta) = window;
        let Some(t) = self.trace.as_mut() else {
            return score;
        };
        let Some(v) = &mut t.verify else { return score };
        if !v.horizon
            || v.busy.is_some()
            || self.aborted
            || ply == 0
            || ply + 1 >= MAX_PLY
            || self.excluded[ply].is_some()
            || !pos.board.checkers().is_empty()
            || !material(&pos.board, 3)
            || pos.is_draw(usize::MAX)
        {
            return score;
        }
        match v.scope {
            Scope::Site(n) if n != start => return score,
            Scope::Branch { parent, from }
                if start < from || ply != parent + 1 || !pos.after_path(&t.hashes[..=parent]) =>
            {
                return score
            }
            _ => (),
        }
        let floor = v.floor;
        v.busy = Some(ply);
        let before = self.nodes;
        if !matches!(v.scope, Scope::Global) {
            println!(
                "quiet_retry {} {ply} {start} {before} {score} {alpha} {beta}",
                self.root_depth
            );
        }
        let result = self.negamax(pos, floor, ply, alpha, beta, false);
        let v = self.trace.as_mut().unwrap().verify.as_mut().unwrap();
        v.busy = None;
        v.retries += 1;
        v.cost += self.nodes - before;
        v.raised += (!self.aborted && result > alpha) as u64;
        if !matches!(v.scope, Scope::Global) {
            println!(
                "quiet_result {start} {} {result} {}",
                self.nodes, self.aborted
            );
        }
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn material_requires_a_lead_and_enemy_queen() {
        assert!(!material(&Board::default(), 3));
        for (fen, expected) in [
            ("4k3/4q3/8/8/8/8/4Q3/R3K3 w - - 0 1", true),
            ("4k3/8/8/8/8/8/3Q4/R3K3 w - - 0 1", false),
        ] {
            assert_eq!(material(&Position::from_fen(fen).unwrap().board, 3), expected);
        }
    }
}
