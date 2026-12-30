//! Compiled exclusively for offline diagnostics. Match the entire path, not a transposition.
use super::*;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Action {
    Reduction,
    Table,
    Internal,
    Futility,
    Null,
}

#[derive(Default)]
pub(super) struct Boundary {
    detect: bool,
    checks: Option<quiet_checks::Filter>,
    audit: bool,
    pub(super) nesting: usize,
    entries: u64,
    pub(super) hits: u64,
}

pub(super) struct Trace {
    pub(super) boundary: Boundary,
    pub(super) capture: Option<capture_horizon::Trigger>,
    pub(super) extend: [bool; MAX_PLY + 1],
    dump_order: bool,
    origin: Option<Box<Origin>>,
    pub(super) verify: Option<verify_reply::Verify>,
    source: Option<(usize, usize)>, // writer ply and intervention ply
    pub(super) coverage: Option<defense_trace::Coverage>,
    replay: Option<Replay>,
    selective: bool,
    restored: u64,
    intervention: Option<(Action, Option<u64>)>,
    pub(super) hashes: Vec<u64>,
    first: u32,
    last: u32,
    qnodes: u64,
    max_ply: usize,
}

#[derive(Clone, Copy, Default)]
pub(super) struct Trial {
    pub(super) wide: bool,
    pub(super) extra: i32,
    mate: bool,
    full: bool,
    lmr: bool,
    rfp: bool,
}

// Follow the board key across transpositions and iterations. The route
// distinguishes game histories, null searches and castling notation.
struct Origin {
    root: Position,
    route: [Option<Move>; MAX_PLY],
    matched: [bool; MAX_PLY],
}

struct Replay {
    parent: u64,
    moves: Vec<(Move, Trial)>,
    active: Option<Trial>,
    before: (u64, u64, u64),
}

impl Searcher {
    /// One exact parent visit. Siblings are keyed by move because changing the
    /// first child shifts subsequent node offsets. Include all PVS retries.
    pub fn replay_moves(
        &mut self,
        mut parent: Position,
        path: &[String],
        start: u64,
        specs: &[String],
    ) -> Result<(), String> {
        let t = self.trace.as_mut().ok_or("trace required")?;
        if t.first != t.last
            || specs.is_empty()
            || path.is_empty()
            || path.len() + 1 != t.hashes.len()
        {
            return Err("expected one iteration, path and moves".into());
        }
        for mv in &path[..path.len() - 1] {
            parent.play_uci(mv)?;
        }
        if !parent.follows(&t.hashes, path.len() - 1) {
            return Err("wrong replay parent".into());
        }
        let mut moves = Vec::new();
        for spec in specs {
            let (uci, flags) = spec.split_once('=').ok_or("expected MOVE=FLAGS")?;
            parent.clone().play_uci(uci)?;
            let mv =
                cozy_chess::util::parse_uci_move(&parent.board, uci).map_err(|e| e.to_string())?;
            if moves.iter().any(|(m, _)| *m == mv) {
                return Err("duplicate move".into());
            }
            let mut trial = Trial::default();
            for flag in flags.split('+') {
                match flag {
                    "base" => (),
                    "wide" => trial.wide = true,
                    "mate" => trial.mate = true,
                    "full" => trial.full = true,
                    "lmr" => trial.lmr = true,
                    "rfp" => trial.rfp = true,
                    "d1" => trial.extra = 1,
                    "d2" => trial.extra = 2,
                    "d4" => trial.extra = 4,
                    "d6" => trial.extra = 6,
                    "d8" => trial.extra = 8,
                    "d10" => trial.extra = 10,
                    _ => return Err("invalid replay flag".into()),
                }
            }
            moves.push((mv, trial));
        }
        t.replay = Some(Replay {
            parent: start,
            moves,
            active: None,
            before: (0, 0, 0),
        });
        Ok(())
    }

    pub(super) fn begin_trial(&mut self, parent: u64, ply: usize, mv: Move) -> Option<Trial> {
        let t = self.trace.as_mut()?;
        let r = t.replay.as_mut()?;
        if parent != r.parent || ply + 2 != t.hashes.len() {
            return None;
        }
        let trial = r.moves.iter().find(|(m, _)| *m == mv)?.1;
        r.active = Some(trial);
        r.before = (self.nodes, t.boundary.entries, t.boundary.hits);
        t.boundary.detect = trial.mate;
        if trial.full {
            t.capture = Some(capture_horizon::Trigger::Full);
        }
        Some(trial)
    }

    pub(super) fn end_trial(&mut self, mv: Move, score: i32) {
        let t = self.trace.as_mut().unwrap();
        let r = t.replay.as_mut().unwrap();
        println!(
            "trial {mv} {} {} {} {} {score}",
            r.before.0,
            self.nodes - r.before.0,
            t.boundary.entries - r.before.1,
            t.boundary.hits - r.before.2
        );
        t.boundary.detect = false;
        t.capture = None;
        r.active = None;
    }
}

impl Searcher {
    /// Offline Q0/Q1. Audit is for isolated probes only.
    pub fn screen_q(&mut self, detect: bool, audit: bool) {
        self.screen_lmr(false);
        let q = &mut self.trace.as_mut().unwrap().boundary;
        q.detect = detect;
        q.audit = audit;
    }

    pub fn screen_checks(&mut self, mode: &str, audit: bool) -> Result<(), String> {
        use quiet_checks::Filter;
        let filter = match mode {
            "Q2" => Filter::All,
            "discovered" => Filter::Discovered,
            "double" => Filter::Double,
            "few" => Filter::Few,
            "safe" => Filter::Safe,
            _ => return Err("unknown check filter".into()),
        };
        self.screen_q(false, audit);
        self.trace.as_mut().unwrap().boundary.checks = Some(filter);
        Ok(())
    }

    pub(super) fn entry_checks(
        &self,
        board: &Board,
        in_check: bool,
    ) -> Option<quiet_checks::Candidates> {
        let q = &self.trace.as_ref()?.boundary;
        if in_check || q.nesting != 1 {
            return None;
        }
        Some(quiet_checks::Candidates::new(board, q.checks?))
    }

    pub(super) fn record_check(&mut self) {
        self.trace.as_mut().unwrap().boundary.hits += 1;
    }

    pub fn boundary_counts(&self) -> (u64, u64) {
        let q = &self.trace.as_ref().unwrap().boundary;
        (q.entries, q.hits)
    }

    pub fn boundary(
        &mut self,
        pos: &mut Position,
        alpha: i32,
        beta: i32,
    ) -> (i32, i32, Vec<String>) {
        self.accs[0] = Accumulator::refresh(&self.net, &pos.board);
        let raw = self.eval(0, &pos.board);
        let score = self.qsearch::<true>(pos, 0, alpha, beta);
        let mut walk = pos.clone();
        let pv = self.pv[0]
            .iter()
            .map(|&mv| {
                let uci = walk.move_to_uci(mv);
                walk.play(mv);
                uci
            })
            .collect();
        (raw, score, pv)
    }

    pub(super) fn q_level(&mut self, entering: bool) {
        if let Some(t) = &mut self.trace {
            let q = &mut t.boundary;
            if entering {
                q.nesting += 1;
                q.entries += u64::from(q.nesting == 1);
            } else {
                q.nesting -= 1;
            }
        }
    }

    // Exhaustive correctness probe. Test only legal noncaptures and stop
    // generating evasions as soon as the defender has a legal move.
    pub(super) fn quiet_mate(&mut self, board: &Board) -> Option<Move> {
        let q = &mut self.trace.as_mut()?.boundary;
        if !q.detect || q.nesting != 1 {
            return None;
        }
        let mut found = None;
        board.generate_moves(|moves| {
            for mv in moves {
                if is_capture(board, mv) {
                    continue;
                }
                let mut child = board.clone();
                child.play_unchecked(mv);
                if !child.checkers().is_empty() && !child.generate_moves(|_| true) {
                    found = Some(mv);
                    q.hits += 1;
                    return true;
                }
            }
            false
        });
        found
    }

    /// A2.5 paired offline screen. Empty hashes suppress path logging.
    pub fn screen_lmr(&mut self, selective: bool) {
        self.trace = Some(Trace {
            boundary: Boundary::default(),
            capture: None,
            extend: [false; MAX_PLY + 1],
            selective,
            dump_order: false,
            origin: None,
            verify: None,
            source: None,
            coverage: None,
            replay: None,
            restored: 0,
            intervention: None,
            hashes: Vec::new(),
            first: 1,
            last: 0,
            qnodes: 0,
            max_ply: 0,
        });
    }

    pub fn screen_counts(&self) -> (u64, u64) {
        let t = self.trace.as_ref().expect("screen not configured");
        (t.qnodes, t.restored)
    }

    pub(super) fn protect_quiet(&mut self, ply: usize, pv: bool, alpha: i32) -> bool {
        if ply > 0 && pv && self.evals[ply].is_some_and(|v| v > alpha) {
            if let Some(t) = self.trace.as_mut().filter(|t| t.selective) {
                t.restored += 1;
                return true;
            }
        }
        false
    }

    pub fn trace_path(
        &mut self,
        root: &Position,
        first: u32,
        last: u32,
        moves: &[String],
    ) -> Result<(), String> {
        if first == 0 || first > last || moves.is_empty() || moves.len() >= MAX_PLY {
            return Err("invalid iteration range or path length".into());
        }
        let mut pos = root.clone();
        let mut hashes = vec![pos.board.hash()];
        for mv in moves {
            pos.play_uci(mv)?;
            hashes.push(pos.board.hash());
        }
        self.trace = Some(Trace {
            boundary: Boundary::default(),
            capture: None,
            extend: [false; MAX_PLY + 1],
            selective: false,
            dump_order: false,
            origin: None,
            verify: None,
            source: None,
            coverage: None,
            replay: None,
            restored: 0,
            intervention: None,
            hashes,
            first,
            last,
            qnodes: 0,
            max_ply: 0,
        });
        Ok(())
    }

    /// Record writes on a path prefix while changing at most one descendant
    /// search. The complete trace path can extend beyond the intervention.
    pub fn trace_source(
        &mut self,
        writer: usize,
        change: Option<(&str, usize, u64)>,
    ) -> Result<(), String> {
        let t = self.trace.as_ref().ok_or("trace path required")?;
        if writer == 0 || writer >= t.hashes.len() || t.source.is_some() || t.intervention.is_some()
        {
            return Err("invalid source ply or duplicate action".into());
        }
        let mut target = writer;
        if let Some((kind, ply, start)) = change {
            if !matches!(kind, "lmr" | "rfp") || ply <= writer || ply >= t.hashes.len() {
                return Err("expected one descendant lmr or rfp visit".into());
            }
            self.intervene(kind, Some(start))?;
            target = ply;
        }
        self.trace.as_mut().unwrap().source = Some((writer, target));
        Ok(())
    }

    /// None for start selects all visits to the exact path in the trace range.
    pub fn intervene(&mut self, kind: &str, start: Option<u64>) -> Result<(), String> {
        let action = match kind {
            "lmr" => Action::Reduction,
            "tt" => Action::Table,
            "iir" => Action::Internal,
            "rfp" => Action::Futility,
            "null" => Action::Null,
            _ => return Err("unknown intervention".into()),
        };
        let t = self.trace.as_mut().ok_or("trace path required")?;
        if t.intervention.is_some() {
            return Err("only one intervention allowed".into());
        }
        t.intervention = Some((action, start));
        Ok(())
    }

    #[inline]
    pub(super) fn bypass(&self, pos: &Position, ply: usize, kind: Action, start: u64) -> bool {
        let Some(t) = &self.trace else { return false };
        if self.verifying(ply) || (ply > 0 && self.verifying(ply - 1)) {
            return true;
        }
        if t.coverage.is_some() && self.defense_bypass(pos, ply, kind) {
            return true;
        }
        if let Some(trial) = t.replay.as_ref().and_then(|r| r.active) {
            if ply + 1 == t.hashes.len()
                && ((trial.lmr && kind == Action::Reduction)
                    || (trial.rfp && kind == Action::Futility))
            {
                println!("bypass {kind:?} {} {start}", self.root_depth);
                return true;
            }
        }
        let Some((action, visit)) = t.intervention else {
            return false;
        };
        if action == kind
            && t.source
                .map_or(ply + 1 == t.hashes.len(), |(_, target)| ply == target)
            && visit.is_none_or(|n| n == start)
            && self.watching(pos, ply)
        {
            println!("bypass {kind:?} {} {start}", self.root_depth);
            return true;
        }
        false
    }

    /// Inspect the original picker, including the unsearched tail after a cutoff.
    pub fn observe_order(&mut self) {
        self.trace.as_mut().expect("trace path required").dump_order = true;
    }

    pub(super) fn trace_order(&self, pos: &Position, ply: usize, list: &MoveList) {
        let Some(t) = &self.trace else { return };
        if !t.dump_order || ply + 2 != t.hashes.len() {
            return;
        }
        let mut copy = list.clone();
        print!("ordering");
        for i in 0..copy.len {
            let mv = copy.pick(i);
            print!(" {}:{}", pos.move_to_uci(mv), copy.scores[i]);
        }
        println!();
    }

    #[inline]
    pub fn observe_origin(&mut self, root: &Position) {
        let t = self.trace.as_mut().expect("trace path required");
        t.origin = Some(Box::new(Origin {
            root: root.clone(),
            route: [None; MAX_PLY],
            matched: [false; MAX_PLY],
        }));
    }

    pub(super) fn trace_edge(&mut self, ply: usize, mv: Option<Move>) {
        if let Some(o) = self.trace.as_mut().and_then(|t| t.origin.as_mut()) {
            o.route[ply] = mv;
        }
    }

    pub(super) fn trace_store(&self, pos: &Position, ply: usize, entry: Entry) {
        let Some(t) = &self.trace else { return };
        let hash = pos.board.hash();
        let source = t.source.is_some_and(|(writer, _)| ply == writer);
        if !source && (t.origin.is_none() || t.hashes.last() != Some(&hash)) {
            return;
        }
        // Single worker, fresh generation. A rejected replacement leaves a
        // strictly deeper entry. A fail-low can inherit its predecessor's move.
        let saved = self.tt.probe(hash, ply).expect("missing write");
        if saved.depth != entry.depth || saved.bound != entry.bound || saved.score != entry.score {
            println!("rejected {}", self.nodes);
            return;
        }
        let uci = |m: Option<Move>| m.map_or("-".into(), |mv| pos.move_to_uci(mv));
        println!(
            "stored {} {} {:?} {} {} {}",
            self.nodes,
            saved.depth,
            saved.bound,
            saved.score,
            uci(saved.mv),
            uci(entry.mv)
        );
    }

    pub(super) fn watching(&self, pos: &Position, ply: usize) -> bool {
        self.trace.as_ref().is_some_and(|t| {
            if let Some(o) = &t.origin {
                return o.matched[ply] || (ply > 0 && o.matched[ply - 1]);
            }
            t.boundary.audit
                || (t.first..=t.last).contains(&self.root_depth) && pos.follows(&t.hashes, ply)
        })
    }

    pub(super) fn enter(
        &mut self,
        pos: &Position,
        ply: usize,
        depth: Option<i32>,
        alpha: i32,
        beta: i32,
    ) -> bool {
        if let Some(t) = &mut self.trace {
            if let Some(o) = &mut t.origin {
                o.matched[ply] = t.hashes.last() == Some(&pos.board.hash());
                if o.matched[ply] {
                    let mut walk = o.root.clone();
                    let mut route = Vec::new();
                    for mv in &o.route[..ply] {
                        if let Some(m) = mv {
                            route.push(walk.move_to_uci(*m));
                            walk.play(*m);
                        } else {
                            route.push("0000".into());
                            assert!(walk.play_null());
                        }
                    }
                    assert_eq!(walk.board, pos.board);
                    println!("origin {} {}", pos.board.hash(), route.join(" "));
                }
            }
            t.qnodes += depth.is_none() as u64;
            t.max_ply = t.max_ply.max(ply);
        }
        if !self.watching(pos, ply) {
            return false;
        }
        println!(
            "enter {} {} {} {} {} {} {} {} {} {}",
            self.root_depth,
            ply,
            if depth.is_none() { "q" } else { "n" },
            depth.unwrap_or(0),
            alpha,
            beta,
            self.nodes,
            self.eval(ply, &pos.board),
            !pos.board.checkers().is_empty(),
            self.excluded[ply].map_or("-".into(), |m| pos.move_to_uci(m))
        );
        true
    }

    pub(super) fn leave(&self, value: i32, alpha: i32, beta: i32) {
        let bound = if self.aborted {
            "aborted"
        } else if value <= alpha {
            "upper"
        } else if value >= beta {
            "lower"
        } else {
            "exact"
        };
        println!("leave {} {value} {bound}", self.nodes);
    }

    pub(super) fn reset_trace_counts(&mut self) {
        if let Some(t) = &mut self.trace {
            t.boundary.entries = 0;
            t.boundary.hits = 0;
            t.restored = 0;
            t.qnodes = 0;
            t.max_ply = 0;
        }
    }

    pub(super) fn trace_totals(&self) {
        if let Some(t) = &self.trace {
            if let Some(v) = &t.verify {
                println!(
                    "retry_counts {} {} {} {} {}",
                    self.root_depth, v.kings, v.retries, v.raised, v.cost
                );
            }
            println!(
                "counts {} {} {} {} {}",
                self.root_depth, self.nodes, t.qnodes, t.max_ply, self.aborted
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn source_changes_only_the_requested_descendant() {
        let mut s = Searcher::new(1);
        let mut pos = Position::startpos();
        let path = ["e2e4", "e7e5", "g1f3"].map(String::from);
        s.trace_path(&pos, 8, 9, &path).unwrap();
        assert!(s.trace_source(1, Some(("rfp", 1, 42))).is_err());
        assert!(s.trace_source(1, Some(("tt", 2, 42))).is_err());
        s.trace_source(1, Some(("lmr", 2, 42))).unwrap();
        assert!(s.trace_source(1, None).is_err());
        pos.play_uci("e2e4").unwrap();
        pos.play_uci("e7e5").unwrap();
        s.root_depth = 7;
        assert!(!s.bypass(&pos, 2, Action::Reduction, 42));
        s.root_depth = 8;
        assert!(s.bypass(&pos, 2, Action::Reduction, 42));
        assert!(!s.bypass(&pos, 2, Action::Futility, 42));
        assert!(!s.bypass(&pos, 2, Action::Reduction, 43));
        pos.play_uci("g1f3").unwrap();
        assert!(!s.bypass(&pos, 3, Action::Reduction, 42));
    }

    #[test]
    fn origin_tracks_a_transposed_route_in_an_earlier_iteration() {
        let mut s = Searcher::new(1);
        let mut pos = Position::startpos();
        let target = ["g1f3", "g8f6", "b1c3", "b8c6"].map(String::from);
        s.trace_path(&pos, 8, 8, &target).unwrap();
        s.root_depth = 6;
        s.observe_origin(&pos);
        for (ply, uci) in ["b1c3", "b8c6", "g1f3", "g8f6", "e2e4", "e7e5"]
            .iter()
            .enumerate()
        {
            let mv = cozy_chess::util::parse_uci_move(&pos.board, uci).unwrap();
            s.trace_edge(ply, Some(mv));
            pos.play(mv);
            s.accs[ply + 1] = Accumulator::refresh(&s.net, &pos.board);
            assert_eq!(s.enter(&pos, ply + 1, Some(2), -1, 0), ply == 3 || ply == 4);
        }
    }

    #[test]
    fn quiet_mate_precedes_stand_pat_and_preserves_position() {
        let mut pos =
            Position::from_fen("6k1/pp3p2/6p1/b1q2b2/2P1r3/P4NP1/1Q1rP3/R3KB1R w KQ - 0 22")
                .unwrap();
        let mut s = Searcher::new(1);
        let original = (pos.board.clone(), pos.history_len());
        s.screen_q(true, false);
        let (_, score, line) = s.boundary(&mut pos, -INF, -20000);
        assert_eq!(score, MATE - 1);
        assert!(line == ["h1h8"] || line == ["b2h8"]);
        assert_eq!((pos.board.clone(), pos.history_len()), original);
    }

    #[test]
    fn queen_mate_only_at_entry_and_with_no_evasion() {
        let mut s = Searcher::new(1);
        let mut pos =
            Position::from_fen("6k1/pp3p2/6N1/b1q2b2/2P1r3/P4NP1/1Q1rP3/R3KB2 w Q - 0 22").unwrap();
        s.screen_q(true, false);
        assert_eq!(s.boundary(&mut pos, -INF, INF).2, ["b2h8"]);
        s.q_level(true);
        assert_ne!(s.boundary(&mut pos, -INF, INF).1, MATE - 1);
        s.q_level(false);
        let mut escape =
            Position::from_fen("6k1/pp6/6N1/b1q2b2/2P1r3/P4NP1/1Q1rP3/R3KB2 w Q - 0 22").unwrap();
        assert_ne!(s.boundary(&mut escape, -INF, INF).1, MATE - 1);
        assert_eq!(s.boundary_counts(), (3, 1));
    }

    #[test]
    fn boundary_respects_search_ply_and_draw_precedence() {
        let mut s = Searcher::new(1);
        s.screen_q(true, false);
        for (clock, expected) in [(0, MATE - 6), (100, 0)] {
            let mut pos = Position::from_fen(&format!(
                "6k1/pp3p2/6p1/b1q2b2/2P1r3/P4NP1/1Q1rP3/R3KB1R w KQ - {clock} 22"
            ))
            .unwrap();
            s.accs[5] = Accumulator::refresh(&s.net, &pos.board);
            assert_eq!(s.negamax(&mut pos, 0, 5, -INF, INF, true), expected);
        }
        let mut repeated = Position::startpos();
        for mv in ["g1f3", "g8f6", "f3g1", "f6g8"] {
            repeated.play_uci(mv).unwrap();
        }
        assert_eq!(s.negamax(&mut repeated, 0, 4, -INF, INF, true), 0);
        assert_eq!(s.boundary_counts(), (1, 1));
    }

    #[test]
    fn selective_screen_only_protects_full_window_nonroot_moves_above_alpha() {
        let mut s = Searcher::new(1);
        s.evals[0] = Some(40);
        s.evals[1] = Some(40);
        s.screen_lmr(false);
        assert!(!s.protect_quiet(1, true, 39));
        s.screen_lmr(true);
        assert!(!s.protect_quiet(0, true, 39));
        assert!(!s.protect_quiet(1, false, 39));
        assert!(!s.protect_quiet(1, true, 40));
        assert!(!s.protect_quiet(2, true, 39));
        assert!(s.protect_quiet(1, true, 39));
        assert_eq!(s.screen_counts(), (0, 1));
        s.reset_trace_counts();
        assert_eq!(s.screen_counts(), (0, 0));
    }

    #[test]
    fn replay_limits_pruning_to_child_and_extensions_to_its_subtree() {
        let mut s = Searcher::new(1);
        let pos = Position::startpos();
        let path = ["g1f3".into()];
        s.trace_path(&pos, 4, 4, &path).unwrap();
        assert!(s
            .replay_moves(pos.clone(), &path, 100, &["g1f3=unknown".into()])
            .is_err());
        s.replay_moves(pos.clone(), &path, 100, &["g1f3=lmr+rfp+full".into()])
            .unwrap();
        let mv = "g1f3".parse().unwrap();
        assert!(s.begin_trial(99, 0, mv).is_none());
        assert!(s.begin_trial(100, 0, "b1c3".parse().unwrap()).is_none());
        assert!(s.begin_trial(100, 0, mv).is_some());
        assert!(s.bypass(&pos, 1, Action::Reduction, 101));
        assert!(s.bypass(&pos, 1, Action::Futility, 101));
        assert!(!s.bypass(&pos, 2, Action::Futility, 102));
        s.q_level(true);
        assert!(s.extend_entry(3));
        // A capture below this move may have populated a deeper ply slot.
        s.trace.as_mut().unwrap().extend[3] = true;
        s.q_level(false);
        s.end_trial(mv, 0);
        assert!(!s.bypass(&pos, 1, Action::Futility, 101));
        s.q_level(true);
        assert!(!s.extend_entry(3));
        s.q_level(false);
    }

    #[test]
    fn interventions_require_the_selected_action_visit_and_entire_path() {
        let mut s = Searcher::new(1);
        let mut pos = Position::startpos();
        assert!(s.intervene("tt", None).is_err());
        s.trace_path(&pos, 4, 4, &["g1f3".into(), "g8f6".into()])
            .unwrap();
        assert!(s.intervene("unknown", None).is_err());
        s.intervene("tt", Some(123)).unwrap();
        assert!(s.intervene("lmr", Some(123)).is_err());
        s.root_depth = 4;
        pos.play_uci("g1f3").unwrap();
        assert!(!s.bypass(&pos, 1, Action::Table, 123));
        pos.play_uci("g8f6").unwrap();
        assert!(!s.bypass(&pos, 2, Action::Table, 122));
        assert!(!s.bypass(&pos, 2, Action::Reduction, 123));
        assert!(s.bypass(&pos, 2, Action::Table, 123));
        s.root_depth = 5;
        assert!(!s.bypass(&pos, 2, Action::Table, 123));
    }

    #[test]
    fn only_selected_history_and_iterations_match() {
        let mut s = Searcher::new(1);
        let root = Position::startpos();
        assert!(s.trace_path(&root, 1, 2, &["e2e5".into()]).is_err());
        let path = ["g1f3", "g8f6", "b1c3", "b8c6"].map(String::from);
        s.trace_path(&root, 3, 4, &path).unwrap();
        s.root_depth = 2;
        assert!(!s.watching(&root, 0));
        s.root_depth = 3;
        let mut pos = root.clone();
        for mv in &path {
            pos.play_uci(mv).unwrap();
            assert!(s.watching(&pos, pos.history_len()));
        }
        let mut alternate = root;
        for mv in ["b1c3", "b8c6", "g1f3", "g8f6"] {
            alternate.play_uci(mv).unwrap();
        }
        assert_eq!(alternate.board.hash(), pos.board.hash());
        assert!(!s.watching(&alternate, 4));
        s.root_depth = 5;
        assert!(!s.watching(&pos, 4));
    }
}
