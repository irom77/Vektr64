//! Reads the hidden width from the compiled-in network (`nets/default.vknn`) and writes it
//! to `$OUT_DIR/net_shape.rs`, so the engine's arrays are sized by the file itself. Also sets
//! `VEKTR_COMMIT`, the commit the engine is built from, for its UCI name.

use std::{env, fs, path::Path, process::Command};

const NET: &str = "nets/default.vknn";

fn check(bytes: &[u8]) -> Result<usize, String> {
    if bytes.len() < 12 || &bytes[..4] != b"VKNN" {
        return Err("not a VKNN file".into());
    }
    let word = |pos: usize| u32::from_le_bytes(bytes[pos..pos + 4].try_into().unwrap());
    let version = word(4);
    if version != 1 {
        return Err(format!("unsupported version {version}"));
    }
    let w = word(8) as usize;
    if w % 16 != 0 || !(16..=1024).contains(&w) {
        return Err(format!("width {w} is not a multiple of 16 between 16 and 1024"));
    }
    let expected = 12 + 768 * w * 2 + w * 2 + 2 * w * 2 + 4;
    if bytes.len() != expected {
        return Err(format!("length {}, expected {expected}", bytes.len()));
    }
    Ok(w)
}

/// Runs git here; its trimmed output, or None when git or the repository is missing.
fn git(args: &[&str]) -> Option<String> {
    let out = Command::new("git").args(args).output().ok()?;
    let text = String::from_utf8(out.stdout).ok()?.trim().to_string();
    (out.status.success() && !text.is_empty()).then_some(text)
}

/// The commit in 12 hex digits, like a version id: `VEKTR_COMMIT` when the builder sets it (an
/// exported tree has no repository), else the checkout's HEAD, with `-dirty` if `engine/` has
/// uncommitted changes, else "unknown".
fn commit() -> String {
    println!("cargo:rerun-if-env-changed=VEKTR_COMMIT");
    if let Ok(given) = env::var("VEKTR_COMMIT") {
        if !given.trim().is_empty() {
            return given.trim().chars().take(12).collect();
        }
    }
    let Some(head) = git(&["rev-parse", "--short=12", "HEAD"]) else {
        return "unknown".into();
    };
    // Work the name out again when HEAD moves to another commit.
    let mut watched = vec!["HEAD".to_string(), "packed-refs".to_string()];
    watched.extend(git(&["symbolic-ref", "-q", "HEAD"]));
    for path in watched {
        if let Some(file) = git(&["rev-parse", "--path-format=absolute", "--git-path", &path]) {
            println!("cargo:rerun-if-changed={file}");
        }
    }
    let dirty = git(&["status", "--porcelain", "--untracked-files=no", "--", "."]).is_some();
    if dirty {
        format!("{head}-dirty")
    } else {
        head
    }
}

fn main() {
    println!("cargo:rustc-env=VEKTR_COMMIT={}", commit());
    println!("cargo:rerun-if-changed={NET}");
    println!("cargo:rerun-if-changed=build.rs");
    let bytes = fs::read(NET).unwrap_or_else(|e| panic!("{NET}: cannot be read: {e}"));
    let w = check(&bytes).unwrap_or_else(|e| panic!("{NET}: {e}"));
    let out = Path::new(&env::var("OUT_DIR").unwrap()).join("net_shape.rs");
    fs::write(out, format!("pub const HIDDEN: usize = {w};\n")).unwrap();
}
