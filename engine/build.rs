//! Reads the hidden width from the compiled-in network (`nets/default.vknn`) and writes it
//! to `$OUT_DIR/net_shape.rs`, so the engine's arrays are sized by the file itself.

use std::{env, fs, path::Path};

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

fn main() {
    println!("cargo:rerun-if-changed={NET}");
    println!("cargo:rerun-if-changed=build.rs");
    let bytes = fs::read(NET).unwrap_or_else(|e| panic!("{NET}: cannot be read: {e}"));
    let w = check(&bytes).unwrap_or_else(|e| panic!("{NET}: {e}"));
    let out = Path::new(&env::var("OUT_DIR").unwrap()).join("net_shape.rs");
    fs::write(out, format!("pub const HIDDEN: usize = {w};\n")).unwrap();
}
