//! Search and time parameters. Defaults, ranges and order come from `params/search.txt`.

/// Declares the fields once: the struct, `get`, `set` and the file check all come from this list.
macro_rules! params {
    ($($name:ident),+ $(,)?) => {
        /// Every tunable number of the search.
        #[derive(Clone, Debug, PartialEq)]
        pub struct Params {
            $(pub $name: i32,)+
        }

        const NAMES: &[&str] = &[$(stringify!($name)),+];

        impl Params {
            /// The value of the parameter called `name` (case-insensitive).
            pub fn get(&self, name: &str) -> Option<i32> {
                match name.to_lowercase().as_str() {
                    $(stringify!($name) => Some(self.$name),)+
                    _ => None,
                }
            }

            /// Sets the parameter called `name` (case-insensitive), clamped to its range.
            /// False if there is no such parameter.
            pub fn set(&mut self, name: &str, value: i32) -> bool {
                let name = name.to_lowercase();
                let Some(&(_, _, lo, hi)) = spec().iter().find(|s| s.0 == name) else {
                    return false;
                };
                let value = value.clamp(lo, hi);
                match name.as_str() {
                    $(stringify!($name) => self.$name = value,)+
                    _ => return false,
                }
                true
            }
        }

        impl Default for Params {
            fn default() -> Params {
                let spec = spec();
                let value = |name: &str| spec.iter().find(|s| s.0 == name).map(|s| s.1);
                Params { $($name: value(stringify!($name))
                    .unwrap_or_else(|| panic!("params/search.txt has no line for {}", stringify!($name))),)+ }
            }
        }
    };
}

params!(tm_divisor, tm_soft_pct, tm_hard_pct, history_max, pvs, see, null_move, null_min_depth, null_base, null_depth_div, lmr, lmr_min_depth, lmr_min_moves, lmr_base, lmr_div, aspiration, asp_min_depth, asp_window, rfp, rfp_max_depth, rfp_margin, lmp, lmp_max_depth, lmp_base, futility, fut_max_depth, fut_base, fut_margin, cont_hist, iir, iir_min_depth, razoring, razor_max_depth, razor_margin, singular, se_min_depth, se_margin, probcut, pc_min_depth, pc_margin, history_malus, king_retry, king_lead, king_window, corr_hist, corr_limit, capt_hist, capt_limit, hist_lmr, hist_threshold, adapt_time, adapt_depth, adapt_base, adapt_share, adapt_hold, adapt_drop, adapt_min, adapt_max);

const FILE: &str = include_str!("../params/search.txt");

/// `(name, default, min, max)` for every parameter, in file order.
pub fn spec() -> Vec<(&'static str, i32, i32, i32)> {
    static SPEC: std::sync::OnceLock<Vec<(&'static str, i32, i32, i32)>> =
        std::sync::OnceLock::new();
    SPEC.get_or_init(parse).clone()
}

fn parse() -> Vec<(&'static str, i32, i32, i32)> {
    let mut out = Vec::new();
    for line in FILE.lines() {
        let line = line.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        let bad = || panic!("malformed line in params/search.txt: {line}");
        let f: Vec<&str> = line.split_whitespace().collect();
        if f.len() != 4 || !NAMES.contains(&f[0]) {
            bad();
        }
        let n: Vec<i32> = f[1..].iter().map(|v| v.parse().unwrap_or_else(|_| bad())).collect();
        if n[1] > n[0] || n[0] > n[2] || out.iter().any(|o: &(&str, i32, i32, i32)| o.0 == f[0]) {
            bad();
        }
        out.push((f[0], n[0], n[1], n[2]));
    }
    out
}
