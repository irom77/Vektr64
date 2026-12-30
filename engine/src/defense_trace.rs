//! Offline A2.6B. Match the entire root-relative path, independently of visit order.
use super::*;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Policy {
    Observe,
    Restore,
    Cutoffs,
    Extend(i32),
    Wide,
    Reference,
}

pub(super) struct Resource {
    hashes: Vec<u64>,
    score: i32,
}

pub(super) struct Coverage {
    policy: Policy,
    first: u32,
    paths: Vec<Resource>,
}

#[derive(Clone, Copy)]
pub(super) struct Hit {
    index: usize,
    policy: Policy,
    start: u64,
    entries: u64,
}

impl Hit {
    pub(super) fn extra(self) -> i32 {
        match self.policy {
            Policy::Extend(n) => n,
            _ => 0,
        }
    }

    pub(super) fn wide(self) -> bool {
        self.policy == Policy::Wide
    }

    pub(super) fn protect(self) -> bool {
        !matches!(self.policy, Policy::Observe | Policy::Restore)
    }
}

impl Searcher {
    /// Each argument is a side-to-move score followed by a colon and a comma-separated path.
    pub fn defenses(
        &mut self,
        root: &Position,
        first: u32,
        policy: &str,
        specs: &[String],
    ) -> Result<(), String> {
        let policy = match policy {
            "observe" => Policy::Observe,
            "restore" => Policy::Restore,
            "cutoffs" => Policy::Cutoffs,
            "d2" => Policy::Extend(2),
            "d4" => Policy::Extend(4),
            "d6" => Policy::Extend(6),
            "wide" => Policy::Wide,
            "reference" => Policy::Reference,
            _ => return Err("unknown coverage policy".into()),
        };
        if first == 0 || specs.is_empty() {
            return Err("missing iteration or resources".into());
        }
        let mut paths: Vec<Resource> = Vec::new();
        for spec in specs {
            let (value, line) = spec.split_once(':').ok_or("expected score:path")?;
            let score = value.parse::<i32>().map_err(|_| "invalid score")?;
            if !(-MATE_BOUND + 1..MATE_BOUND).contains(&score) {
                return Err("expected finite score".into());
            }
            let mut pos = root.clone();
            let mut hashes = vec![pos.board.hash()];
            for m in line.split(',') {
                pos.play_uci(m)?;
                hashes.push(pos.board.hash());
            }
            if hashes.len() > MAX_PLY || paths.iter().any(|p| p.hashes == hashes) {
                return Err("duplicate or overlong path".into());
            }
            paths.push(Resource { hashes, score });
        }
        self.trace.as_mut().ok_or("trace required")?.coverage = Some(Coverage {
            policy,
            first,
            paths,
        });
        Ok(())
    }

    fn resource(&self, pos: &Position, ply: usize) -> Option<(usize, Policy, i32)> {
        let c = self.trace.as_ref()?.coverage.as_ref()?;
        if self.root_depth < c.first {
            return None;
        }
        let (index, r) = c
            .paths
            .iter()
            .enumerate()
            .find(|(_, r)| r.hashes.len() == ply + 1 && pos.follows(&r.hashes, ply))?;
        Some((index, c.policy, r.score))
    }

    pub(super) fn defense_hit(&self, pos: &Position, ply: usize) -> Option<Hit> {
        let (index, policy, _) = self.resource(pos, ply)?;
        Some(Hit {
            index,
            policy,
            start: self.nodes,
            entries: self.boundary_counts().0,
        })
    }

    pub(super) fn defense_result(
        &self,
        hit: Hit,
        rank: usize,
        depth: i32,
        alpha: i32,
        beta: i32,
        score: i32,
    ) {
        println!(
            "defense {} {} {} {rank} {depth} {alpha} {beta} {score} {} {} {}",
            self.root_depth,
            hit.index,
            hit.start,
            self.nodes - hit.start,
            self.boundary_counts().0 - hit.entries,
            self.aborted
        );
    }

    pub(super) fn defense_bypass(
        &self,
        pos: &Position,
        ply: usize,
        kind: search_trace::Action,
    ) -> bool {
        use search_trace::Action::*;
        let Some((index, policy, _)) = self.resource(pos, ply) else {
            return false;
        };
        let skip = match policy {
            Policy::Observe => false,
            Policy::Restore => kind == Reduction,
            _ => matches!(kind, Reduction | Futility | Table | Null | Internal),
        };
        if skip {
            println!(
                "protected {} {index} {kind:?} {}",
                self.root_depth, self.nodes
            );
        }
        skip
    }

    pub(super) fn defense_reference(&self, pos: &Position, ply: usize) -> Option<i32> {
        let c = self.trace.as_ref()?.coverage.as_ref()?;
        if c.policy != Policy::Reference || self.excluded[ply].is_some() {
            return None;
        }
        let (index, _, score) = self.resource(pos, ply)?;
        println!("reference {} {index} {score}", self.root_depth);
        Some(score)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use search_trace::Action;

    fn walk(line: &str) -> Position {
        let mut pos = Position::startpos();
        for mv in line.split_whitespace() {
            pos.play_uci(mv).unwrap();
        }
        pos
    }

    #[test]
    fn references_match_each_order_even_at_a_transposition() {
        let mut s = Searcher::new(1);
        let root = Position::startpos();
        s.trace_path(&root, 4, 4, &["e2e4".into()]).unwrap();
        let paths = [
            "-24:g1f3,g8f6,b1c3,b8c6".into(),
            "17:b1c3,b8c6,g1f3,g8f6".into(),
        ];
        s.defenses(&root, 4, "reference", &paths).unwrap();
        let a = walk("g1f3 g8f6 b1c3 b8c6");
        let b = walk("b1c3 b8c6 g1f3 g8f6");
        assert_eq!(a.board.hash(), b.board.hash());
        s.root_depth = 3;
        assert_eq!(s.defense_reference(&a, 4), None);
        s.root_depth = 4;
        assert_eq!(s.defense_reference(&a, 4), Some(-24));
        assert_eq!(s.defense_reference(&b, 4), Some(17));
        assert_eq!(s.defense_reference(&walk("g1f3 b8c6 b1c3 g8f6"), 4), None);
        assert_eq!(s.defense_reference(&a, 3), None);
        s.excluded[4] = Some("e2e4".parse().unwrap());
        assert_eq!(s.defense_reference(&a, 4), None);
    }

    #[test]
    fn policy_scope_and_validation() {
        let mut s = Searcher::new(1);
        let root = Position::startpos();
        s.trace_path(&root, 4, 4, &["e2e4".into()]).unwrap();
        s.root_depth = 4;
        let path = [String::from("0:d2d4")];
        for spec in ["0:d2d5", "99999:d2d4", "0:"] {
            assert!(s.defenses(&root, 4, "restore", &[spec.into()]).is_err());
        }
        assert!(s
            .defenses(&root, 4, "restore", &[path[0].clone(), path[0].clone()])
            .is_err());
        let pos = walk("d2d4");
        s.defenses(&root, 4, "restore", &path).unwrap();
        assert!(s.defense_bypass(&pos, 1, Action::Reduction));
        assert!(!s.defense_bypass(&pos, 1, Action::Table));
        s.defenses(&root, 4, "d4", &path).unwrap();
        assert_eq!(s.defense_hit(&pos, 1).unwrap().extra(), 4);
        assert!(s.defense_bypass(&pos, 1, Action::Table));
        assert!(!s.defense_bypass(&walk("d2d4 d7d5"), 2, Action::Table));
        assert_eq!(s.defense_reference(&pos, 1), None);
    }
}
